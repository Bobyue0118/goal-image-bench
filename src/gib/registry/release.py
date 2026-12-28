"""Static checks used by PRs. Only the benchmark operator runs submitted Python."""

import re
from pathlib import Path

from gib.registry import load
from gib.registry.branch import digest
from gib.registry.evidence import ASTRA, PROTOCOL, RENDERER, read, require_match
from gib.validation.scoring import difficulty, value


def check_packet(task):
    row = read(task.path / "submission.json")
    base = digest()
    if task.branch and task.branch["base_sha256"] != base:
        raise ValueError("Outdated Newton patch base")
    require_match(
        row,
        dict(
            schema="gib.submission.v1",
            task=task.id,
            version=task.version,
            task_sha256=task.check(),
            station=task.station,
            protocol=PROTOCOL,
            simulator="newton",
            renderer=RENDERER,
            simulator_sha256=task.branch["patch_sha256"] if task.branch else base,
            time_limit_s=task.time_limit_s,
        ),
    )
    if row["reference"] != [1.0, 1.0] or not 0 <= row["partial"]["initial"] < value(row["partial"]) < 1:
        raise ValueError("Expected partial progress and two full references")
    result = row["evaluation"]
    require_match(
        result,
        dict(
            model=ASTRA,
            effort="high",
            eligible=True,
            valid=True,
            custom_provider=False,
            script_budget_ns=task.budget_ns,
        ),
    )
    if (
        not difficulty(result)
        or type(result["fast"]) is not bool
        or not 0 <= result["timing"]["script_ns"] <= task.budget_ns
        or not 0 <= result["timing"]["online_ns"] <= task.time_limit_s * 10**9
    ):
        raise ValueError("Invalid progress, clock or script budget")
    if result["fast"] and result["service_tier"] not in ("fast", "priority"):
        raise ValueError("Missing Fast tier confirmation")
    if (
        not {
            "video/scene.mp4",
            "trace/decisions.json",
            "score.json",
            "frames.jsonl",
            "trace/permissions.json",
            "trace/target_costs.json",
            "entry.json",
            "script_audit.json",
            "goals.json",
        }
        == row["sha256"].keys()
    ):
        raise ValueError("Incomplete evidence index")
    for h in [row["platform_sha256"], *row["sha256"].values()]:
        if not re.fullmatch("[0-9a-f]{64}", h):
            raise ValueError("Invalid SHA-256")
    return {
        key: row[key]
        for key in ("task", "version", "station", "time_limit_s", "task_sha256", "simulator_sha256")
    }


def freeze(root):
    from gib.registry.evidence import platform_id

    tasks = [
        check_packet(load(p))
        for p in sorted(Path(root).iterdir())
        if p.is_dir() and not p.name.startswith(".")
    ]
    if not tasks:
        raise ValueError("No submitted tasks")
    return dict(schema="gib.release.v1", protocol=PROTOCOL, platform_sha256=platform_id(), tasks=tasks)


def run_suite(args, out):
    import subprocess
    import sys

    from gib.registry import name, write_json
    from gib.registry.evidence import platform_id

    frozen = read(args.release)
    require_match(frozen, dict(schema="gib.release.v1", protocol=PROTOCOL, platform_sha256=platform_id()))
    ids = [name(r["task"]) for r in frozen["tasks"]]
    if not ids or len(ids) != len(set(ids)):
        raise ValueError("Need a non-empty release with unique task IDs")
    for row in frozen["tasks"]:
        if check_packet(load(args.root / row["task"])) != row:
            raise ValueError(f"Task revision changed: {row['task']}")
    results = []
    for task_id in ids:
        cmd = [
            sys.executable,
            "-IB",
            "-m",
            "gib.cli",
            "eval",
            str(args.root / task_id),
            "--model",
            args.model,
        ]
        if args.fast:
            cmd.append("--fast")
        log = out / (task_id + ".log")
        print(task_id, log, flush=True)
        with log.open("x") as stream:
            subprocess.run(cmd, stdout=stream, check=True)
        with log.open() as stream:
            folder = Path(stream.readline().strip())
        report = read(folder / "report.json")
        results.append(dict(task=task_id, run=str(folder), report=report))
        write_json(out / "results.json", results)
        if not report["valid"]:
            raise ValueError(f"Invalid episode for {task_id}")
