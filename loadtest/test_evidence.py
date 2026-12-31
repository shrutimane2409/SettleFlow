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
                output = Path(next(arg.rsplit(":/evidence", 1)[0] for arg in args if arg.endswith(":/evidence")))
                self.assertNotEqual(output.parent, path)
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
                raw = Path(next(arg.rsplit(":/evidence", 1)[0] for arg in args if arg.endswith(":/evidence")))
                (raw / "k6-summary.json").write_text('{"metrics":{"checks":{}}}')
                return subprocess.CompletedProcess(args, 99)

            with patch.object(evidence, "collect_metadata", return_value={}), patch.object(evidence.subprocess, "run", side_effect=fake_run):
                self.assertEqual(evidence.run(50, "60s", path), 1)

    def test_setup_credentials_are_never_published(self):
        with tempfile.TemporaryDirectory() as temp:
            path = Path(temp)
            raw_paths = []

            def fake_run(args, **kwargs):
                raw = Path(next(arg.rsplit(":/evidence", 1)[0] for arg in args if arg.endswith(":/evidence")))
                raw_paths.append(raw)
                (raw / "k6-summary.json").write_text(json.dumps({
                    "metrics": {"checks": {"value": 1}},
                    "root_group": {"name": ""},
                    "setup_data": {"keys": ["temporary-test-key"]},
                    "unexpected": "not published",
                }))
                return subprocess.CompletedProcess(args, 0)

            with patch.object(evidence, "collect_metadata", return_value={}), patch.object(evidence.subprocess, "run", side_effect=fake_run):
                self.assertEqual(evidence.run(50, "60s", path), 0)
            published = next(path.glob("*/k6-summary.json")).read_text()
            self.assertNotIn("temporary-test-key", published)
            self.assertNotIn("setup_data", published)
            self.assertEqual(set(json.loads(published)), {"metrics", "root_group"})
            self.assertFalse(raw_paths[0].exists())

    def test_malformed_summary_is_not_published(self):
        with tempfile.TemporaryDirectory() as temp:
            path = Path(temp)

            def fake_run(args, **kwargs):
                raw = Path(next(arg.rsplit(":/evidence", 1)[0] for arg in args if arg.endswith(":/evidence")))
                (raw / "k6-summary.json").write_text('{"setup_data": "temporary-test-key"')
                return subprocess.CompletedProcess(args, 0)

            with patch.object(evidence, "collect_metadata", return_value={}), patch.object(evidence.subprocess, "run", side_effect=fake_run):
                self.assertEqual(evidence.run(50, "60s", path), 1)
            self.assertFalse(list(path.glob("*/k6-summary.json")))

    def test_invalid_workload_is_rejected(self):
        with tempfile.TemporaryDirectory() as temp:
            with self.assertRaises(ValueError):
                evidence.run(0, "60s", Path(temp))
            with self.assertRaises(ValueError):
                evidence.run(50, "bad", Path(temp))


if __name__ == "__main__":
    unittest.main()

