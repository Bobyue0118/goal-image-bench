import json
import sys
from pathlib import Path

from simple_rua.agents.base import ToolError
from simple_rua.recording.decisions import MissingEvidence


async def replay(call, update):
    """Trusted MCP client. Only invoke registered tools. Script code stays in the sandbox."""
    path = Path(sys.argv[1]) / "trace/input.json"
    for group in json.loads(path.read_text())["requests"]:
        for event in group["calls"]:
            if "id" in event:
                try:
                    await call(event["tool"], **event["arguments"])
                except ToolError:
                    if not event.get("rejected"):
                        raise
                else:
                    if event.get("rejected"):
                        raise MissingEvidence(f"Previously rejected input was accepted: {event['id']}")
