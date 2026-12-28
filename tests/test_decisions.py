import json
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import Mock

from simple_rua.agents import ModelRequest
from simple_rua.recording.decisions import Decisions, MissingEvidence, program, schedule


class ClockTest(TestCase):
    def test_host_gaps_and_response_tail(self):
        for gap in (0, 1_000_000):
            requests = [ModelRequest("a", 100, 500), ModelRequest("b", 600+gap, 800+gap)]
            commands = [(1, "run", 110), (2, "observe", 600+gap), (3, "view_image", 1000+gap)]
            groups = program(requests, (), commands, 2000+gap)
            costs = {1: 0, 2: 14, 3: 0}
            self.assertEqual(schedule(groups, costs), (600, {1: 10, 2: 400, 3: 600}))
            self.assertEqual(schedule(groups, costs, {1: 200})[0], 600)
            self.assertEqual(schedule(groups, costs, {1: 600})[0], 810)

    def test_online_feedback_and_multiple_calls(self):
        evidence = Mock()
        evidence.requests.return_value = [ModelRequest("a", 500, 1000)]
        evidence.native_intervals.return_value = ()
        clock = Decisions(limit_ns=2000, evidence=evidence)
        self.assertEqual(clock.before(1, "run", 600, 0), 100)
        clock.after(1, 100)
        self.assertEqual(clock.before(2, "move_j", 9000, 100), 500)
        clock.after(2, 1500)
        self.assertEqual(clock.finish(1500), 1500)
        self.assertEqual(schedule(clock.groups, clock.costs, {1: 430})[0], 1530)

    def test_native_overlap_not_free(self):
        groups = program([ModelRequest("a", 10, 200)], [(180, 240)], [(1, "run", 266)], 300)
        self.assertEqual(schedule(groups, {1: 0}, {1: 52}), (282, {1: 230}))

    def test_missing_or_revised_evidence(self):
        with self.assertRaises(MissingEvidence):
            program([], (), [], 1)
        with self.assertRaises(MissingEvidence):
            program([ModelRequest("a", 10, 99), ModelRequest("b", 90, 140)], (), [], 200)
        evidence = Mock()
        evidence.requests.return_value = [ModelRequest("a", 500)]
        evidence.native_intervals.return_value = ()
        clock = Decisions(limit_ns=900, evidence=evidence)
        self.assertEqual(clock.before(1, "run", 700, 0), 200)
        clock.after(1, 200)
        evidence.requests.return_value = [ModelRequest("a", 500, 600)]
        with self.assertRaises(MissingEvidence):
            clock.finish(200)

    def test_clip_only_original_clock(self):
        groups = program([ModelRequest("a", 10, 20), ModelRequest("b", 100, 1200)],
                         (), [(1, "run", 30), (2, "move_j", 1100)], 1300)
        self.assertEqual(schedule(groups, {1: 0}, {1: 20}, limit=900), (920, {1: 10}))
        groups[1]["calls"][0]["at_ns"] = 876
        self.assertEqual(schedule(groups, {1: 0, 2: 14}, {1: 20}, limit=900), (920, {1: 10, 2: 886}))

    def test_poll_rejects_host_idle(self):
        evidence = Mock()
        evidence.native_intervals.return_value = ()
        evidence.requests.return_value = [ModelRequest("slow", 1)]
        clock = Decisions(limit_ns=900, evidence=evidence)
        self.assertIsNone(clock.poll(0))
        clock.last_poll = 0
        evidence.requests.return_value = [ModelRequest("slow", 1, 1900)]
        self.assertEqual(clock.poll(0), 900)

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
