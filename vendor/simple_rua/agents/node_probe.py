"""Load a version-pinned probe inside the matching native npm CLI."""
from dataclasses import replace
import hashlib
import json
from pathlib import Path
import shutil
import sys


def node_probe(agent, launch, *, package, version, files):
    # Linux Node process.hrtime and time.monotonic_ns read CLOCK_MONOTONIC.
    if sys.platform != "linux":
        raise ValueError("Native Node timing requires Linux CLOCK_MONOTONIC")
    executable = shutil.which(agent.name, path=agent.cli_path)
    if executable is None:
        raise FileNotFoundError(f"Install {package}@{version} using npm")
    entry = Path(executable).resolve(strict=True)
    for root in entry.parents:
        manifest = root / "package.json"
        if manifest.is_file():
            meta = json.loads(manifest.read_text())
            if meta.get("name") == package:
                break
    else:
        raise ValueError(f"Expected the {package} npm executable")
    binary = meta["bin"]
    relative = binary if isinstance(binary, str) else binary[agent.name]
    if meta.get("version") != version or (root / relative).resolve() != entry or not files:
        raise ValueError(f"Native timing requires {package}@{version}")
    for filename, expected in files.items():
        with (root / filename).open("rb") as src:
            if hashlib.file_digest(src, "sha256").hexdigest() != expected:
                raise ValueError(f"Unexpected {package}@{version} file: {filename}")
    hook = Path(__file__).with_name(agent.name + ".cjs")
    options = launch.env.get("NODE_OPTIONS", "")
    ev = agent.evaluation
    env = dict(launch.env, NODE_OPTIONS=f"{options} --require={json.dumps(str(hook))}".strip(),
               GIB_NODE_ROOT=str(root), GIB_PROBE_LOG=str(ev.probe_file(f"{agent.name}-probe.jsonl")),
               GIB_PROBE_RECEIPTS=str(ev.probe_file(f"{agent.name}-requests.jsonl")))
    if agent.test_url:
        env["GIB_NODE_LOOPBACK"] = "1"
    return replace(launch, env=env)
