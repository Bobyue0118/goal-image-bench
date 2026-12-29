"""Codex-specific OTLP allowlist and request reconstruction."""
from collections import defaultdict
from dataclasses import replace
import json

from .base import ModelRequest

SPANS = {"try_run_sampling_request", "stream_request", "receiving_stream", "handle_responses"}
COUNTS = {"gen_ai.usage.input_tokens": "input_tokens",
          "gen_ai.usage.cache_read.input_tokens": "cached_input_tokens",
          "gen_ai.usage.cache_write.input_tokens": "cache_write_input_tokens",
          "gen_ai.usage.output_tokens": "output_tokens",
          "codex.usage.reasoning_output_tokens": "reasoning_output_tokens"}
SIGNALS = {"response.created": "created", "response.output_text.delta": "text",
           "response.function_call_arguments.delta": "arguments",
           "response.function_call_arguments.done": "arguments_ready",
           "response.custom_tool_call_input.delta": "arguments",
           "response.custom_tool_call_input.done": "arguments_ready",
           "response.output_item.done": "item_ready", "response.completed": "completed",
           "response.failed": "failed", "response.incomplete": "incomplete"}
DISCONNECT = "stream disconnected before completion:"


def select(packet):
    for resource in packet.get("resourceSpans", []):
        for scope in resource["scopeSpans"]:
            for span in scope["spans"]:
                if span["name"] not in SPANS:
                    continue
                attrs = span.get("attributes", [])
                model = next((v["value"].get("stringValue") for v in attrs if v["key"] == "model"), None)
                usage = {COUNTS[v["key"]]: int(v["value"]["intValue"])
                         for v in attrs if v["key"] in COUNTS}
                # Only the terminal handle_responses span marks consumption.
                if span["name"] == "handle_responses" and not usage:
                    continue
                yield dict(name=span["name"], trace=span["traceId"], span=span["spanId"],
                           parent=span.get("parentSpanId"), start=int(span["startTimeUnixNano"]),
                           end=int(span["endTimeUnixNano"]), usage=usage, model=model)
    for resource in packet.get("resourceLogs", []):
        for scope in resource["scopeLogs"]:
            for record in scope["logRecords"]:
                attrs = {a["key"]: next(iter(a["value"].values())) for a in record.get("attributes", [])
                         if a.get("value") and a["key"] in ("event.kind", "event.name", "service_tier",
                             "model_reasoning_effort", "model", "http.response.status_code", "error.message")}
                kind = attrs.get("event.kind")
                if kind in SIGNALS:
                    row = dict(signal=SIGNALS[kind], at=int(record["observedTimeUnixNano"]))
                    if kind == "response.completed" and str(attrs.get("error.message", "")).startswith(DISCONNECT):
                        # Codex reuses response.completed for a broken stream. Never export the message.
                        row["signal"] = "disconnected"
                    if "service_tier" in attrs or "model_reasoning_effort" in attrs:
                        row.update(tier=attrs.get("service_tier"), effort=attrs.get("model_reasoning_effort"),
                                   model=attrs.get("model"))
                    yield row
                elif (attrs.get("event.name") == "codex.api_request"
                      and int(attrs.get("http.response.status_code", 0)) >= 400):
                    yield dict(signal="http_error", at=int(record["observedTimeUnixNano"]),
                               status=int(attrs["http.response.status_code"]))


def requests(trace):
    """Use the dispatch and response boundary, never the surrounding tool lifetime."""
    path = trace / "codex-timing.jsonl"
    if not path.exists():
        return
    with path.open() as stream:
        yield from reconstruct(map(json.loads, stream))


def reconstruct(batches, *, live=False):
    spans, signals = {}, set()
    for batch in batches:
        for row in batch["records"]:
            if "signal" in row:
                signals.add((row["at"], row["signal"]))
            else:
                key = (row["trace"], row["span"])
                if key in spans:
                    if spans[key][0] != row:
                        raise ValueError(f"Conflicting Codex span {key}")
                    continue
                spans[key] = row, batch["mono_ns"] - batch["wall_ns"]

    # Span batches can arrive out of order. A killed process may only have
    # exported children. Retain those counters separately if their link is lost.
    groups = defaultdict(list)
    for (tid, sid), (row, offset) in spans.items():
        if row["name"] == "try_run_sampling_request":
            groups[tid, sid].append((row, offset))
        elif row["name"] == "stream_request":
            groups[tid, row["parent"]].append((row, offset))
        elif row["name"] == "handle_responses" and row["usage"]:
            parent = spans.get((tid, row["parent"]))
            root = parent[0]["parent"] if parent else sid
            groups[tid, root].append((row, offset))

    windows = []
    for (tid, sid), group in groups.items():
        outer = next((r for r, _ in group if r["name"] == "try_run_sampling_request"), None)
        sends = sorted(((r, o) for r, o in group if r["name"] == "stream_request"),
                       key=lambda pair: pair[0]["start"])
        if live and not sends:
            continue  # Parent and usage batches may arrive before the dispatch.
        # Multiple dispatches under one sampling span are separate attempts.
        for i, (send, offset) in enumerate(sends or [(None, group[0][1])]):
            first = send or outer or group[0][0]
            lo = first["start"]
            hi = outer["end"] if outer else None
            if i + 1 < len(sends):
                hi = sends[i+1][0]["start"] - 1
            usage = [r for r, _ in group if r["usage"] and r["end"] >= lo and (hi is None or r["end"] <= hi)]
            if len(usage) > 1:
                raise ValueError(f"Ambiguous Codex usage for {tid}/{sid}")
            points = {}
            if outer and i == 0:
                points.update(sampling_start=outer["start"]+offset, sampling_end=outer["end"]+offset)
            if send:
                points["dispatch"] = lo+offset
            if usage:
                points["usage"] = usage[0]["end"]+offset
            key = sid if len(sends) <= 1 else send["span"]
            row = ModelRequest(
                id=f"{tid}/{key}", start_ns=points.get("dispatch"), points=points,
                timing_source="codex.stream_request" if send else None,
                usage=usage[0]["usage"] if usage else {}, model=outer.get("model") if outer else None,
                status="unlinked_usage" if usage and not send and not outer else "partial",
            )
            windows.append((lo, hi, offset, row))

    # SSE logs may lack IDs. Never assign a signal to overlapping windows.
    for at, kind in sorted(signals):
        hits = [(offset, row) for lo, hi, offset, row in windows
                if lo <= at and (live if hi is None else at <= hi)]
        if len(hits) == 1:
            offset, row = hits[0]
            row.points.setdefault(kind, at+offset)
    for _, _, _, row in sorted(windows, key=lambda w: w[0]):
        terminal = next((k for k in ("failed", "incomplete", "disconnected", "completed", "http_error")
                         if k in row.points), None)
        if row.start_ns is not None and terminal:
            status = "failed" if terminal in ("disconnected", "http_error") else terminal
            yield replace(row, end_ns=row.points[terminal], status=status)
        else:
            yield row
