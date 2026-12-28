"""Shared shell preflight, command I/O and image validation. Hosts own confinement."""
from pathlib import Path
import subprocess
import tempfile
import threading
import time

from simple_rua.system import host


def run(root: Path, cmd: str, *, cpus=None) -> dict:
    """The command arrives on stdin, never as a launcher argument or environment value."""
    root = root.resolve()
    if host.confinement is None:
        raise RuntimeError("This host requires a prepared analysis session")
    args, env = host.confinement.command(root, cpus=cpus) if cpus else host.confinement.command(root)
    payload = cmd.encode()
    with tempfile.TemporaryFile(dir=root) as log:
        opts = dict(stdout=log, stderr=subprocess.STDOUT, env=env)
        if cpus:
            # A timed subprocess.wait polls at up to 50 ms intervals. Block on exit
            # for measurement, keeping a separate watchdog for the host launcher.
            start = time.monotonic_ns()
            with subprocess.Popen(args, stdin=subprocess.PIPE, **opts) as result:
                watchdog = threading.Timer(40, result.kill)
                watchdog.start()
                try:
                    result.communicate(payload)
                    elapsed = time.monotonic_ns() - start
                finally:
                    watchdog.cancel()
            if result.returncode < 0:
                raise RuntimeError("Reference launcher terminated unexpectedly")
        else:
            result = subprocess.run(args, input=payload, timeout=40, **opts)
        log.seek(0)
        if cpus and log.readline(1024) != host.confinement.READY:
            raise RuntimeError("Reference sandbox failed before launching the command")
        data = log.read(65537)
    return {"exit_code": result.returncode, "output": data[:65536].decode(errors="replace"),
            "truncated": len(data) > 65536, **({"duration_ns": elapsed} if cpus else {})}


def read_image(root: Path, path: str) -> bytes:
    """Validate the path and PNG after the host checks file identity and link rules."""
    p = Path(path)
    if p.drive or p.root:
        raise ValueError("Use a relative PNG path in work or ../obs")
    parts = p.parts[1:] if p.parts[:2] == ("..", "obs") else ("work", *p.parts)
    if len(parts) < 2 or ".." in parts:
        raise ValueError("Images must be in work or ../obs")
    data = host.read_image_file(root, parts, 16 * 1024 * 1024)
    if len(data) > 16 * 1024 * 1024 or not data.startswith(b"\x89PNG\r\n\x1a\n"):
        raise ValueError("Expected a PNG of at most 16 MiB")
    return data


def check(root: Path) -> None:
    """Exercise the actual command boundary before exposing run to an agent."""
    if host.confinement is None:
        raise RuntimeError("This host requires a prepared analysis session")
    result = run(root, host.confinement.PROBE)
    if result["exit_code"] or result["output"].strip() != "ok":
        raise RuntimeError(f"Sandbox preflight failed ({host.confinement.HINT}): {result}")
