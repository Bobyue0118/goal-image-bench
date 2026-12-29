"""Trusted, per-episode control socket. The MCP process never imports an environment."""
import asyncio
import io
import itertools
import json
import os
import secrets
import socketserver
import threading
import time
from contextlib import ExitStack, contextmanager

from simple_rua.environment import MotionResult, bridge_call
from .catalog import batch
from simple_rua.system import host

from . import sandbox


def request(root, tool, *, _rpc=None, **args):
    sender = dict(rpc_id=str(_rpc), client_pid=os.getpid(), sent_ns=time.monotonic_ns())
    with host.control_client(root, timeout=95) as (s, token):
        if token is not None:
            sender["token"] = token
        s.sendall(json.dumps([tool, args, sender], allow_nan=False).encode() + b"\n")
        with s.makefile("rb") as stream:
            reply = json.loads(stream.readline())
            if reply.pop("_receipt", False):
                s.sendall(f"{time.monotonic_ns()}\n".encode())
    if "error" in reply:
        raise ValueError(reply["error"])
    return reply


async def stream_request(root, tool, args, rpc_id, meta, send_lock, *, invalid_arguments=False):
    """Keep the stdio reader live while the simulation owns a pending reply."""
    sender = dict(rpc_id=rpc_id, client_pid=os.getpid(), sent_ns=time.monotonic_ns(), mcp_meta=meta)
    if invalid_arguments:
        sender["invalid_arguments"] = True
    loop = asyncio.get_running_loop()
    with ExitStack() as stack:
        # A full listen queue must not block the event loop that acknowledges
        # earlier calls. Serialize only the send side to preserve MCP order.
        async with send_lock:
            client = host.control_client(root, timeout=None)
            s, token = await asyncio.to_thread(stack.enter_context, client)
            if token is not None:
                sender["token"] = token
            s.setblocking(False)
            await loop.sock_sendall(s, json.dumps([tool, args, sender], allow_nan=False).encode() + b"\n")
        buf = bytearray()
        while not buf.endswith(b"\n"):
            chunk = await loop.sock_recv(s, 65536)
            if not chunk:
                raise ConnectionError("Robot bridge closed before returning a result")
            buf.extend(chunk)
        reply = json.loads(buf)
        if reply.pop("_receipt", False):
            await loop.sock_sendall(s, f"{time.monotonic_ns()}\n".encode())
    if invalid_arguments:
        if "error" not in reply:
            raise RuntimeError("The robot bridge accepted invalid MCP arguments")
    elif "error" in reply:
        raise ValueError(reply["error"])
    return reply


