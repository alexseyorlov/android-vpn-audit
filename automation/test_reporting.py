"""Reporting and publication tests with no network or model calls."""

import datetime as dt
import os
from pathlib import Path
import subprocess
import tempfile
import unittest
from unittest.mock import patch

import report
import run
import test_campaign


class ReportingTest(unittest.TestCase):
    def test_reports_are_deterministic_and_allowlisted(self):
        with tempfile.TemporaryDirectory() as root:
            state = Path(root)
            campaign = {
                "start": "2026-01-01", "end": "2026-01-31", "status": "active",
                "days": {
                    "2026-01-02": {"slots": [{
                        "task": "P0-01", "minute": 15, "status": "completed",
                        "started": "2026-01-02T09:15:01", "completed": "2026-01-02T09:24:10",
                        "files_changed": 2, "insertions": 14, "deletions": 1,
                        "build": "passed", "tests": "passed", "commit": "a" * 40,
                        "description": "private data 192.168.1.1",
                    }]},
                    "2026-01-08": {"slots": [{
                        "task": "P0-02", "minute": 2, "status": "blocked",
                        "blocker": "credential-example 10.0.0.2",
                    }]},
                },
            }
            today = dt.date(2026, 1, 8)
            report.render(state, campaign, today, True)
            reports = state / "reports"
            before = {p.name: p.read_bytes() for p in reports.glob("*.md")}
            report.render(state, campaign, today, True)
            self.assertEqual(before, {p.name: p.read_bytes() for p in reports.glob("*.md")})
            weekly = before["week-02.md"].decode()
            self.assertIn("8 / 30", weekly)
            self.assertIn("paused", weekly)
            self.assertIn("P0-01", weekly)
            self.assertIn("P0-02", weekly)
            self.assertIn("2026-01-02T09:15:01", weekly)
            self.assertIn("2 files / +14 / −1", weekly)
            self.assertIn("a" * 40, weekly)
            self.assertNotIn("P0-02", before["week-01.md"].decode())
            self.assertNotIn("credential-example", weekly)
            self.assertNotIn("192.168.1.1", weekly)
            self.assertNotIn("10.0.0.2", weekly)

    def test_notifications_are_optional(self):
        with patch.dict(os.environ, {}, clear=True), patch.object(report.shutil, "which",
                   return_value=None), patch.object(report, "urlopen") as request:
            report.notify("P0-01 completed")
            request.assert_not_called()


class PublicationTest(unittest.TestCase):
    def setUp(self):
        test_campaign.CampaignTest.setUp(self)

    def git(self, *args):
        return run.git(self.workspace, *args)

    def test_publish_opt_in_and_non_force(self):
        remote = self.root / "remote.git"
        self.git("init", "--bare", str(remote))
        self.git("remote", "add", "campaign-push", str(remote))
        baseline = self.git("rev-parse", "HEAD")
        slot = {"task": "P0-01", "description": "Build", "id": "test"}

        def mock(checkout, task, description, timeout):
            (checkout / "build.sh").write_text("#!/bin/sh\n")
            (checkout / "PROJECT_STATE.md").write_text("Verified\n")
            run.git(checkout, "add", ".")
            return {"status": "success", "build": "passed", "tests": "passed"}

        with patch.dict(os.environ, {"VPN_AUDIT_AUTO_PUSH": "0"}):
            result = run.execute(self.workspace, slot, run.time.monotonic() + 90,
                                 mock, lambda: True)
        self.assertEqual(result["files_changed"], 2)
        self.assertEqual(run.git(remote, "for-each-ref"), "")
        commit = result["commit"]
        run.publish(self.workspace, commit)
        self.assertEqual(run.git(remote, "for-each-ref", "--format=%(refname)"),
                         "refs/heads/automation/campaign")
        self.git("reset", "--hard", baseline)
        with self.assertRaises(subprocess.CalledProcessError):
            run.publish(self.workspace, baseline)
        self.assertEqual(run.git(remote, "rev-parse", "refs/heads/automation/campaign"), commit)
        self.git("switch", "-c", "main")
        with self.assertRaises(ValueError):
            run.publish(self.workspace, baseline)

    def test_controlled_run_does_not_activate_campaign(self):
        self.path.unlink()

        def mock(workspace, slot, cutoff):
            self.assertEqual(slot["task"], "P0-01")
            return {"status": "completed", "build": "passed", "tests": "passed"}

        self.assertEqual(run.controlled(self.state, self.workspace, mock), 0)
        self.assertFalse(self.path.exists())
        self.assertTrue((self.state / "controlled.json").exists())
