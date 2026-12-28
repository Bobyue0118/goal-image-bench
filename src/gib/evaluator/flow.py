"""One physics and clock path for references, live evaluations and replays."""

import math
import shutil
from contextlib import ExitStack

from PIL import Image
from simple_rua.recording.decisions import FORMAT, Decisions

from gib.registry import write_json
from gib.registry.author import invoke
from gib.registry.evidence import (
    check_verify,
    digest,
    identity,
    read,
    require_match,
    submission,
    validate_live,
)
from gib.validation.scoring import check_reference
from gib.validation.views import prepare

NS = 10**9


def program(actions, station):
    from simple_rua.environment import MOTIONS

    if not actions:
        raise ValueError("Expected at least one reference action")
    allowed = ("move_j",) if station == "dual_yam" else MOTIONS
    groups = []
    for i, action in enumerate(actions, 1):
        args = dict(action)
        tool = args.pop("tool")
        delay = args.pop("delay_s", 0.0)
        if tool not in allowed or not math.isfinite(delay) or delay < 0:
            raise ValueError(f"Invalid reference action {i} for {station}")
        dt = round(delay * NS)
        call = dict(id=i, at_ns=dt, tool=tool, arguments=args)
        groups.append(dict(request=f"motion-{i}", duration_ns=dt, calls=[call]))
    groups.append(dict(request="settle", duration_ns=NS, calls=[]))
    return groups


def targets(p):
    import numpy as np

    from gib.stations.camera import TABLE_Z

    goals = {}
    for label in p.task.goals:
        goals[label] = {}
        for k, v in p.layouts[label].items():
            a = np.array(v, dtype=float)
            a[..., 2] -= TABLE_Z
            goals[label][k] = a.tolist()
    return goals


def run_episode(run, p, entry, *, requests=None, live=None):
    from simple_rua.runner import supervise

    from gib.agents.sandbox import prepare_sandbox
    from gib.evaluator.audit import audit, reconstruct
    from gib.evaluator.episode import Driver, Episode

    t = p.task
    if t.digest() != p.digest:
        raise ValueError("Task changed after verification")
    run.mkdir(exist_ok=True)
    for name in ("obs", "work", "video", "trace"):
        (run / name).mkdir(mode=0o700)
    trace = run / "trace"
    for i, label in enumerate(t.goals, 1):
        Image.fromarray(p.images[label]).save(run / "obs" / ("goal.png" if i == 1 else f"goal_{i}.png"))
    write_json(run / "goals.json", targets(p))
    limit = t.time_limit_s * NS
    with ExitStack() as stack:
        env = Episode(p, stack.enter_context((run / "frames.jsonl").open("x")))
        harness = evidence = model = effort = None
        lookahead = False
        if live is not None:
            from simple_rua.agents.codex import Codex
            from simple_rua.agents.evaluation import Evaluation

            prepare_sandbox(run, env.spec.robot["camera"])
            agent, policy, model, effort = "codex", None, live.model, "high"
            harness = Codex(run, model, effort, stack=stack)
            entry = dict(entry, version_cli=harness.version(), fast=live.fast)
            evidence = Evaluation(harness, fast=live.fast)
            lookahead = (
                env.yam
                and not live.no_lookahead
                and not t.branch
                and not any(p.sensor.world.meta.get(k) for k in ("cord", "cloth"))
            )
        else:
            agent, policy = "scripted", "gib.agents.replay:replay"
            if any(c.get("tool") == "run" for g in requests for c in g["calls"]):
                prepare_sandbox(run, env.spec.robot["camera"])
            write_json(trace / "input.json", dict(schema=FORMAT, requests=requests))
        source = Decisions(limit_ns=limit, evidence=evidence, frozen=requests)
        driver = Driver(env, source, lookahead=lookahead)
        write_json(
            run / "entry.json", dict(entry, agent=agent, model=model, effort=effort, lookahead=lookahead)
        )
        try:
            result = supervise(run, env, agent, policy, model, effort, stack, harness=harness, driver=driver)
        finally:
            if evidence:
                evidence.audit(timed_out=driver.timed_out)
        if result["status"] not in ("finished", "environment_terminated"):
            raise RuntimeError(f"{result['status']}: inspect {trace}/stderr.log")
        source.save(trace, driver.now)
    report = audit(run, t.budget_ns)
    costs = read(trace / "target_costs.json")
    timing = reconstruct(read(trace / "decisions.json"), costs, report, limit)
    write_json(run / "timing.json", timing)
    if entry["role"] == "reference":
        if driver.timed_out or len(costs["tools"]) != len(requests) - 1:
            raise ValueError("Reference must complete and settle inside the deadline")
    if entry.get("probe"):
        (run / "check_progress").write_text(entry["probe"])
    score = invoke(t, "score", run)
    if t.digest() != p.digest:
        raise ValueError("Task changed while executing the episode")
    print(run, score, flush=True)
    return score


