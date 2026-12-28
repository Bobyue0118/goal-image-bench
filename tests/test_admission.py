"""Synthetic records exercise the eligibility boundary without using any online model."""

import tempfile
import unittest
from pathlib import Path

from PIL import Image
from simple_rua.recording.decisions import FORMAT

from gib.protocol import POLICY
from gib.registry import create, load, write_json
from gib.registry.branch import digest
from gib.registry.evidence import ASTRA, PROTOCOL, RENDERER, read, submission, validate_live
from gib.registry.release import check_packet, freeze


class Admission(unittest.TestCase):
    def setUp(self):
        root = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.root = root / "tasks"
        path = create(self.root / "unit_case", "franka")
        cfg = path / "task.toml"
        cfg.write_text(
            cfg.read_text()
            .replace("# Set time_limit_s before verification.", "time_limit_s = 100")
            .replace("goals = []", 'goals = ["final"]')
        )
        for name in ["reference.py", "score.py"]:
            (path / name).write_text('raise RuntimeError("Static test must never execute task Python")')
        self.task = task = load(path)
        for name in task.labels:
            Image.new("RGB", (960, 720)).save(task.picture(name))
        self.entry = entry = dict(
            task=task.id,
            version=task.version,
            station=task.station,
            goals=list(task.goals),
            wrist_protection=POLICY,
            task_sha256=task.check(),
            protocol=PROTOCOL,
            simulator="newton",
            renderer=RENDERER,
            time_limit_s=100,
            simulator_sha256=digest(),
            platform_sha256="a" * 64,
        )
        self.verification = dict(
            entry, scores=[dict(progress=1)] * 2, partial=dict(initial=0, progress=0.2, tick=8)
        )
        self.run = run = root / "unit_evidence"
        (run / "trace").mkdir(parents=True)
        (run / "video").mkdir()
        for name in (
            "video/scene.mp4",
            "video/timeline.jsonl",
            "frames.jsonl",
            "events.jsonl",
            "trace/interface.json",
            "trace/robot_tools.json",
            "goals.json",
        ):
            (run / name).write_bytes(b"synthetic")
        launch = dict(agent="codex", model=ASTRA, effort="high")
        write_json(run / "entry.json", dict(entry, **launch, role="live", fast=False))
        write_json(run / "trace/invocation.json", dict(launch, argv=["codex", "exec"]))
        write_json(
            run / "trace/permissions.json",
            dict(
                receipts=[dict(model=ASTRA, effort="high", tier=None)],
                violations=[],
                failures=[],
                service_tier=None,
            ),
        )
        write_json(
            run / "trace/decisions.json",
            dict(
                schema=FORMAT,
                requests=[
                    dict(
                        request="one",
                        duration_ns=100 * 10**9,
                        calls=[dict(id=1, tool="run", at_ns=100 * 10**9 - 1)],
                    )
                ],
            ),
        )
        write_json(
            run / "trace/target_costs.json",
            dict(online_ns=100 * 10**9, tools=[dict(call=1, start_ns=100 * 10**9 - 1, duration_ns=0)]),
        )
        write_json(run / "score.json", dict(progress=0.4))
        self.budget(2 * 10**9)

    def budget(self, ns):
        write_json(
            self.run / "script_audit.json",
            dict(
                budget_ns=2 * 10**9,
                totals_ns=[ns - 1, ns + 1, ns],
                total_ns=ns,
                calls=[dict(call=1, duration_ns=ns)],
            ),
        )
        write_json(
            self.run / "timing.json",
            dict(
                online_ns=100 * 10**9,
                reference_ns=100 * 10**9 + ns - 1,
                extra_ns=ns - 1,
                script_ns=ns,
                script_count=1,
            ),
        )

    def test_exact_limits_and_release(self):
        result = submission(self.run, self.verification, self.entry)
        self.assertGreater(result["evaluation"]["timing"]["reference_ns"], 100 * 10**9)
        write_json(self.task.path / "submission.json", result)
        self.assertEqual(freeze(self.root)["tasks"], [check_packet(self.task)])
        (self.task.path / "score.py").write_text("changed")
        with self.assertRaises(ValueError):
            check_packet(self.task)

    def test_pack_freeze_and_dispatch_without_live_model(self):
        import subprocess
        import sys
        from types import SimpleNamespace
        from unittest.mock import patch

        from gib.registry.evidence import identity
        from gib.registry.release import run_suite

        task = self.task.path
        (task / "score.py").write_text(
            "def score(record,goals): return dict(progress=record.last['progress'])"
        )
        entry = identity(self.task, digest())
        write_json(self.run / "verification.json", dict(self.verification, **entry))
        launch = self.run / "entry.json"
        write_json(launch, dict(read(launch), **entry))
        write_json(self.run / "goals.json", {"final": {}})
        (self.run / "frames.jsonl").write_text('{"tick":0,"progress":0.4}\n')

        def cli(*args):
            return subprocess.check_output(
                [sys.executable, "-IB", "-m", "gib.cli", *args], cwd=self.run.parent, text=True
            )

        cli("pack", task, "--run", self.run)
        cli("check", task, "--submission")
        release = Path(cli("freeze", "--root", self.root).strip().splitlines()[-1])
        args = SimpleNamespace(release=release, root=self.root, fast=True, model=ASTRA)
        output = self.run / "suite"
        output.mkdir()

        def evaluate(argv, *, stdout, check):
            self.assertTrue(check)
            self.assertEqual(argv[4:], ["eval", str(task), "--model", ASTRA, "--fast"])
            print(self.run, file=stdout)
            write_json(self.run / "report.json", dict(valid=True))

        with patch("subprocess.run", side_effect=evaluate) as process:
            run_suite(args, output)
            self.assertEqual(read(output / "results.json")[0]["task"], self.task.id)
            write_json(release, dict(read(release), platform_sha256="0" * 64))
            with self.assertRaisesRegex(ValueError, "platform_sha256"):
                run_suite(args, output)
            process.assert_called_once()

    def test_renderer_is_mandatory(self):
        packet = submission(self.run, self.verification, self.entry)
        self.assertEqual(packet["renderer"], "IsaacSimRTX")
        for change in (
            {"renderer": "SensorCamera"},
            {"simulator": "other"},
            {"protocol": "gib.deployment.v1"},
            {"goals": ["other"]},
            {"wrist_protection": {}},
        ):
            write_json(self.task.path / "submission.json", dict(packet, **change))
            with self.assertRaisesRegex(ValueError, "Incompatible evidence"):
                check_packet(self.task)

    def test_ineligible(self):
        for progress in [0.4000001, 0.999]:
            write_json(self.run / "score.json", dict(progress=progress))
            with self.assertRaises(ValueError):
                submission(self.run, self.verification, self.entry)
        write_json(self.run / "score.json", dict(progress=0))
        self.budget(2 * 10**9 + 1)
        self.assertFalse(validate_live(self.run, self.entry)["valid"])

    def test_custom_provider(self):
        p = self.run / "trace/invocation.json"
        write_json(p, dict(read(p), argv=["codex", "exec", "-c", 'model_provider="fixture"']))
        self.assertFalse(validate_live(self.run, self.entry)["eligible"])

    def test_fast_requires_receipt(self):
        entry = self.run / "entry.json"
        write_json(entry, dict(read(entry), fast=True))
        with self.assertRaises(ValueError):
            validate_live(self.run, self.entry)
        p = self.run / "trace/permissions.json"
        row = read(p)
        row["receipts"][0]["tier"] = "priority"
        row["service_tier"] = "priority"
        write_json(p, row)
        self.assertTrue(validate_live(self.run, self.entry)["eligible"])
