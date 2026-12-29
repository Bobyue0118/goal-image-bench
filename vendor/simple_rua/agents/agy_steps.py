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


def planner_steps(home, session, after):
    if not re.fullmatch(r"[a-zA-Z0-9_-]+", session):
        raise MissingEvidence("Invalid Antigravity conversation ID")
    db = home / ".gemini/antigravity-cli/conversations" / f"{session}.db"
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
                        calls.append((call[1].decode(), call[2].decode()))
                yield idx, _stamp(times[1]), _stamp(times[8]), calls
            except (KeyError, TypeError, AttributeError, UnicodeError) as exc:
                raise MissingEvidence(f"Invalid Antigravity planner step {idx}") from exc
