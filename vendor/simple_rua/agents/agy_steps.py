"""Read completed planner steps from the active Antigravity 1.6.5 conversation."""
from contextlib import closing
import re
import sqlite3

from simple_rua.recording.decisions import MissingEvidence


def _fields(data):
    """Iterate protobuf fields, including repeated call entries, without a CLI SDK."""
    pos = 0

    def varint():
        nonlocal pos
        value = 0
        for shift in range(0, 70, 7):
            if pos == len(data):
                break
            byte = data[pos]
            pos += 1
            value |= (byte & 127) << shift
            if byte < 128:
                return value
        raise MissingEvidence("Invalid Antigravity step varint")

    while pos < len(data):
        number, kind = divmod(varint(), 8)
        if not number or kind not in (0, 1, 2, 5):
            raise MissingEvidence("Unsupported Antigravity step field")
        if kind == 0:
            yield number, varint()
        else:
            size = varint() if kind == 2 else (8 if kind == 1 else 4)
            if pos + size > len(data):
                raise MissingEvidence("Truncated Antigravity step")
            yield number, data[pos:pos + size]
            pos += size


def _stamp(data):
    fields = dict(_fields(data))
    nanos = fields.get(2, 0)
    if not 0 <= nanos < 10**9:
        raise MissingEvidence("Invalid Antigravity timestamp")
    return fields[1] * 10**9 + nanos


def _rejected(conn, idx, key, name):
    # An unknown spelling can appear as an ACTIVE tool in stdout even though
    # the CLI never dispatched it. Require the native rejection of this exact ID.
    query = ("SELECT step_type, metadata, error_details FROM steps WHERE idx>? "
             "AND (step_type=15 OR (step_type=132 AND status=4)) ORDER BY idx")
    for kind, metadata, error in conn.execute(query, (idx,)):
        if kind == 15:
            break
        call = dict(_fields(dict(_fields(metadata))[4]))
        if (call[1].decode(), call[2].decode()) == (key, name):
            return dict(_fields(error))[2].startswith(f'unknown tool: "{name}"'.encode())
    return False


def planner_steps(home, session, after, tools):
    if not re.fullmatch(r"[a-zA-Z0-9_-]+", session):
        raise MissingEvidence("Invalid Antigravity conversation ID")
    db = home / ".gemini/antigravity-cli/conversations" / f"{session}.db"
    allowed = {"read_file", *("mcp_robot_" + tool for tool in tools)}
    # The current step can still be in the write-ahead log. Never use immutable=1.
    query = ("SELECT idx, metadata, step_payload FROM steps "
             "WHERE step_type=15 AND status=3 AND idx>? ORDER BY idx")
    with closing(sqlite3.connect(db.as_uri() + "?mode=ro", uri=True)) as conn:
        for idx, meta, payload in conn.execute(query, (after,)):
            try:
                times = dict(_fields(meta))
                response = dict(_fields(payload))[20]
                calls = []
                for tag, entry in _fields(response):
                    if tag == 7:
                        call = dict(_fields(entry))
                        key, name = call[1].decode(), call[2].decode()
                        if name not in allowed and _rejected(conn, idx, key, name):
                            continue
                        calls.append((key, name))
                yield idx, _stamp(times[1]), _stamp(times[8]), calls
            except (KeyError, TypeError, AttributeError, UnicodeError) as exc:
                raise MissingEvidence(f"Invalid Antigravity planner step {idx}") from exc
