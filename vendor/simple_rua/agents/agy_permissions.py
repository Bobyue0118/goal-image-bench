"""Antigravity tool policy and native step receipts. Never copy tool output."""
import time
import json
from pathlib import Path
import re
import sys


def decide(home, request):
    call = request["toolCall"]
    if call["name"].startswith("mcp_robot_"):
        config = json.loads((home / ".gemini/config/mcp_config.json").read_text())
        if call["name"].removeprefix("mcp_robot_") in config["mcpServers"]["robot"]["enabledTools"]:
            return "allow"
    if call["name"] == "read_file":
        brain = home / ".gemini/antigravity-cli/brain"
        path = Path(call["args"].get("Path", ""))
        root = home.parent.parent
        allowed = path.suffix.lower() == ".png" and (
            path.is_relative_to(root / "work") or path.parent == root / "obs")
        if path.is_relative_to(brain):
            pattern = re.escape(request["conversationId"]) + r"/\.system_generated/steps/\d+/media_\d+\.png"
            allowed = re.fullmatch(pattern, path.relative_to(brain).as_posix())
        if (allowed and path.is_absolute() and path.is_file() and path.resolve() == path
                and path.stat().st_nlink == 1 and path.stat().st_size <= 16 * 1024 * 1024):
            with path.open("rb") as image:
                if image.read(8) == b"\x89PNG\r\n\x1a\n":
                    return "auto_approve"
    return "deny"


if __name__ == "__main__":
    at_ns = time.monotonic_ns()
    home = Path.home()
    request = json.load(sys.stdin)
    call = request.get("toolCall") or {}
    phase = request["hookEventName"]
    mode = sys.argv[1] if len(sys.argv) > 1 else None
    if phase == "PreInvocation" and mode == "login":
        decision = None
    elif mode == "v1" and not call["name"].startswith("mcp_robot_"):
        decision = "deny"
    elif phase == "PostToolUse" and mode == "login":
        decision = "allow"
    else:
        decision = decide(home, request)
    event = dict(name=call.get("name"), decision=decision, model=request.get("modelName"),
                 step=request.get("stepIdx"), session=request["conversationId"])
    path = home.parent / "permissions.jsonl"
    if mode in ("v1", "login"):
        path = Path(sys.argv[2])
        error = request.get("error", "")
        event.update(phase=phase, at_ns=at_ns, call_id=call.get("id"),
                     transport_error=str(error).endswith(": timed out"))
    elif call["name"] == "read_file":
        event["path"] = call["args"].get("Path")
    with path.open("a") as f:
        f.write(json.dumps(event) + "\n")
    print(json.dumps(dict(decision=decision) if decision else {}))
