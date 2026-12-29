import json
import os
from pathlib import Path
import shlex
import sys

from simple_rua.system import host
from .agy_v1 import GeminiAdapter
from .base import ROBOT_TIMEOUT_S, Harness, Launch, ModelRequest, Opening


class Antigravity(GeminiAdapter, Harness):
    name = "agy"
    session_env = ("AGY_USE_LOGIN", "SSH_TTY", "GEMINI_API_KEY")

    audited = True

    def configure_evaluation(self, launch):
        if launch.image_delivery == "read_file":
            self.evaluation.allowed = ("read_file",)
        return launch

    def observe_evaluation(self, event, stamp):
        ev = self.evaluation
        self.observe_native(event)
        step = event.get("step_update", {})
        if step.get("step_type") == "tool":
            tool = step.get("tool_name")
            if tool == "read_file":
                if not self.login and step["state"] in ("ACTIVE", "DONE"):
                    ev.native(tool, step["step_index"], step["state"] == "ACTIVE", stamp)
            elif not self.login or step["state"] == "DONE":
                ev.check_tool(tool, "mcp_robot_")

    @classmethod
    def model_requests(cls, trace):
        if (trace / "agy-provider.jsonl").is_file():
            from .transport import requests
            yield from requests(trace, cls.name)
            return
        steps = trace / "agy-steps.jsonl"
        login = steps.is_file()
        if (trace / "adapter.json").exists() and not login:
            raise ValueError("Antigravity Adapter v1 lacks provider receipts")
        # Account mode exposes completed, timed steps through the CLI itself.
        seen = {}
        model = None
        with (trace / cls.trace_name).open() as stream:
            for line in stream:
                row = json.loads(line)
                event = row["event"]
                if event.get("event") == "init":
                    model = event["init"]["model"]
                step = event.get("step_update", {})
                if step.get("step_type") != "agent_response" or step.get("state") != "DONE":
                    continue
                key = f'{step["conversation_id"]}/{step["step_index"]}'
                usage = step.get("usage") or {}
                if key in seen:
                    if usage != seen[key]:
                        raise ValueError(f"Conflicting Antigravity step usage: {key}")
                    continue
                seen[key] = usage
                if login:
                    continue
                complete = {"input_tokens", "output_tokens"} <= usage.keys()
                interval = {}
                if "duration_seconds" in step:
                    end = row["mono_ns"]
                    interval = dict(start_ns=end-round(step["duration_seconds"] * 1e9), end_ns=end,
                                    timing_source="agy.agent_response")
                yield ModelRequest(key, **interval, points={"receipt": row["mono_ns"]}, usage=usage,
                                   model=model, status="completed" if complete else "partial")
        if login:
            with steps.open() as stream:
                for line in stream:
                    data = json.loads(line)
                    yield ModelRequest(**data, usage=seen.get(data["id"], {}))

    @classmethod
    def native_usage(cls, trace):
        # On interruption this may also include tokens from an unfinished request.
        with (trace / cls.trace_name).open() as stream:
            for line in stream:
                event = json.loads(line)["event"]
                if event.get("event") == "result" and event["result"].get("usage"):
                    yield event["result"]["usage"]

    def prepare(self, opening: Opening) -> Launch:
        env = self.environment()
        test_url = self.test_url
        robot, tools = self.robot(opening), opening.tools
        prompt = opening.prompt()
        login = not test_url and os.getenv("AGY_USE_LOGIN") == "1"
        v1 = hasattr(self, "evaluation")
        if v1:
            self.prepare_adapter(login)
        if login and not host.AGY_LOGIN:
            raise RuntimeError("Use the Gemini API provider. This host does not support AGY_USE_LOGIN.")
        path = self.home / ".gemini/config/mcp_config.json"
        path.parent.mkdir(parents=True, exist_ok=True)
        robot.update(enabledTools=sorted(tools), tools={k: {"eager":True} for k in tools},
                     timeoutSeconds=ROBOT_TIMEOUT_S)
        path.write_text(json.dumps({"mcpServers":{"robot":robot}}))
        profile = path.parent / "agents/robot.md"
        profile.parent.mkdir(exist_ok=True)
        readers = "read_file" if login else ""
        profile.write_text(f"---\nname: robot\ndescription: Operate the robot\ntools: [{readers}]\n---\nUse only the provided tools.\n")
        permissions = dict(allow=[f"mcp(robot/{t})" for t in sorted(tools)],
                           deny=[f"{t}(*)" for t in ("command","read_file","write_file",
                                                   "read_url","execute_url","download_url")])
        settings = self.home / ".gemini/antigravity-cli/settings.json"
        settings.parent.mkdir(exist_ok=True)
        if login or v1:
            gate = shlex.quote(str(Path(__file__).with_name("agy_permissions.py")))
            mode = f" {'login' if login else 'v1'} {shlex.quote(str(self.probe))}" if v1 else ""
            cmd = f"""{shlex.quote(sys.executable)} -ISB {gate}{mode} || echo '{{"decision":"deny"}}'"""
            hook = dict(matcher=".*", hooks=[dict(type="command", command=cmd, timeout=5)])
            hooks = dict(PreToolUse=[hook])
            if v1:
                hooks["PostToolUse"] = [hook]
                if login:
                    hooks["PreInvocation"] = hook["hooks"]
            (path.parent / "hooks.json").write_text(json.dumps(dict(robot=hooks)))
        if login:
            permissions["deny"].remove("read_file(*)")
            settings.write_text(json.dumps(dict(permissions=permissions), indent=2))
            paths = [str((self.out / "work" / p).resolve(strict=True)) for p in opening.images]
            prompt += ("\nRobot tool names have the mcp_robot_ prefix, for example mcp_robot_run. "
                       "Use read_file directly for the opening images in the order above: "
                       + ", ".join(paths) + ". For later robot images use read_file on the returned media PNG path. "
                       "You may also read PNGs in work and ../obs.")
            if tools:
                # The CLI selects its file-based login on SSH. Never copy credentials into a run.
                env["SSH_TTY"] = os.environ["SSH_TTY"]
                cred = settings.parent / "antigravity-oauth-token-unified"
                src = Path.home() / ".gemini/antigravity-cli" / cred.name
                cred.symlink_to(src.resolve(strict=True))
                self.stack.callback(cred.unlink, missing_ok=True)
                (settings.parent / (cred.name + "-session")).touch(mode=0o600)
        else:
            settings.write_text(json.dumps(dict(modelProvider="gemini",permissions=permissions),indent=2))
        if tools and not login:
            from .gemini import provider
            prompt = opening.prompt(attachments=True)
            env.update(provider(self, opening))
        argv = ["agy", "--no-server", "--agent", "robot", "--model", self.model, "--disable-slash-commands",
                "--output-format", "stream-json", "-p", prompt]
        return Launch(argv, env, "read_file" if login else "attachments")

    @staticmethod
    def submitted(event):
        return event.get("event") == "result" and event["result"]["status"] == "SUCCESS"

    @staticmethod
    def events(event):
        if event["event"] == "result":
            if event["result"]["status"] == "SUCCESS":
                yield dict(event="message", text=event["result"]["response"])
            else:
                yield dict(event="agent.error", info=event)
        elif event["event"] == "error":
            yield dict(event="agent.error", info=event)

    @staticmethod
    def shutdown_warning(first, info, code):
        sid = first.get("conversation_id")
        report = info.get("result", {})
        return (first.get("event") == "init" and sid and code == 1
                and info.get("event") == "result" and report.get("conversation_id") == sid
                and report.get("status") == "ERROR" and report.get("error") == "interrupted"
                and report.get("finished_reason") == "interrupted")
