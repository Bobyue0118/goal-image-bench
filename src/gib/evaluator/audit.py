"""Serial script budget audit on the current host."""

import errno
import json
import os
import socket
import tempfile
import time
from datetime import datetime
from functools import partial
from pathlib import Path

from simple_rua.recording import causal
from simple_rua.recording.decisions import FORMAT, MissingEvidence, schedule
from simple_rua.recording.host import lines
from simple_rua.recording.scripts import ScriptPackage
from simple_rua.tools import sandbox

SCHEMA = "gib.script_audit.v1"
HOST = socket.gethostname()
CPUS = sorted(os.sched_getaffinity(0))[:2]
ROUNDS = 3
PACKAGES = ["numpy-1.26.4.dist-info", "pillow-13.0.0.dist-info", "scipy-1.17.1.dist-info"]
MEASURE = partial(sandbox.run, cpus=CPUS)


def _preflight(root):
    # Verify imports from the installed reference image before restoring untrusted work/.
    result = MEASURE(
        root,
        """python3 -S - <<'PY'
import os, sys
sys.path.insert(0, os.environ['OBS'] + '/.python')
import numpy, PIL, scipy
from scipy.optimize import linear_sum_assignment
assert (numpy.__version__, PIL.__version__, scipy.__version__) == ('1.26.4', '13.0.0', '1.17.1')
assert os.environ['OPENBLAS_NUM_THREADS'] == '1'
assert sys.version_info[:2] == (3, 12)
PY""",
    )
    if result["exit_code"]:
        raise RuntimeError("Reference sandbox preflight failed: " + result["output"])


def _select_trial(expected, rounds):
    if len(rounds) != ROUNDS:
        raise ValueError("Incomplete reference trials")
    if any(type(code) is not int for _, code in expected):
        raise ValueError("Invalid live script exit code")
    for trial in rounds:
        if [(c["call"], c["exit_code"]) for c in trial] != expected:
            raise ValueError("Script calls or exit codes differ from the live episode")
        if any(
            type(c["duration_ns"]) is not int or c["duration_ns"] <= 0 or type(c["exit_code"]) is not int
            for c in trial
        ):
            raise ValueError("Incomplete reference trial")
    totals = [sum(c["duration_ns"] for c in trial) for trial in rounds]
    index = sorted(range(ROUNDS), key=totals.__getitem__)[ROUNDS // 2]
    return totals, index


def check_script_trials(trace, report):
    """Recheck stored trials against the tool results, even on a different host."""
    expected = [
        (event["id"], event["result"]["data"]["exit_code"])
        for event in lines(trace / "session.jsonl")
        if event["event"] == "tool.end" and "shell_start_ns" in event
    ]
    totals, index = _select_trial(expected, report["rounds"])
    if (
        report["totals_ns"] != totals
        or report["selected_round"] != index
        or report["calls"] != report["rounds"][index]
    ):
        raise ValueError("Inconsistent script trial selection")


def _summary(package, rounds, budget_ns):
    expected = [(c["call"], c["result"]["exit_code"]) for c in package.calls]
    totals, index = _select_trial(expected, rounds)
    return dict(
        schema=SCHEMA,
        host=HOST,
        cpus=CPUS,
        threads=1,
        package_sha256=package.sha256,
        rounds=rounds,
        totals_ns=totals,
        selected_round=index,
        total_ns=totals[index],
        calls=rounds[index],
        budget_ns=budget_ns,
        within_budget=totals[index] <= budget_ns,
    )


def audit(root, budget_ns):
    """Resume by reusing only complete, matching reports. Never replace a conflicting report."""
    root = Path(root).resolve()
    # A per-user abstract Unix socket serializes independent CLI invocations without stale locks.
    with socket.socket(socket.AF_UNIX) as lock:
        while True:
            try:
                lock.bind(f"\0gib-script-audit-{os.getuid()}")
                break
            except OSError as exc:
                if exc.errno != errno.EADDRINUSE:
                    raise
                time.sleep(0.1)
        package = ScriptPackage(root)
        dest = root / "script_audit.json"
        if dest.exists():
            raise FileExistsError(dest)
        if package.calls and package.manifest["packages"] != PACKAGES:
            raise ValueError(f"Expected pinned agent-site packages: {PACKAGES}")
        trials = [[] for _ in range(ROUNDS)]
        if package.calls:
            out = root / "tmp"
            out.mkdir(exist_ok=True)
            prefix = datetime.now().strftime("%y%m%d-%H%M%S-script-replay-")
            with tempfile.TemporaryDirectory(prefix=prefix, dir=out) as work:
                calls = package.replay(Path(work), MEASURE, rounds=ROUNDS, preflight=_preflight)
                for i, record in enumerate(calls):
                    trials[i // len(package.calls)].append(record)
        report = _summary(package, trials, budget_ns)
        with tempfile.NamedTemporaryFile(mode="w", dir=root, delete=False) as stream:
            json.dump(report, stream, indent=2)
        os.replace(stream.name, dest)
        return report


def reconstruct(program, measured, audit, limit):
    """Reprice only executed portal scripts. Keep the original control and sensor intervals."""
    if program["schema"] not in (FORMAT, causal.FORMAT):
        raise ValueError("Unknown recorded decision format")
    groups = program["requests"]
    costs = {row["call"]: row["duration_ns"] for row in measured["tools"]}
    evaluate = schedule
    ledger = costs
    if program["schema"] == causal.FORMAT:
        evaluate = causal.schedule
        ledger = measured["tools"]
    online, starts = evaluate(groups, ledger, limit=limit)
    expected = {r["call"]: r["start_ns"] for r in measured["tools"]}
    if online != measured["online_ns"] or starts != expected or len(costs) != len(measured["tools"]):
        raise MissingEvidence("Online clock mismatch")
    scripts = {r["call"]: r["duration_ns"] for r in audit["calls"]}
    ids = [c["id"] for g in groups for c in g["calls"] if causal.executed_script(c) and c["id"] in starts]
    if (
        ids != list(scripts)
        or len(scripts) != len(audit["calls"])
        or sum(scripts.values()) != audit["total_ns"]
    ):
        raise MissingEvidence("Script timing coverage mismatch")
    reference, _ = evaluate(groups, ledger, scripts, limit=limit)
    if not 0 <= reference - online <= audit["total_ns"]:
        raise ValueError("Invalid reconstructed critical path")
    return dict(
        online_ns=online,
        reference_ns=reference,
        extra_ns=reference - online,
        script_ns=audit["total_ns"],
        script_count=len(ids),
    )
