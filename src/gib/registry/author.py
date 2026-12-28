"""Task Python runs in short-lived processes. Exchange JSON and numeric arrays only."""

import json
import os
import runpy
import shutil
import subprocess
import sys
import tempfile
from dataclasses import asdict
from pathlib import Path

from gib.registry import load, write_json


def invoke(task, stage, out):
    out = Path(out).resolve()
    if stage != "score":
        return run(task, stage, out)
    # Keep credentials, invocation and recordings out of the scoring working directory.
    with tempfile.TemporaryDirectory(dir=out) as d:
        scratch = Path(d)
        for f in ("frames.jsonl", "events.jsonl", "goals.json", "check_progress"):
            if (out / f).exists():
                shutil.copyfile(out / f, scratch / f)
                (scratch / f).chmod(0o400)
        result = run(task, stage, scratch)
        if (scratch / "partial.json").is_file():
            shutil.copyfile(scratch / "partial.json", out / "partial.json")
        write_json(out / "score.json", result)
        return result


def run(task, stage, out):
    keys = (
        "PATH",
        "LANG",
        "VIRTUAL_ENV",
        "TMPDIR",
        "XDG_CACHE_HOME",
        "WARP_CACHE_PATH",
        "NPY_DISABLE_CPU_FEATURES",
        "OPENBLAS_CORETYPE",
        "OPENBLAS_NUM_THREADS",
        "OMP_NUM_THREADS",
        "MKL_NUM_THREADS",
        "PYGLET_HEADLESS",
        "MUJOCO_GL",
    )
    env = {k: os.environ[k] for k in keys if k in os.environ}
    env.update(HOME=str(out), CUDA_VISIBLE_DEVICES="", PYTHONDONTWRITEBYTECODE="1")
    branch = os.environ.get("GIB_RUNTIME")
    if branch:
        env["GIB_RUNTIME"] = branch
    subprocess.run(
        [sys.executable, "-IB", "-m", "gib.registry.author", stage, str(task.path), str(out)],
        cwd=out,
        env=env,
        check=True,
    )
    return json.loads((out / f"{stage}.json").read_text())


def scene(task, out, setup):
    from gib.runtime.build import compile_scene
    from gib.sdk import Camera, Scene

    scenes = {}
    cameras = {}
    for label in task.labels:
        s = setup(label)
        if type(s) is not Scene or (s.camera is not None and type(s.camera) is not Camera):
            raise TypeError(f"{label}: return Scene with an optional external Camera")
        scenes[label] = s
        cameras[label] = asdict(s.camera) if s.camera else None
    layouts = compile_scene(out / "world", task.station, scenes)
    return dict(cameras=cameras, layouts=layouts)


def main():
    stage, folder, dest = sys.argv[1:]
    task = load(folder)
    out = Path(dest)
    sys.path.insert(0, folder)
    code = runpy.run_path(str(task.path / f"{stage}.py"))
    if stage == "scene":
        result = scene(task, out, code["setup"])
    elif stage == "reference":
        result = dict(
            full=list(code["actions"]()),
            partial=list(code["partial_actions"]()) if "partial_actions" in code else None,
        )
    elif stage == "score":
        from gib.validation.scoring import grade

        result = grade(code["score"], out)
    else:
        raise ValueError(f"Unexpected stage {stage}")
    write_json(out / f"{stage}.json", result)


if __name__ == "__main__":
    main()
