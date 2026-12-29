"""Read committed task inputs without checking out or executing historical code."""

import re
import subprocess
import tomllib

from gib.registry import input_file, name, task_digest
from gib.registry.branch import digest


def git(path, *args):
    result = subprocess.run(["git", "--no-replace-objects", *args], cwd=path, capture_output=True)
    if result.returncode:
        raise ValueError(f"Cannot read task Git history. {result.stderr.decode().strip()}")
    return result.stdout


def committed(task, sha, *, folder, head="HEAD"):
    if not re.fullmatch(r"(?:[0-9a-f]{40}|[0-9a-f]{64})", sha):
        raise ValueError("Expected a full Git commit ID")
    if git(task.path, "cat-file", "-t", sha).strip() != b"commit":
        raise ValueError("Expected a Git commit")
    if sha != head:
        try:
            git(task.path, "merge-base", "--is-ancestor", sha, head)
        except ValueError as e:
            raise ValueError("Keep the evaluated commit in the PR history and fetch the full history") from e
    # The recorded folder locates the inputs in that commit, even after a rename.
    name(folder)
    files = {}
    for record in git(task.path, "-C", "..", "ls-tree", "-rz", sha, "--", folder).split(b"\0"):
        if not record:
            continue
        info, path = record.split(b"\t", 1)
        mode, _, oid = info.split()
        if mode not in (b"100644", b"100755"):
            raise ValueError("Only regular files are allowed in a task")
        relative = path.decode().removeprefix(folder + "/")
        if input_file(relative):
            files[relative] = oid.decode()
    if "task.toml" not in files:
        raise ValueError("Commit the task before gib eval")

    def read(name):
        return git(task.path, "cat-file", "blob", files[name])

    raw = tomllib.loads(read("task.toml").decode())
    cfg = raw["task"]
    required = {"scene.py", "score.py", "reference.py", "images/initial.png"}
    required.update(f"images/{label}.png" for label in raw["images"]["goals"])
    if missing := required - files.keys():
        raise ValueError(f"Commit all task inputs before gib eval. Missing {sorted(missing)}")
    if cfg["id"] != folder:
        raise ValueError("The historical manifest does not match its folder")
    return dict(
        version=cfg["version"],
        station=cfg["station"],
        goals=raw["images"]["goals"],
        time_limit_s=cfg["time_limit_s"],
        task_sha256=task_digest(files, read, legacy="name" not in cfg),
        patch_sha256=raw.get("simulator", {}).get("patch_sha256"),
    )


def snapshot(task):
    sha = git(task.path, "rev-parse", "--verify", "HEAD").decode().strip()
    if committed(task, sha, head=sha, folder=task.id)["task_sha256"] != task.digest():
        raise ValueError("Commit all task inputs before gib eval, including assets, images and local changes")
    return sha


def common_base(path, upstream, head):
    bases = git(path, "merge-base", "--all", upstream, head).decode().split()
    if len(bases) != 1:
        raise ValueError("Expected one unambiguous upstream merge base")
    return bases[0]


def verified_base(task, head, upstream, task_hash):
    """Recover the upstream runtime at publication without importing branch code."""
    root = task.path.parent.parent
    folder = f"tasks/{task.id}"
    packet = f"{folder}/submission.json"
    if git(root, "rev-parse", "--is-shallow-repository").strip() != b"false":
        raise ValueError("Fetch complete history to verify an older simulator")

    def published(rev):
        commit = git(root, "log", "--first-parent", "--no-renames", "-1", "--format=%H", rev, "--", packet)
        if not commit.strip():
            raise ValueError("Missing committed submission")
        return commit.decode().strip()

    if upstream is None:
        # On a release branch, reconstruct the PR from the merge that brought in this packet.
        merge = published(head)
        parents = git(root, "show", "-s", "--format=%P", merge).decode().split()
        if len(parents) != 2:
            raise ValueError("Expected an intact task merge for historical verification")
        upstream, head = parents
        if git(root, "diff", "--name-only", merge, head, "--", folder):
            raise ValueError("The integration merge changed the submitted task")

    # Merging a newer main into an open PR does not change the publishing commit.
    commit = published(head)
    base = common_base(root, upstream, commit)
    if base.encode() not in git(root, "rev-list", "--first-parent", upstream).splitlines():
        raise ValueError("Simulator base is not on the upstream first-parent history")
    if git(root, "diff", "--name-only", "--no-renames", base, commit, "--", f":(exclude){folder}"):
        raise ValueError("A task submission may change only its own task folder")
    if git(root, "cat-file", "blob", f"{commit}:{packet}") != (task.path / "submission.json").read_bytes():
        raise ValueError("Submission differs from its committed packet")
    if committed(task, commit, folder=task.id, head=head)["task_sha256"] != task_hash:
        raise ValueError("Task differs from its committed submission")

    def read(name):
        return git(root, "cat-file", "blob", f"{base}:src/gib/runtime/{name}")

    return digest(read), commit
