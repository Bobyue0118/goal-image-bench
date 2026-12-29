"""Accept ordered MCP packets on the simulation thread, with independent reply lifetimes."""
from collections import deque
from contextlib import AbstractContextManager
from dataclasses import dataclass
import json
import secrets
import select
import time

from simple_rua.recording.decisions import MissingEvidence


@dataclass
class Packet:
    tool: str
    args: dict
    sender: dict
    socket: object


class Channel(AbstractContextManager):
    def __init__(self, server, token, source):
        self.server, self.token, self.source = server, token, source
        self.queue = deque()
        self.open = set()

    def __exit__(self, *exc):
        for sock in self.open:
            sock.close()

    def poll(self, timeout=0):
        """Only read new requests here. The owner thread decides when to send each reply."""
        if not select.select([self.server], [], [], timeout)[0]:
            return
        sock, _ = self.server.get_request()
        self.open.add(sock)
        sock.settimeout(5)  # Only for a local packet or ACK, never for simulation or model evidence.
        with sock.makefile("rb") as incoming:
            line = incoming.readline(1024 * 1024)
        if not line.endswith(b"\n"):
            raise MissingEvidence("Incomplete or oversized robot packet")
        tool, args, sender = json.loads(line)
        if self.token is not None:
            supplied = sender.pop("token", None)
            if not isinstance(supplied, str) or not secrets.compare_digest(supplied, self.token):
                raise MissingEvidence("Unauthorized control client")
        self.source.arrive(sender)
        self.queue.append(Packet(tool, args, sender, sock))

    def reply(self, packet, answer):
        sock = packet.socket
        try:
            sock.sendall(json.dumps(dict(answer, _receipt=True), allow_nan=False).encode() + b"\n")
            with sock.makefile("rb") as incoming:
                line = incoming.readline(32)
            if not line.endswith(b"\n"):
                raise MissingEvidence("Missing robot transport acknowledgement")
            received = int(line)
            if not packet.sender["sent_ns"] <= received <= time.monotonic_ns():
                raise MissingEvidence("Invalid robot transport time")
            return received
        except (ValueError, OSError) as exc:
            raise MissingEvidence("Robot transport disconnected before acknowledgement") from exc
        finally:
            self.open.remove(sock)
            sock.close()
