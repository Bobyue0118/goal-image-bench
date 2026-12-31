"""Linux backend of the command sandbox. Requires Landlock and user systemd."""

import ctypes
import errno
import os
import socket
import stat
import struct
import sys
import tempfile
from pathlib import Path

# Default-deny. In particular, Landlock alone does not cover chmod, xattrs, timestamps
# or connections to local sockets. Leave those, /proc inspection and networking out.
SYSCALLS = """
@basic-io @io-event @signal @timer
access faccessat faccessat2 getcwd chdir fchdir getdents getdents64
open openat openat2 creat newfstatat stat lstat fstat statx statfs fstatfs
mkdir mkdirat rmdir rename renameat renameat2 unlink unlinkat symlink symlinkat
link linkat ftruncate truncate fcntl flock fsync fdatasync fadvise64
pipe pipe2 sendfile copy_file_range
clone vfork fork wait4 waitid uname sysinfo getrusage getcpu madvise mremap
ioctl prctl landlock_create_ruleset landlock_add_rule landlock_restrict_self
"""
PROPERTIES = (
    "NoNewPrivileges=yes", "SystemCallArchitectures=native",
    "SystemCallFilter=" + " ".join(SYSCALLS.split()), "SystemCallErrorNumber=EOPNOTSUPP",
    "SystemCallFilter=~prlimit64", "RestrictNamespaces=yes",
    "TasksMax=32", "MemoryMax=1G", "RuntimeMaxSec=30s", "TimeoutStopSec=2s",
    "LimitFSIZE=64M", "LimitCORE=0", "UMask=0077",
)
HINT = "check the user systemd journal"
PROBE = 'set -e; ls "$OBS" >/dev/null; f=$(mktemp); echo ok > "$f"; cat "$f"; rm "$f"'


READY = b"simple-rua: sandbox ready\n"


def python_executable():
    root = Path(sys.prefix).resolve() / "agent-python"
    python = (root / "python").resolve()
    # Both the interpreter and its sibling lib/ must stay under the private prefix.
    if not python.is_file() or not python.parent.parent.is_relative_to(root):
        raise RuntimeError("Missing private Python 3.12. Run bash scripts/setup-agent.sh")
    return python


def command(root, *, cpus=None):
    args = ["/usr/bin/systemd-run", "--user", "--quiet", "--pipe", "--wait", "--collect"]
    args += ["--property=" + prop for prop in PROPERTIES]
    if cpus is not None:
        # The user service manager launches the payload, not the process calling systemd-run.
        args.append("--property=CPUAffinity=" + " ".join(map(str, cpus)))
    args += [str(python_executable()), "-ISB", str(Path(__file__).resolve()), str(root)]
    if cpus is not None:
        args.extend(map(str, cpus))
    return args, {"PATH": "/usr/bin", "XDG_RUNTIME_DIR": f"/run/user/{os.getuid()}"}


def _ruleset(abi):
    if abi < 3:
        raise RuntimeError(f"Landlock ABI 3+ required for file truncation protection, found {abi}")
    # TRUNCATE arrived in ABI 3. ABI 4 adds TCP rules, but seccomp already denies sockets.
    all_fs = (1 << (16 if abi >= 5 else 15)) - 1
    attrs = struct.pack("=Q", all_fs)
    if abi >= 4:
        attrs += struct.pack("=Q", 0)
    if abi >= 6:
        attrs += struct.pack("=Q", 3)  # Scope abstract Unix sockets and signals.
    # No character/block devices, named sockets or device ioctls.
    writable = all_fs & ~((1 << 6) | (1 << 9) | (1 << 11) | (1 << 15))
    return attrs, writable


def restrict(work, obs):
    # Linux x86-64 syscall numbers.
    if os.uname().machine != "x86_64":
        raise RuntimeError("This sandbox requires Linux x86-64")
    libc = ctypes.CDLL(None, use_errno=True)

    def syscall(number, *args):
        rv = libc.syscall(number, *args)
        if rv < 0:
            e = ctypes.get_errno()
            raise OSError(e, f"Landlock syscall {number}: {os.strerror(e)}")
        return rv

    pr_get_no_new_privs, pr_get_seccomp = 39, 21
    if (libc.prctl(pr_get_no_new_privs, 0, 0, 0, 0) != 1 or
            libc.prctl(pr_get_seccomp, 0, 0, 0, 0) != 2):
        raise RuntimeError("Missing no_new_privs or seccomp filter")
    attrs, writable = _ruleset(syscall(444, 0, 0, 1))
    execute, write, read, listing = 1, 2, 4, 8
    rules = syscall(444, attrs, len(attrs), 0)
    # Only the private interpreter and its libraries are visible from the project environment.
    python = Path(sys.executable)
    for path, rights in (
        (work, writable), (obs, read | listing),
        (python, execute | read), (python.parent.parent / "lib", read | listing),
        ("/usr/bin", execute | read | listing),
        ("/usr/lib", execute | read | listing),
        ("/etc/ld.so.cache", read), ("/dev/null", read | write),
        # Standalone CPython builds without getrandom() read their hash seed here.
        ("/dev/urandom", read),
    ):
        fd = os.open(path, os.O_PATH | os.O_NOFOLLOW | os.O_CLOEXEC)
        try:
            if stat.S_ISLNK(os.fstat(fd).st_mode):
                raise ValueError(f"Unexpected symlink at {path}")
            syscall(445, rules, 1, struct.pack("=Qi", rights, fd), 0)
        finally:
            os.close(fd)
    syscall(446, rules, 0)
    os.close(rules)
    return "/usr/bin/bash", {"PATH": f"{python.parent}:/usr/bin"}


def _verify(work, obs):
    """Run these checks inside the single-threaded helper, before any agent code."""
    for name, operation in {
        "list the run": lambda: os.listdir(work.parent), "read its source": lambda: open(__file__, "rb"),
        "open a device": lambda: open("/dev/zero", "rb"), "signal its parent": lambda: os.kill(os.getppid(), 0),
        "write observations": lambda: tempfile.TemporaryFile(dir=obs), "create a socket": socket.socket,
        "create a local socket": lambda: socket.socket(socket.AF_UNIX),
    }.items():
        try:
            operation()
        except OSError as exc:
            if exc.errno not in (errno.EACCES, errno.EPERM, errno.EOPNOTSUPP):
                raise
        else:
            raise RuntimeError(f"Sandbox allowed the shell to {name}")


if __name__ == "__main__":
    root = Path(sys.argv[1])
    work, obs = root / "work", root / "obs"
    bash, paths = restrict(work, obs)
    _verify(work, obs)
    os.chdir(work)
    env = dict(HOME=str(work), TMPDIR=str(work), OBS=str(obs), LANG="C.UTF-8",
               PYTHONDONTWRITEBYTECODE="1", OPENBLAS_NUM_THREADS="1", **paths)
    command_text = sys.stdin.read()
    if sys.argv[2:]:
        if os.sched_getaffinity(0) != set(map(int, sys.argv[2:])):
            raise RuntimeError("Sandbox CPU affinity mismatch")
        os.write(1, READY)
    os.execve(bash, ["bash", "--noprofile", "--norc", "-c", command_text], env)