def verify(out, p, entry):
    actions = invoke(p.task, "reference", out)
    scores = []
    probe = out / "reference-1"
    if actions["partial"] is not None:
        probe = out / "partial"
        run_episode(
            probe,
            p,
            dict(entry, role="reference", probe="partial"),
            requests=program(actions["partial"], p.task.station),
        )
    for i in (1, 2):
        run = out / f"reference-{i}"
        scores.append(
            run_episode(
                run,
                p,
                dict(entry, role="reference", probe="prefix" if probe == run else None),
                requests=program(actions["full"], p.task.station),
            )
        )
        check_reference(scores)
    report = dict(entry, scores=scores, partial=read(probe / "partial.json"))
    write_json(out / "verification.json", report)
    return report


def rescore(task, run, out):
    for file in ("frames.jsonl", "goals.json"):
        shutil.copyfile(run / file, out / file)
    return invoke(task, "score", out)


def dispatch(args, task, out, sim_id):
    entry = identity(task, sim_id)
    if args.cmd in ("verify", "eval"):
        with prepare(task, out, verify=True) as p:
            if entry["task_sha256"] != p.digest:
                raise ValueError("Task changed before verification")
            if args.cmd == "verify":
                verify(out, p, entry)
                return
            if args.verification:
                report = read(args.verification / "verification.json")
                check_verify(report, entry)
                write_json(out / "verification.json", report)
            else:
                verify(out, p, entry)
            run_episode(out, p, dict(entry, role="live"), live=args)
            result = validate_live(out, entry)
            write_json(out / "report.json", result)
            print(result)
        return
    run = args.run.resolve(strict=True)
    require_match(read(run / "entry.json"), entry)
    if args.cmd == "pack":
        if read(run / "score.json") != rescore(task, run, out):
            raise ValueError("Score changed on identical input")
        packet = submission(run, read((args.verification or run) / "verification.json"), entry)
        write_json(task.path / "submission.json", packet)
        print(task.path / "submission.json")
    elif args.cmd == "rescore":
        score = rescore(task, run, out)
        if score != read(run / "score.json"):
            raise ValueError("Score changed on identical input")
        print(score)
    elif args.cmd == "replay":
        payload = read(run / "trace/decisions.json")
        if payload["schema"] != FORMAT or not payload["requests"]:
            raise ValueError("Missing or invalid decision evidence")
        with prepare(task, out, verify=True) as p:
            run_episode(out, p, dict(entry, role="replay"), requests=payload["requests"])
        files = ("frames.jsonl", "trace/target_costs.json", "score.json")
        matches = {f: digest(run / f) == digest(out / f) for f in files}
        write_json(out / "comparison.json", matches)
        if not all(matches.values()):
            raise ValueError(f"Replay diverged: {matches}")
        print(matches)
    else:
        raise ValueError(args.cmd)
