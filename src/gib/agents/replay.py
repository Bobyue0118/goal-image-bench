import asyncio
import json
import sys
from pathlib import Path

from simple_rua.agents.base import ToolError
from simple_rua.recording.causal import FORMAT
from simple_rua.recording.decisions import MissingEvidence


async def replay(call, update):
    """The owner schedules frozen inputs. The client can have more than one outstanding RPC."""
    program = json.loads((Path(sys.argv[1]) / "trace/input.json").read_text())

    async def send(event):
        try:
            await call(event["tool"], **event["arguments"])
        except ToolError:
            if not event.get("rejected"):
                raise
        else:
            if event.get("rejected"):
                raise MissingEvidence(f"Previously rejected input was accepted: {event['id']}")

    events = (c for g in program["requests"] for c in g["calls"] if "id" in c)
    if program["schema"] == FORMAT:
        await asyncio.gather(*(send(event) for event in events))
    else:
        for event in events:
            await send(event)
