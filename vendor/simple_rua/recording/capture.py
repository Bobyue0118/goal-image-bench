"""Record the environment's public camera and verbatim evaluation stream."""
import json
import os
import time
from collections import deque
from concurrent.futures import ThreadPoolExecutor
from contextlib import ExitStack
from dataclasses import asdict
from fractions import Fraction

from simple_rua.environment import Evaluation


def write_line(file, data):
    print(json.dumps(data, ensure_ascii=False, allow_nan=False, separators=(",", ":")), file=file, flush=True)


class Recorder(ExitStack):
    def __init__(self, root, spec):
        super().__init__()
        self.root, self.spec = root, spec
        self.current = {}
        self.evaluation = None
        self.count = 0
        self.origin = None
        self.source = -1

    def __enter__(self):
        import av
        dest = self.root / "video"
        # Publish short fragments for the live reader without adding keyframes or a second encode.
        options = {"video_track_timescale": "1000000", "movflags": "frag_keyframe+empty_moov+default_base_moof",
                   "frag_duration": "200000", "flush_packets": "1"}
        with ExitStack() as stack:
            self.index = stack.enter_context((dest / "frames.jsonl").open("x"))
            self.reports = stack.enter_context((self.root / "trace/metrics.jsonl").open("x"))
            self.movie = stack.enter_context(av.open(str(dest / "scene.mp4"), "w", options=options))
            h, w = self.spec.start.shape[:2]
            stream = self.movie.add_stream("libx264", rate=self.spec.fps)
            stream.width, stream.height, stream.pix_fmt = w, h, "yuv420p"
            stream.time_base = stream.codec_context.time_base = Fraction(1, 1_000_000)
            self.options = dict(preset="veryfast", crf="17", tune="zerolatency", bf="0",
                                g=str(self.spec.fps), threads="3")
            stream.options = self.options.copy()
            self.stream = stream
            self.converter = av.video.reformatter.VideoReformatter()
            self.movie.start_encoding()
            self.codec = stream.codec_context
            # Keep RGB references bounded even for high-resolution cameras.
            self.capacity = max(1, min(16, (64 << 20) // self.spec.start.nbytes))
            self.pending = deque()
            self.encoder = stack.enter_context(ThreadPoolExecutor(1, thread_name_prefix="video"))
            self.enter_context(stack.pop_all())
        return self

    def _room(self, meta=None):
        while self.pending and self.pending[0].done():
            self.pending.popleft().result()
        if len(self.pending) == self.capacity:
            start = time.monotonic_ns()
            self.pending.popleft().result()
            if meta is not None:
                meta["encoder_wait_ns"] = time.monotonic_ns() - start
                if "host" in meta:
                    meta["host"]["blocked_ns"] = start

    def stage(self, rgb, target_ns, timing):
        """Compress in stream order. Nothing touches the muxer or public index yet."""
        if rgb is None or rgb.shape != self.spec.start.shape or rgb.dtype.name != "uint8":
            raise ValueError("Invalid RGB exposure during lookahead")
        self._room()
        timing["stage_submit_ns"] = time.monotonic_ns()
        future = self.encoder.submit(self._compress, rgb, (target_ns + 500) // 1000, timing)
        self.pending.append(future)
        return future

    def restart_encoder(self):
        """A discarded P frame must never become a reference for the next image."""
        import av
        for future in self.pending:
            future.result()
        self.pending.clear()
        if self.codec.encode():
            raise ValueError("Lookahead requires zero-delay video")
        original = self.stream.codec_context
        codec = av.CodecContext.create("libx264", "w")
        codec.width, codec.height, codec.pix_fmt = original.width, original.height, original.pix_fmt
        codec.time_base, codec.framerate = original.time_base, original.framerate
        codec.flags = original.flags
        codec.options = self.options.copy()
        codec.open()
        if codec.extradata != original.extradata:
            raise ValueError("Incompatible H.264 headers after rollback")
        self.codec = codec

    def append(self, sample, publish, *, staged=None):
        if self.origin is None:
            self.origin = sample.mono_ns
        task_ns = sample.target_ns
        if task_ns is None:
            task_ns = sample.mono_ns - self.origin - sample.paused_ns
        pts = (task_ns + 500) // 1000
        if self.count == 0:
            if sample.rgb is None or pts != 0:
                raise ValueError("The first frame must contain RGB at task time zero")
        elif pts <= self.pts or sample.tick < self.current["tick"] or (
                sample.tick == self.current["tick"] and not sample.terminal):
            raise ValueError(f"Non-increasing video PTS or tick at frame {self.count}")
        self.pts = pts
        rendered = sample.rgb is not None or staged is not None
        if sample.rgb is not None and (sample.rgb.shape != self.spec.start.shape or sample.rgb.dtype.name != "uint8"):
            raise ValueError(f"Unexpected RGB format at tick {sample.tick}")
        if rendered:
            self.source = self.count

        # Only confirmed frames can update the camera or the public report.
        timing = sample.host
        if timing is not None:
            timing.update(frame=self.count, pid=os.getpid(), publish_start_ns=time.monotonic_ns())
        publish(sample)
        published_ns = time.monotonic_ns()
        self.current = dict(task=self.spec.task_id, tick=sample.tick, wall_ns=sample.wall_ns,
                            task_s=pts / 1e6, paused_s=sample.paused_ns / 1e9,
                            step=sample.step, moving=sample.moving)
        if sample.evaluation is not None:
            if not isinstance(sample.evaluation, Evaluation):
                raise TypeError("Expected an environment Evaluation or None")
            self.evaluation = asdict(sample.evaluation)
            write_line(self.reports, {**self.current, **self.evaluation})

        meta = dict(frame=self.count, pts_us=pts, published_ns=published_ns, source_frame=self.source,
                    rendered=rendered, tick=sample.tick, wall_ns=sample.wall_ns,
                    mono_ns=sample.mono_ns, paused_ns=sample.paused_ns)
        if sample.evaluation is None:
            meta["evaluated"] = False
        if sample.target_ns is not None:
            meta.update(target_ns=sample.target_ns, terminal=sample.terminal)
        if timing is not None:
            meta["host"] = timing
            timing["report_end_ns"] = time.monotonic_ns()
        if self.count == 0:
            meta.update(fps=self.spec.fps, metadata=self.spec.metadata)
        if sample.gripper_gap_m is not None:
            meta["gap_mm"] = round(sample.gripper_gap_m * 1000, 3)

        # Surface worker errors promptly. On sustained overload, wait instead of dropping frames.
        self._room(meta)
        if timing is not None:
            timing["submit_ns"] = time.monotonic_ns()
        self.pending.append(self.encoder.submit(self._encode, sample.rgb, meta, staged))
        self.count += 1

    def _compress(self, rgb, pts, staging=None):
        import av
        if staging is not None:
            staging["stage_start_ns"] = time.monotonic_ns()
        if rgb is not None:
            image = av.VideoFrame.from_ndarray(rgb, format="rgb24")
            self.frame = self.converter.reformat(image, format=self.stream.pix_fmt)
        self.frame.pts, self.frame.time_base = pts, Fraction(1, 1_000_000)
        packet, = self.codec.encode(self.frame)
        if packet.pts != pts or packet.dts != pts:
            raise ValueError("Expected one in-order H.264 packet per exposure")
        if staging is not None:
            staging["stage_end_ns"] = time.monotonic_ns()
        return packet

    def _encode(self, rgb, meta, staged):
        timing = meta.get("host")
        if timing is not None:
            timing["encode_start_ns"] = time.monotonic_ns()
        packet = staged.result() if staged is not None else self._compress(rgb, meta["pts_us"])
        if packet.pts != meta["pts_us"]:
            raise ValueError("Staged video timestamp disagrees with committed frame")
        packet.stream = self.stream
        self.movie.mux(packet)
        if timing is not None:
            timing["encode_end_ns"] = time.monotonic_ns()
        write_line(self.index, meta)

    def finish(self, status, code, *, signum=None):
        if not self.count:
            raise ValueError("No frames recorded")
        for future in self.pending:
            future.result()
        for packet in self.codec.encode():
            packet.stream = self.stream
            self.movie.mux(packet)
        self.movie.close()  # Publish the last fragment before result.json signals end of stream.
        # Agent exit and environment outcome are independent, even on failure.
        result = dict(self.current, **(self.evaluation or {}), status=status, exit_code=code)
        if signum is not None:
            result["signal"] = signum
        (self.root / "result.json").write_text(json.dumps(result, indent=2, allow_nan=False) + "\n")
        print(json.dumps(result), flush=True)
        return result
