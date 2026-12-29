"""Resolve a local Newton branch without touching the checkout or other runs."""

import ast
import os
import shutil
import subprocess
from hashlib import sha256
from pathlib import Path

RUNTIME = Path(__file__).resolve().parents[1] / "runtime"
ALLOWED = ("cord.py", "fabric.py", "dynamics.py")


def digest(read=None):
    h = sha256()
    for name in ALLOWED:
        data = (RUNTIME / name).read_bytes() if read is None else read(name)
        h.update(name.encode() + b"\0" + data)
    return h.hexdigest()


def fixed_dynamics(path):
    tree = ast.parse(path.read_text())
    for obj in tree.body:
        if isinstance(obj, ast.FunctionDef) and obj.name == "_configure_flexes":
            obj.body = []
        if isinstance(obj, ast.ClassDef) and obj.name == "_FlexSolver":
            obj.body = []
    return ast.dump(tree)


def resolve(task, out):
    os.environ.pop("GIB_RUNTIME", None)
    base = digest()
    if task.branch is None:
        return base
    if base != task.branch["base_sha256"]:
        raise ValueError("Wrong base for this Newton patch")
    patch = task.path / "sim/changes.patch"
    folder = out / "branch"
    folder.mkdir()
    for name in ALLOWED:
        shutil.copyfile(RUNTIME / name, folder / name)
    # git apply runs outside the checkout with an explicit set of allowed targets.
    args = ["git", "-c", "core.hooksPath=/dev/null", "apply", "-p4"]
    env = dict(os.environ, GIT_CEILING_DIRECTORIES=str(folder.parent))
    names = subprocess.check_output([*args, "--numstat", "-z", patch], cwd=folder, env=env)
    changed = [line.split(b"\t", 2)[-1].decode() for line in names.split(b"\0") if line]
    if not changed or any(name not in ALLOWED for name in changed):
        raise ValueError(f"Forbidden simulator changes: {changed}")
    for line in patch.read_bytes().splitlines():
        if line.startswith((b"--- ", b"+++ ")) and line[4:] not in {
            f"{prefix}/src/gib/runtime/{file}".encode() for prefix in "ab" for file in ALLOWED
        }:
            raise ValueError("Only existing Newton material modules may be modified")
        if line.startswith((b"old mode", b"new mode", b"rename ", b"copy ", b"new file", b"deleted file")):
            raise ValueError("Patch must only change source lines")
    subprocess.run([*args, patch], cwd=folder, env=env, check=True)
    if any(not (folder / f).is_file() or (folder / f).is_symlink() for f in ALLOWED):
        raise ValueError("Invalid material source tree")
    if fixed_dynamics(folder / "dynamics.py") != fixed_dynamics(RUNTIME / "dynamics.py"):
        raise ValueError("The Newton driver, rigid contacts and 500 Hz clock are fixed")
    for f in ALLOWED:
        compile((folder / f).read_bytes(), str(folder / f), "exec")
    os.environ["GIB_RUNTIME"] = str(folder.resolve())
    return task.branch["patch_sha256"]
