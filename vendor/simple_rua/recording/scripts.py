"""Portable pre-command snapshots. Record only the portal's public work/ and obs/ trees."""
import hashlib
import itertools
import json
import os
from pathlib import Path
import shlex
import shutil
import stat
import subprocess
import sys
import time

SCHEMA = "simple_rua.scripts.v1"
SITE = Path("obs/.python")


def _digest(path):
    if not stat.S_ISREG(path.lstat().st_mode):
        raise ValueError(f"Expected a regular file: {path}")
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def _packages(site):
    return sorted(p.name for p in site.glob("*.dist-info"))


def _python():
    from simple_rua.system import host
    return subprocess.check_output([host.confinement.python_executable(), "-ISB", "-c",
                                    "import sys; print(sys.version.split()[0])"], text=True).strip()


class ScriptRecorder:
    """Append in serial portal order and seal only after all commands have completed."""

    def __init__(self, root):
        self.root = Path(root).resolve()
        self.path = self.root / "scripts"
        self.objects = self.path / "objects"
        self.path.mkdir(mode=0o700)
        self.objects.mkdir()
        (self.path / "calls.jsonl").touch()
        self.count = self.last = 0
        self.pending = self.closed = False
        self.cache = {}
        self.packages = _packages(self.root / SITE)
        # The read-only dependency layer is supplied by the installed sandbox image.
        # Episode additions such as obs/.python/camera.py remain ordinary inputs.
        self.excluded = set()
        if self.packages:
            installed = Path(sys.prefix) / "agent-site"
            if self.packages != _packages(installed):
                raise ValueError("Sandbox package versions disagree with the installed image")
            self.excluded = {self.root / SITE / p.name for p in installed.iterdir()}

    def _snapshot(self):
        files = {}
        cache = {}

        def visit(folder):
            if not stat.S_ISDIR(folder.lstat().st_mode):
                raise ValueError(f"Expected a directory: {folder}")
            for path in sorted(folder.iterdir()):
                if path in self.excluded:
                    continue
                info = path.lstat()
                name = path.relative_to(self.root).as_posix()
                if stat.S_ISDIR(info.st_mode):
                    files[name] = {"directory": True}
                    visit(path)
                elif stat.S_ISLNK(info.st_mode):
                    files[name] = {"link": os.readlink(path)}
                elif stat.S_ISREG(info.st_mode):
                    key = info.st_dev, info.st_ino, info.st_size, info.st_mtime_ns, info.st_ctime_ns
                    digest = self.cache.get(key)
                    if digest is None:
                        digest = _digest(path)
                        blob = self.objects / digest
                        if not blob.exists():
                            shutil.copyfile(path, blob)
                    cache[key] = digest
                    files[name] = {"sha256": digest, "mode": info.st_mode & 0o777}
                else:
                    raise ValueError(f"Unsupported script input: {name}")

        visit(self.root / "obs")
        visit(self.root / "work")
        self.cache = cache
        return files

    def run(self, call, cmd, command):
        if self.pending or self.closed or type(call) is not int or call <= self.last:
            raise ValueError("Script calls must be serial and strictly ordered")
        self.pending = True
        files = self._snapshot()
        start = time.monotonic_ns()
        result = command(cmd)
        row = dict(call=call, cmd=cmd, cwd="work", files=files, start_ns=start,
                   end_ns=time.monotonic_ns(), result=result)
        with (self.path / "calls.jsonl").open("a") as stream:
            stream.write(json.dumps(row, allow_nan=False) + "\n")
        self.count += 1
        self.last = call
        self.pending = False
        return result

    def close(self):
        if self.pending:
            raise RuntimeError("Incomplete script call, cannot seal the recording")
        manifest = dict(schema=SCHEMA, count=self.count, packages=self.packages,
                        python=_python() if self.packages else None,
                        work_dir=str(self.root / "work"),
                        calls_sha256=_digest(self.path / "calls.jsonl"))
        with (self.path / "manifest.json").open("x") as stream:
            json.dump(manifest, stream, indent=2)
        self.closed = True


