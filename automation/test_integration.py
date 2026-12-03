"""Mock GitHub operations while exercising branch history in temporary repos."""

from datetime import date
import os
from pathlib import Path
import subprocess
import time
import unittest
from unittest.mock import patch

import integration
import run
import test_campaign


class IntegrationTest(unittest.TestCase):
    def setUp(self):
        test_campaign.CampaignTest.setUp(self)
        self.remote = self.root / "remote.git"
        self.git("init", "--bare", str(self.remote))
        self.git("remote", "add", integration.REMOTE, str(self.remote))
        self.git("push", integration.REMOTE, "HEAD:refs/heads/main")
        self.base = self.git("rev-parse", "HEAD")
        self.pulls = []
        self.requests = []
        self.record = {"start": "2026-01-01", "end": "2026-01-31",
                       "status": "active", "days": {}}

    def git(self, *args):
        return run.git(self.workspace, *args)

    def git_remote(self, workspace, *args, **kwargs):
        if args[:2] == ("remote", "get-url"):
            return f"https://github.com/{integration.REPO}.git"
        return run.git(workspace, *args, **kwargs)

    def api(self, endpoint, *args, **kwargs):
        self.requests.append((endpoint, args))
        if args:
            pr = {"number": 1, "head": {"sha": self.git("rev-parse", "HEAD")},
                  "state": "open", "body": next(arg[5:] for arg in args if arg.startswith("body="))}
            self.pulls[:] = [pr]
            return pr
        return self.pulls

    def integrate(self, day, publishing=True, api=None):
        integration.integrate(
            self.state, self.workspace, self.record, date.fromisoformat(day),
            git=self.git_remote, clean=run.clean_head, publish=run.publish,
            environment=run.ENV, api=api or self.api, publishing=publishing,
        )

    def verified_commit(self):
        def mock(checkout, task, description, timeout):
            (checkout / "build.sh").write_text("#!/bin/sh\n")
            (checkout / "PROJECT_STATE.md").write_text("Verified\n")
            run.git(checkout, "add", ".")
            return {"status": "success", "build": "passed", "tests": "passed"}

        slot = {"task": "P0-01", "description": "Build", "id": "2026-01-02/09:00"}
        result = run.execute(self.workspace, slot, time.monotonic() + 90, mock, lambda: True)
        self.record["days"]["2026-01-02"] = {"slots": [{**result, "task": "P0-01"}]}
        return result["commit"]

    def test_weekly_pr_and_final_report(self):
        commit = self.verified_commit()
        self.integrate("2026-01-07", publishing=False)
        self.assertEqual(self.requests, [])
        self.integrate("2026-01-07")
        self.integrate("2026-01-07")
        creates = [args for _, args in self.requests if "POST" in args]
        self.assertEqual(len(creates), 1)
        self.assertIn("base=main", creates[0])
        self.assertIn("draft=true", creates[0])
        self.assertIn("head=automation/campaign", creates[0])
        self.assertIn("P0-01", self.pulls[0]["body"])
        self.assertEqual(run.git(self.remote, "rev-parse", "refs/heads/main"), self.base)
        self.assertEqual(run.git(self.remote, "rev-parse", "refs/heads/automation/campaign"), commit)
        self.integrate("2026-01-14")
        self.assertTrue(any("PATCH" in args for _, args in self.requests))
        self.integrate("2026-01-30", publishing=False)
        final = (self.state / "reports/integration-final.md").read_text()
        self.assertIn("P0-01", final)
        self.assertIn("manual device validation", final)

    def test_human_merge_fast_forward_and_preserve_divergence(self):
        original = self.verified_commit()
        self.integrate("2026-01-07")
        self.git("switch", "-c", "maintainer-main", self.base)
        self.git("merge", "--no-ff", "-m", "Human-approved merge", original)
        main = self.git("rev-parse", "HEAD")
        self.git("push", integration.REMOTE, "HEAD:refs/heads/main")
        self.git("switch", run.BRANCH)
        self.pulls[0].update(state="closed", merged_at="2026-01-08T10:00:00Z")

        self.git("commit", "--allow-empty", "-m", "Preserve unmerged work")
        local = self.git("rev-parse", "HEAD")
        self.integrate("2026-01-08")
        self.assertEqual(self.git("rev-parse", "HEAD"), local)
        self.assertTrue((self.state / "paused").exists())

        (self.state / "paused").unlink()
        self.git("reset", "--hard", original)  # disposable test checkout
        self.integrate("2026-01-08")
        self.assertEqual(self.git("rev-parse", "HEAD"), main)
        self.assertEqual(self.git("symbolic-ref", "--short", "HEAD"), run.BRANCH)

    def test_auth_error_pauses_and_preserves_verified_commit(self):
        commit = self.verified_commit()

        def auth_failure(*args, **kwargs):
            raise subprocess.CalledProcessError(1, "gh")

        self.integrate("2026-01-07", api=auth_failure)
        self.assertTrue((self.state / "paused").exists())
        self.assertEqual(self.git("rev-parse", "HEAD"), commit)
        self.assertIn("authentication", (self.state / "reports/integration-blocker.md").read_text())

    def test_secret_gate_blocks_staged_and_historical_matches(self):
        (self.workspace / "fixture.txt").write_text("ghp_" + "x" * 36)
        self.git("add", "fixture.txt")
        with self.assertRaises(subprocess.CalledProcessError):
            run.scan(self.workspace, "--tree", self.git("write-tree"), timeout=5)
        self.git("commit", "-m", "Synthetic fixture")
        self.git("rm", "fixture.txt")
        self.git("commit", "-m", "Remove synthetic fixture")
        with self.assertRaises(subprocess.CalledProcessError):
            run.scan(self.workspace, "HEAD", timeout=5)

    def test_publish_rejects_unverified_history(self):
        self.git("commit", "--allow-empty", "-m", "Unverified work")
        with patch.dict(os.environ, {"VPN_AUDIT_APPROVED_BOOTSTRAP": ""}):
            self.integrate("2026-01-07")
        self.assertTrue((self.state / "paused").exists())
        self.assertEqual(run.git(self.remote, "for-each-ref", "--format=%(refname)"),
                         "refs/heads/main")