class Bridge:
    def __init__(self, root, env, log, shell, *, driver=None):
        self.driver = driver
        self.root, self.env, self.log = root, env, log
        self.timing = env.spec.metadata.get("host_timing", 0) >= 2
        self.catalog = dict(env.spec.tools)
        if any(t.motion for t in self.catalog.values()) and callable(getattr(env, "validate_actions", None)):
            self.catalog["execute"] = batch(self.catalog)
        self.allowed = {"observe", "get_robot_spec", "view_image", *self.catalog}
        if callable(getattr(driver, "read_clock", None)):
            self.allowed.add("clock")
        if env.spec.goals:
            self.allowed.add("observe_goal")
        if shell:
            self.allowed.add("run")
        if not shell or env.spec.metadata.get("backend") == "real_robot":
            self.allowed.add("get_robot_state")
        self.changed = threading.Condition()
        self.max_age = 3_000_000_000 // env.spec.fps
        self.revalidate = env.spec.metadata.get("revalidate_static_frames", False)
        self.latest = self.checked = None
        self.closed = False
        self.ids = itertools.count(1)
        self.scripts = None
        if shell and env.spec.metadata.get("deployment"):
            from simple_rua.recording.scripts import ScriptRecorder
            self.scripts = ScriptRecorder(root)

    def publish(self, sample):
        # Repeated video frames have no new pixels. Keep the state that
        # belongs to the rendered image, even if physics has advanced.
        if sample.rgb is None and not self.revalidate:
            return
        with self.changed:
            if sample.rgb is not None:
                self.latest = sample
            self.checked = sample
            self.changed.notify_all()

    def observe(self, key, end_tick=0, step=None, *, initial=None, confirmed=None):
        from PIL import Image
        requested_ns = time.monotonic_ns()

        def fresh():
            return self.closed or (self.latest is not None and self.latest.tick >= end_tick and
                                   time.monotonic_ns() - self.checked.mono_ns <= self.max_age)

        if initial is not None:
            sample, checked, name = initial, initial, "start.png"
        else:
            if confirmed is not None:
                sample = checked = confirmed
            elif self.driver:
                sample = checked = self.driver.observe(key, end_tick)
            else:
                with self.changed:
                    if not self.changed.wait_for(fresh, timeout=5):
                        raise TimeoutError(f"No fresh camera frame after tick {end_tick}")
                    if self.closed:
                        raise RuntimeError("Episode ended")
                    sample, checked = self.latest, self.checked
            name = f"step-{step:03}.png" if step else f"look-{key}.png"
        if self.driver and initial is None and confirmed is None:
            self.driver.image(key, sample)
        copied_ns = time.monotonic_ns()
        path = self.root / "obs" / name
        timing = {}
        if self.timing:
            encoded = io.BytesIO()
            Image.fromarray(sample.rgb).save(encoded, format="PNG", compress_level=1)
            before = time.monotonic_ns()
            with path.open("wb") as f:
                f.write(encoded.getbuffer())
            timing = dict(write_start_ns=before, write_end_ns=time.monotonic_ns(),
                          frame=(sample.host or {}).get("frame"), step=step,
                          checked_ns=checked.mono_ns, checked_tick=checked.tick)
        else:
            Image.fromarray(sample.rgb).save(path, compress_level=1)
        self.log("observation", id=key, image=name, sampled_tick=sample.tick, sampled_ns=sample.mono_ns,
                 requested_ns=requested_ns, copied_ns=copied_ns, min_tick=end_tick, **timing)
        return dict(image=f"obs/{name}", data=dict(image_path=f"../obs/{name}", state=sample.state))

    def motions(self, key, actions, meta):
        last = None
        error = None
        for index, action in enumerate(actions, 1):
            name = action["tool"]
            args = {k: v for k, v in action.items() if k != "tool"}
            try:
                result = self.env.execute(name, args)
            except (ValueError, RuntimeError) as exc:
                if last is None:
                    raise
                error = f"Action {index} ({name}) failed. Earlier actions ran. No later actions ran. {exc}"
                break
            if not isinstance(result, MotionResult):
                raise TypeError(f"{name} must return a MotionResult")
            last = result
            meta.update(step=result.step, motion=result.motion, waypoint=result.waypoint)
            if result.motion != "completed":
                error = f"Action {index} ({name}) {result.motion}"
                if "points" in args:
                    target = result.waypoint
                    start = "the starting pose" if target == 1 else f"waypoint {target - 1}"
                    error += f" while moving from {start} to waypoint {target}"
                if result.detail:
                    error += f". {result.detail}"
                error += ". No later actions ran."
                break
        reply = self.observe(key, last.end_tick, last.step)
        if error:
            reply["data"]["error"] = error
            meta["error"] = error
        return reply

    def dispatch(self, key, tool, args, meta):
        if tool not in self.allowed:
            raise ValueError(f"Tool unavailable: {tool}")
        if tool == "run":
            meta["shell_start_ns"] = time.monotonic_ns()
            try:
                if self.scripts:
                    return dict(data=self.scripts.run(key, args["cmd"], self.run_command))
                return dict(data=self.run_command(args["cmd"]))
            finally:
                meta["shell_end_ns"] = time.monotonic_ns()
        if tool == "get_robot_spec":
            return dict(data=self.env.spec.get_robot_spec())
        if tool == "clock":
            return dict(data=self.driver.read_clock())
        if tool == "view_image":
            name = f"view-{key}.png"
            (self.root / "trace" / name).write_bytes(sandbox.read_image(self.root, args["path"]))
            self.log("view", id=key, image=name)
            return dict(image="trace/" + name)
        if tool == "observe_goal":
            goal = self.env.spec.goal_at(**args)
            return dict(image=goal["image_path"].removeprefix("../"), data=goal)
        if tool == "observe":
            return self.observe(key)
        if tool in self.catalog:
            spec = self.catalog[tool]
            args = spec.validate(args)
            if spec.motion:
                return self.motions(key, [dict(tool=tool, **args)], meta)
        if tool == "execute":
            actions = args["actions"]
            meta["validate_start_ns"] = time.monotonic_ns()
            try:
                self.env.validate_actions(actions)
            finally:
                meta["validate_end_ns"] = time.monotonic_ns()
            return self.motions(key, actions, meta)
        return dict(data=self.env.execute(tool, args))

    def call(self, tool, args, sender=None):
        key = next(self.ids)
        self.log("tool.begin", id=key, tool=tool, arguments=args, **(sender if self.timing and sender else {}))
        meta = {}
        token = bridge_call.set(key)
        try:
            if getattr(self.driver, "client_clock", False):
                self.driver.begin(key, tool, sent_ns=sender["sent_ns"] if sender else None)
                try:
                    answer = self.dispatch(key, tool, args, meta)
                finally:
                    self.driver.complete(key, tool, meta)
            else:
                if self.driver:
                    self.driver.begin(key, tool)
                answer = self.dispatch(key, tool, args, meta)
                if self.driver:
                    self.driver.complete(key, tool, meta)
        except (ValueError, RuntimeError, OSError) as exc:
            self.log("tool.end", id=key, tool=tool, error=str(exc), **meta)
            return dict(error=str(exc))
        finally:
            bridge_call.reset(token)
        self.log("tool.end", id=key, tool=tool, result=answer, **meta)
        return answer

    @contextmanager
    def serve(self):
        bridge = self

        class Handler(socketserver.StreamRequestHandler):
            def handle(self):
                self.connection.settimeout(5)
                tool, args, sender = json.loads(self.rfile.readline(1024 * 1024))
                if token is not None:
                    supplied = sender.pop("token", None)
                    if not isinstance(supplied, str) or not secrets.compare_digest(supplied.encode(), token.encode()):
                        self.wfile.write(b'{"error":"Unauthorized"}\n')
                        return
                result = bridge.call(tool, args, sender)
                try:
                    receipt = getattr(bridge.driver, "client_clock", False)
                    if receipt:
                        result["_receipt"] = True
                    self.wfile.write(json.dumps(result, allow_nan=False).encode() + b"\n")
                    if receipt:
                        received_ns = int(self.rfile.readline(32))
                        bridge.log("tool.received", **sender, received_ns=received_ns)
                except (BrokenPipeError, ConnectionResetError):
                    bridge.log("tool.disconnected", tool=tool)

        with host.control_server(self.root, Handler) as (server, token):
            if self.driver:
                # Keep all simulation and rendering on the caller thread.
                def propagate(request, address):
                    raise
                server.handle_error = propagate
                server.timeout = .03
                if getattr(getattr(self.driver, "source", None), "streaming", False) is True:
                    from .channel import Channel
                    with Channel(server, token, self.driver.source) as channel:
                        yield channel
                else:
                    yield server
                return
            thread = threading.Thread(target=server.serve_forever, args=(.03,), daemon=True)
            thread.start()
            try:
                yield
            finally:
                with self.changed:
                    self.closed = True
                    self.changed.notify_all()
                server.shutdown()
                thread.join()
