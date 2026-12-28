"""Content identities and submission checks, independent of the simulator."""

import json
from hashlib import file_digest, sha256
from importlib.metadata import version
from pathlib import Path

from gib.validation.scoring import check_reference, difficulty, value

ASTRA = "gpt-6.3-astra"
PROTOCOL = "gib.deployment.v1"
RENDERER = "IsaacSimRTX"
ISAAC = {"isaacsim": "5.0.0.0", "warp-lang": "1.8.1"}


def read(path):
    return json.loads(path.read_text())


def digest(path):
    with path.open("rb") as f:
        return file_digest(f, "sha256").hexdigest()


def platform_id():
    import simple_rua
    import simple_rua_envs
    import yam_arena

    h = sha256()
    for package in (
        Path(__file__).resolve().parents[1],
        *(Path(m.__file__).parent for m in (simple_rua, simple_rua_envs, yam_arena)),
    ):
        for f in sorted(package.rglob("*")):
            if f.is_file() and "__pycache__" not in f.parts and "licenses" not in f.parts:
                h.update(f.relative_to(package.parent).as_posix().encode() + b"\0" + bytes.fromhex(digest(f)))
    return h.hexdigest()


def identity(task, sim_id):
    return dict(
        task=task.id,
        version=task.version,
        station=task.station,
        task_sha256=task.check(),
        simulator_sha256=sim_id,
        platform_sha256=platform_id(),
        protocol=PROTOCOL,
        simulator="newton",
        renderer=RENDERER,
        engines={k: version(k) for k in ("newton", "usd-core", "mujoco-core", "warp-lang")}
        | {"renderer": ISAAC},
        time_limit_s=task.time_limit_s,
    )


def require_match(row, entry):
    if bad := [k for k, v in entry.items() if row.get(k) != v]:
        raise ValueError(f"Incompatible evidence: {bad}")


def check_verify(report, entry):
    require_match(report, entry)
    scores = report["scores"]
    partial = report["partial"]
    if len(scores) != 2 or not 0 <= partial["initial"] < value(partial) < 1:
        raise ValueError("Expected two full reference runs and a real partial score")
    check_reference(scores)


def validate_live(run, entry):
    from gib.evaluator.audit import reconstruct

    meta = read(run / "entry.json")
    require_match(meta, dict(entry, role="live", agent="codex", effort="high"))
    permission = read(run / "trace/permissions.json")
    receipt = permission["receipts"]
    if permission["violations"] or permission["failures"] or not receipt:
        raise ValueError("Incomplete or invalid model telemetry")
    if any(r["effort"] != "high" or r["model"] != meta["model"] for r in receipt):
        raise ValueError("Model or effort does not match the actual request")
    if meta["fast"] and any(r["tier"] not in ("fast", "priority") for r in receipt):
        raise ValueError("Missing Fast receipt")
    audit = read(run / "script_audit.json")
    budget = entry["time_limit_s"] * 20_000_000
    if (
        audit["budget_ns"] != budget
        or len(audit["totals_ns"]) != 3
        or audit["total_ns"] != sorted(audit["totals_ns"])[1]
    ):
        raise ValueError("Missing or inconsistent script audit")
    timing = reconstruct(
        read(run / "trace/decisions.json"),
        read(run / "trace/target_costs.json"),
        audit,
        entry["time_limit_s"] * 10**9,
    )
    if timing != read(run / "timing.json"):
        raise ValueError("Episode timing mismatch")
    score = read(run / "score.json")
    launch = read(run / "trace/invocation.json")
    if launch["agent"] != "codex" or launch["model"] != meta["model"] or launch["effort"] != "high":
        raise ValueError("Inconsistent invocation")
    custom_provider = any(arg.startswith("model_provider") for arg in launch["argv"])
    valid = not custom_provider and 0 <= audit["total_ns"] <= budget
    return dict(
        valid=valid,
        custom_provider=custom_provider,
        model=meta["model"],
        effort="high",
        fast=meta["fast"],
        service_tier=permission["service_tier"],
        timing=timing,
        script_budget_ns=budget,
        progress=value(score),
        eligible=valid and meta["model"] == ASTRA and difficulty(score),
    )


def submission(run, verification, entry):
    check_verify(verification, entry)
    result = validate_live(run, entry)
    if not result["eligible"]:
        raise ValueError("Need one valid Astra High episode at progress <= 0.4")
    files = (
        "entry.json",
        "trace/permissions.json",
        "trace/decisions.json",
        "trace/target_costs.json",
        "script_audit.json",
        "frames.jsonl",
        "goals.json",
        "score.json",
        "video/scene.mp4",
    )
    return dict(
        entry,
        schema="gib.submission.v1",
        reference=[value(x) for x in verification["scores"]],
        partial=verification["partial"],
        evaluation=result,
        sha256={f: digest(run / f) for f in files},
    )
