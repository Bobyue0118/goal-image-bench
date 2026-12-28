"""Thin MCP stdio adapter for a running environment."""

import json
import sys
from pathlib import Path

from mcp.server.fastmcp import FastMCP, Image
from mcp.types import CallToolResult, TextContent, Tool

from simple_rua.system import host
from .bridge import request as dispatch


def create_server(root, tools):
    # Only JSON schemas cross into this process. The trusted bridge validates
    # against their actual argument models before dispatch, including replay.
    path = root / "trace/robot_tools.json"
    catalog = (
        {entry["name"]: Tool(**entry) for entry in json.loads(path.read_text())} if path.exists() else {}
    )

    class RobotServer(FastMCP):
        async def list_tools(self):
            return [*await super().list_tools(), *(catalog[k] for k in tools if k in catalog)]

        async def call_tool(self, name, arguments):
            if name not in catalog or name not in tools:
                return await super().call_tool(name, arguments)
            reply = request(root, name, **arguments)
            return as_observation(reply) if "image" in reply else reply["data"]

    server = RobotServer("robot", log_level="WARNING")

    def request(root, tool, **args):
        return dispatch(root, tool, _rpc=server.get_context().request_id, **args)

    def image(reply):
        return Image(path=root / reply["image"])

    def as_observation(reply):
        text = json.dumps(reply["data"], separators=(",", ":"), allow_nan=False)
        return CallToolResult(content=[TextContent(type="text", text=text), image(reply).to_image_content()])

    def run(cmd: str) -> dict:
        return request(root, "run", cmd=cmd)["data"]

    run.__doc__ = host.SHELL_HELP

    def view_image(path: str) -> Image:
        """Show a PNG relative to work, including an observation's ../obs/ image_path."""
        return image(request(root, "view_image", path=path))

    def observe() -> CallToolResult:
        """Get a fresh camera image, its relative image_path and matching robot state."""
        return as_observation(request(root, "observe"))

    def observe_goal(index: int | None = None, label: str | None = None) -> CallToolResult:
        """Review one fixed goal with calibration by 1-based index (default 1) or unique label."""
        return as_observation(request(root, "observe_goal", index=index, label=label))

    def get_robot_spec() -> dict:
        """Read fixed robot specifications, coordinate conventions and limits."""
        return request(root, "get_robot_spec")["data"]

    def get_robot_state() -> dict:
        """Read current robot measurements without an image."""
        return request(root, "get_robot_state")["data"]

    def clock() -> dict:
        """Read elapsed and remaining evaluation time in MM:SS.mmm and seconds. No motion or image."""
        return request(root, "clock")["data"]

    builtins = (run, view_image, observe, observe_goal, get_robot_spec, get_robot_state, clock)
    missing = set(tools) - catalog.keys() - {f.__name__ for f in builtins}
    if missing:
        raise ValueError(f"Missing MCP tool definitions: {sorted(missing)}")
    for func in builtins:
        if func.__name__ in tools:
            server.add_tool(func)
    return server


if __name__ == "__main__":
    create_server(Path(sys.argv[1]), sys.argv[2:]).run()
