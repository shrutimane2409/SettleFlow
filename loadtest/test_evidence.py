import json
import subprocess
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import evidence


class EvidenceTests(unittest.TestCase):
    def test_command_does_not_embed_credentials(self):
        with patch.dict(evidence.os.environ, {"ADMIN_PASSWORD": "do-not-export"}, clear=False):
            args = evidence.k6_command(Path("/tmp/evidence"), 50, "60s")
        self.assertIn("ADMIN_PASSWORD", args)
        self.assertNotIn("do-not-export", args)
        self.assertIn("--summary-export", args)
        self.assertIn("RATE=50", args)

    def test_success_without_summary_is_not_a_pass(self):
        with tempfile.TemporaryDirectory() as temp:
            path = Path(temp)
            with patch.object(evidence, "collect_metadata", return_value={"git_revision": "fixture"}), patch.object(evidence.subprocess, "run", return_value=subprocess.CompletedProcess([], 0)):
                self.assertEqual(evidence.run(50, "60s", path), 1)
            report = json.loads(next(path.glob("*/run.json")).read_text())
            self.assertEqual(report["status"], "failed_or_incomplete")
            self.assertFalse(report["summary_available"])

    def test_valid_summary_and_zero_exit_code_are_required(self):
        with tempfile.TemporaryDirectory() as temp:
            path = Path(temp)

            def fake_run(args, **kwargs):
                output = next(path.glob("run-*"))
                (output / "k6-summary.json").write_text('{"metrics":{"checks":{}}}')
                return subprocess.CompletedProcess(args, 0)

            with patch.object(evidence, "collect_metadata", return_value={}), patch.object(evidence.subprocess, "run", side_effect=fake_run):
                self.assertEqual(evidence.run(50, "60s", path), 0)
            report = json.loads(next(path.glob("*/run.json")).read_text())
            self.assertEqual(report["status"], "passed")
            self.assertTrue(report["summary_available"])

    def test_nonzero_exit_code_fails_even_with_summary(self):
        with tempfile.TemporaryDirectory() as temp:
            path = Path(temp)

            def fake_run(args, **kwargs):
                (next(path.glob("run-*")) / "k6-summary.json").write_text('{"metrics":{"checks":{}}}')
                return subprocess.CompletedProcess(args, 99)

            with patch.object(evidence, "collect_metadata", return_value={}), patch.object(evidence.subprocess, "run", side_effect=fake_run):
                self.assertEqual(evidence.run(50, "60s", path), 1)

    def test_invalid_workload_is_rejected(self):
        with tempfile.TemporaryDirectory() as temp:
            with self.assertRaises(ValueError):
                evidence.run(0, "60s", Path(temp))
            with self.assertRaises(ValueError):
                evidence.run(50, "bad", Path(temp))


if __name__ == "__main__":
    unittest.main()
