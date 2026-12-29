import json
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase

from simple_rua.recording.decisions import Decisions, MissingEvidence, schedule


class ClockTest(TestCase):
    def test_serial_response_tail(self):
        groups = [
            dict(duration_ns=400, calls=[dict(id=1, tool="run", at_ns=10)]),
            dict(duration_ns=200, calls=[dict(id=2, tool="observe", at_ns=0),
                                         dict(id=3, tool="view_image", at_ns=200)]),
        ]
        costs = {1: 0, 2: 14, 3: 0}
        self.assertEqual(schedule(groups, costs), (600, {1: 10, 2: 400, 3: 600}))
        self.assertEqual(schedule(groups, costs, {1: 200})[0], 600)
        self.assertEqual(schedule(groups, costs, {1: 600})[0], 810)

    def test_reference_feedback_and_multiple_calls(self):
        groups = [dict(duration_ns=500, calls=[dict(id=1, tool="run", at_ns=100),
                                               dict(id=2, tool="move_j", at_ns=500)])]
        clock = Decisions(limit_ns=2000, frozen=groups)
        self.assertEqual(clock.before(1, "run", 600, 0), 100)
        clock.after(1, 100)
        self.assertEqual(clock.before(2, "move_j", 9000, 100), 500)
        clock.after(2, 1500)
        self.assertEqual(clock.finish(1500), 1500)
        self.assertEqual(schedule(clock.groups, clock.costs, {1: 430})[0], 1530)

    def test_native_overlap_not_free(self):
        groups = [dict(duration_ns=190, calls=[dict(at_ns=170, native_ns=60), dict(id=1, tool="run", at_ns=190)])]
        self.assertEqual(schedule(groups, {1: 0}, {1: 52}), (282, {1: 230}))

    def test_missing_or_revised_program(self):
        with self.assertRaises(ValueError):
            Decisions(limit_ns=900, frozen=[])
        groups = [dict(duration_ns=200, calls=[dict(id=1, tool="run", at_ns=200)])]
        clock = Decisions(limit_ns=900, frozen=groups)
        self.assertEqual(clock.before(1, "run", 700, 0), 200)
        clock.after(1, 200)
        groups[0]["calls"][0]["at_ns"] = 100
        with self.assertRaises(MissingEvidence):
            clock.finish(200)

    def test_clip_only_original_clock(self):
        groups = [
            dict(duration_ns=10, calls=[dict(id=1, tool="run", at_ns=10)]),
            dict(duration_ns=1100, calls=[dict(id=2, tool="move_j", at_ns=1000)]),
        ]
        self.assertEqual(schedule(groups, {1: 0}, {1: 20}, limit=900), (920, {1: 10}))
        groups[1]["calls"][0]["at_ns"] = 876
        self.assertEqual(schedule(groups, {1: 0, 2: 14}, {1: 20}, limit=900), (920, {1: 10, 2: 886}))

    def test_host_sends_cannot_advance_replay(self):
        for send in (1, 10**15):
            group = dict(duration_ns=1900, calls=[dict(id=1, tool="run", at_ns=22)])
            clock = Decisions(limit_ns=900, frozen=[group])
            self.assertEqual(clock.before(1, "run", send, 0), 22)
            clock.after(1, 22)
            self.assertEqual(clock.finish(22), 900)

    def test_cutoff_excludes_unexecuted_calls_and_preserves_reference_tail(self):
        groups = [dict(duration_ns=990, calls=[
            dict(at_ns=870, id=1, tool="run", arguments={"cmd": "true"}),
            dict(at_ns=880, id=2, tool="move_j", arguments={}),
            dict(at_ns=950, id=3, tool="observe", arguments={})])]
        clock = Decisions(limit_ns=900, frozen=groups)
        self.assertEqual(clock.before(1, "run", 1, 0), 870)
        clock.after(1, 870)
        self.assertEqual(clock.before(2, "move_j", 2, 870), 880)
        clock.after(2, 900)
        self.assertEqual(schedule(groups, clock.costs, {1: 50}, limit=900), (940, {1: 870, 2: 880}))
        with TemporaryDirectory() as folder:
            root = Path(folder)
            (root/"session.jsonl").write_text("".join(json.dumps(dict(event="tool.begin", **e))+"\n"
                                                    for e in groups[0]["calls"][:2]))
            clock.save(root, 900)
            costs = json.loads((root/"target_costs.json").read_text())
            self.assertEqual([e["call"] for e in costs["tools"]], [1, 2])