class ScriptPackage:
    """Read and validate a sealed recording before replaying any untrusted code."""

    def __init__(self, root):
        path = Path(root) / "scripts"
        self.objects = path / "objects"
        if path.is_symlink() or self.objects.is_symlink():
            raise ValueError("Expected local script package directories")
        self.sha256 = _digest(path / "manifest.json")
        self.manifest = json.loads((path / "manifest.json").read_text())
        if (self.manifest["schema"] != SCHEMA or
                self.manifest["calls_sha256"] != _digest(path / "calls.jsonl")):
            raise ValueError("Script recording schema or digest mismatch")
        # Earlier recordings only identify their working directory in situ.
        work = self.manifest.get("work_dir", str(path.parent.resolve() / "work"))
        if not isinstance(work, str) or not Path(work).is_absolute() or Path(work).name != "work":
            raise ValueError("Invalid recorded working directory")
        self.work_prefix = f"cd {shlex.quote(work)} && "
        with (path / "calls.jsonl").open() as stream:
            self.calls = [json.loads(line) for line in stream]
        if len(self.calls) != self.manifest["count"]:
            raise ValueError("Incomplete script recording")
        last = 0
        checked = set()
        for call in self.calls:
            if (type(call["call"]) is not int or call["call"] <= last or call["cwd"] != "work"
                    or not isinstance(call["cmd"], str)):
                raise ValueError("Invalid script sequence")
            result = call.get("result")
            if not isinstance(result, dict) or type(result.get("exit_code")) is not int:
                raise ValueError(f"Missing live exit code for script call {call['call']}")
            last = call["call"]
            for name, entry in call["files"].items():
                rel = Path(name)
                if (len(rel.parts) < 2 or rel.parts[0] not in ("work", "obs") or ".." in rel.parts
                        or str(rel) != name or (len(rel.parts) > 2 and
                        call["files"].get(str(rel.parent)) != {"directory": True})):
                    raise ValueError(f"Unsafe script input path: {name}")
                if entry == {"directory": True} or (set(entry) == {"link"} and isinstance(entry["link"], str)):
                    continue
                if set(entry) != {"sha256", "mode"}:
                    raise ValueError(f"Invalid script input: {name}")
                digest = entry["sha256"]
                if (len(digest) != 64 or not all(c in "0123456789abcdef" for c in digest)
                        or not 0 <= entry["mode"] <= 0o777):
                    raise ValueError(f"Invalid script object: {name}")
                if digest not in checked and _digest(self.objects / digest) != digest:
                    raise ValueError(f"Script input digest mismatch: {name}")
                checked.add(digest)

    def replay(self, root, run, *, rounds=1, preflight=None):
        """Use a fresh private directory. Never feed a replayed output into the next call."""
        packages = self.manifest["packages"]
        (root / "obs").mkdir()
        if packages:
            installed = Path(sys.prefix) / "agent-site"
            if packages != _packages(installed) or self.manifest["python"].split(".")[:2] != _python().split(".")[:2]:
                raise ValueError("Incompatible reference Python or dependencies")
            shutil.copytree(installed, root / SITE, copy_function=os.link)
        if preflight:
            (root / "work").mkdir()
            preflight(root)
            shutil.rmtree(root / "work")
        previous = {}
        for row in itertools.chain.from_iterable(itertools.repeat(self.calls, rounds)):
            files = row["files"]
            # Only keep identical read-only observations. The entire writable tree
            # is reset even when consecutive calls had identical original inputs.
            (root / "work").mkdir()
            for name in sorted(previous, reverse=True):
                if previous[name] != files.get(name):
                    target = root / name
                    if "directory" in previous[name]:
                        target.rmdir()
                    else:
                        target.unlink()
            for name, entry in sorted(files.items()):
                if previous.get(name) == entry:
                    continue
                target = root / name
                if packages and Path(name) == SITE and entry == {"directory": True}:
                    continue
                if "directory" in entry:
                    target.mkdir()
                elif "link" in entry:
                    target.symlink_to(entry["link"])
                else:
                    with (self.objects / entry["sha256"]).open("rb") as source, target.open("xb") as out:
                        shutil.copyfileobj(source, out)
                    target.chmod(entry["mode"])
            # The sandbox already starts in the restored work/. Rebind only this
            # literal initial cd, never paths embedded in the script or its data.
            cmd = row["cmd"]
            if cmd.startswith(self.work_prefix):
                cmd = "cd . && " + cmd[len(self.work_prefix):]
            result = run(root, cmd)
            expected = row["result"]["exit_code"]
            actual = result.get("exit_code")
            if type(actual) is not int or actual != expected:
                raise ValueError(f"Script call {row['call']} exited with {actual!r} on replay, "
                                 f"expected live exit code {expected}")
            yield dict(call=row["call"], duration_ns=result["duration_ns"], exit_code=actual)
            shutil.rmtree(root / "work")
            previous = {name: v for name, v in files.items() if name.startswith("obs/")}


def package_sha256(root):
    return ScriptPackage(root).sha256
