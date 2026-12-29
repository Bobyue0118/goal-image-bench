"""Retain deterministic control and video evidence separately from host telemetry."""

import json
from itertools import zip_longest

import av

from gib.protocol import CONTROL_HZ
from gib.registry import write_json
from gib.registry.evidence import digest, read

REPLAY = (
    "trace/interface.json",
    "trace/robot_tools.json",
    "goals.json",
    "frames.jsonl",
    "events.jsonl",
    "trace/target_costs.json",
    "video/timeline.jsonl",
    "score.json",
)


def line(stream, row):
    stream.write(json.dumps(row, separators=(",", ":"), sort_keys=True, allow_nan=False) + "\n")


def finalize(run, wall_ns):
    trace = run / "trace"
    invocation = read(trace / "invocation.json")
    write_json(
        trace / "interface.json",
        {k: invocation[k] for k in ("task", "goals", "tools", "robot", "instruction")},
    )
    legacy = {}
    counters = dict(
        protections=0,
        committed_physics_ns=0,
        committed_render_ns=0,
        committed_encode_ns=0,
    )
    with (trace / "session.jsonl").open() as src, (run / "events.jsonl").open("x") as out:
        for row in map(json.loads, src):
            if row["source"] != "environment":
                continue
            kind, data = row["event"], row.get("data", {})
            if kind == "lookahead.commit":
                # Older recordings have private work counters. New runs never emit this event.
                if not legacy:
                    legacy = dict(
                        windows=0,
                        kept=0,
                        dropped=0,
                        rollbacks=0,
                        barriers=0,
                        discarded_ticks=0,
                        checkpoint_ns=0,
                        restore_ns=0,
                        render_rebuild_ns=0,
                        peak_state_bytes=0,
                        peak_window_rgb_bytes=0,
                        peak_encoded_bytes=0,
                    )
                legacy["windows"] += 1
                for stat in ("discarded_ticks", "checkpoint_ns", "restore_ns", "render_rebuild_ns"):
                    legacy[stat] += data[stat]
                for stat, key in (
                    ("kept", "frames"),
                    ("dropped", "dropped"),
                    ("rollbacks", "rollback"),
                    ("barriers", "safety_barrier"),
                ):
                    legacy[stat] += data[key]
                for stat, key in (
                    ("peak_state_bytes", "state_bytes"),
                    ("peak_window_rgb_bytes", "rgb_bytes"),
                    ("peak_encoded_bytes", "encoded_bytes"),
                ):
                    legacy[stat] = max(legacy[stat], data[key])
            elif kind.startswith(("motion.", "safety.")):
                at_ns = row["tick"] * (10**9 // CONTROL_HZ)
                if kind == "safety.trigger":
                    at_ns = data["at_ms"] * 10**6
                    counters["protections"] += 1
                fields = {k: v for k, v in data.items() if not k.startswith("plan_")}
                line(out, dict(event=kind, time_ns=at_ns, data=fields))
    video = run / "video"
    with (
        (video / "frames.jsonl").open() as src,
        (video / "timeline.jsonl").open("x") as out,
        av.open(str(video / "scene.mp4")) as clip,
    ):
        packets = (p for p in clip.demux(video=0) if p.size)
        for i, (row, packet) in enumerate(zip_longest(map(json.loads, src), packets)):
            if (
                row is None
                or packet is None
                or row["frame"] != i
                or packet.pts is None
                or packet.pts * packet.time_base * 10**6 != row["pts_us"]
            ):
                raise ValueError(f"Video timestamp mismatch at frame {i}")
            line(out, {k: row[k] for k in ("frame", "target_ns", "tick", "pts_us", "terminal")})
            h = row["host"]
            counters["committed_physics_ns"] += sum(b - a for a, b in h["advances"])
            if "stage_end_ns" in h:
                # For a pre-encoded frame the later encode interval only muxes the packet.
                counters["committed_encode_ns"] += h["stage_end_ns"] - h["stage_start_ns"]
            for key in ("render", "encode"):
                counters[f"committed_{key}_ns"] += h[key + "_end_ns"] - h[key + "_start_ns"]
    write_json(run / "performance.json", dict(host_session_ns=wall_ns, **legacy, **counters))


def compare_replay(run, out):
    matches = {f: digest(run / f) == digest(out / f) for f in REPLAY}
    write_json(out / "comparison.json", matches)
    first = {}
    for f, match in matches.items():
        if match or not f.endswith(".jsonl"):
            continue
        with (run / f).open() as a, (out / f).open() as b:
            for i, (before, after) in enumerate(zip_longest(a, b), 1):
                if before != after:
                    first[f] = i
                    break
    if not all(matches.values()):
        raise ValueError(
            f"Replay diverged in {[k for k, v in matches.items() if not v]}. First different rows {first}"
        )
    return matches
