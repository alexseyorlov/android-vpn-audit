"""Campaign checks using temporary Git repositories and mocked Codex runs."""

import datetime as dt
import fcntl
import json
import os
from pathlib import Path
import random
import tempfile
import time
import unittest
from unittest.mock import patch

import run


class CampaignTest(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.workspace = self.root / "repo"
        self.workspace.mkdir()
        self.state = self.root / "state"
        self.state.mkdir()
        self.path = self.state / "campaign.json"
        self.git("init", "-b", run.BRANCH)
        self.git("config", "user.name", "Campaign Test")
        self.git("config", "user.email", "test@example.invalid")
        (self.workspace / "BACKLOG.md").write_text(
            "- P0-01 Build\n- P0-02 Verify\n- P1-01 Diagnose\n"
        )
        (self.workspace / "PROJECT_STATE.md").write_text("Baseline\n")
        self.git("add", ".")
        self.git("commit", "-m", "Baseline")
        run.save(self.path, {"start": "2026-01-01", "end": "2026-01-31",
                             "status": "active", "days": {}})

    def git(self, *args):
        return run.git(self.workspace, *args)

    def tick(self, when, executor):
        run.tick(self.state, self.workspace, dt.datetime.fromisoformat(when),
                 random.Random(1), executor)

    def read(self):
        return json.loads(self.path.read_text())

    def test_daily_count_and_spacing(self):
        rng = random.Random(123)
        counts = [0, 0, 0, 0]
        for _ in range(3000):
            slots = run.plan(rng)
            counts[len(slots)] += 1
            self.assertGreaterEqual(slots[0], 0)
            self.assertLessEqual(slots[-1] + 15, 60)
            self.assertTrue(all(b - a >= 15 for a, b in zip(slots, slots[1:])))
            self.assertLessEqual(15 * len(slots), 45)
        self.assertTrue(all(900 < count < 1100 for count in counts[1:]))

    def test_restart_missed_and_expired(self):
        calls = []

        def executor(workspace, slot, cutoff):
            calls.append(slot["id"])
            self.assertGreater(cutoff, time.monotonic())
            return {"status": "blocked"}

        with patch.object(run, "plan", return_value=[1, 16, 31]) as planner:
            self.tick("2026-01-01T08:59:00", executor)
            self.assertEqual(self.read()["days"], {})
            self.tick("2026-01-01T09:16:00", executor)
            self.tick("2026-01-01T09:16:10", executor)
            self.tick("2026-01-01T10:00:00", executor)
            self.assertEqual(len(calls), 1)
            self.assertEqual(planner.call_count, 1)
        self.tick("2026-01-30T09:59:00", executor)
        self.tick("2026-01-31T09:00:00", executor)
        self.assertEqual(len(calls), 1)
        campaign = self.read()
        self.assertEqual(campaign["status"], "expired")
        self.assertEqual(campaign["days"]["2026-01-30"]["remaining_days"], 1)
        self.assertEqual([slot["status"] for slot in campaign["days"]["2026-01-01"]["slots"]],
                         ["missed", "blocked", "missed"])

    def test_success_failure_selection_and_branch_guard(self):
        slot = {"task": "P0-01", "description": "Build",
                "id": "2026-01-01/09:00"}
        baseline = self.git("rev-parse", "HEAD")

        def outcome(checkout, task, description, timeout):
            (checkout / "build.sh").write_text("#!/bin/sh\n")
            (checkout / "PROJECT_STATE.md").write_text("Verified\n")
            run.git(checkout, "add", ".")
            return {"status": "success", "build": "passed", "tests": "passed"}

        def failed(*args):
            outcome(*args)
            return {"status": "blocked", "build": "failed", "tests": "unavailable"}

        cutoff = time.monotonic() + 90
        self.assertEqual(run.select_task(self.workspace, random.Random(1))[0], "P0-01")
        self.assertEqual(run.execute(self.workspace, slot, cutoff, failed, lambda: True)
                         ["status"], "blocked")
        self.assertEqual(self.git("rev-parse", "HEAD"), baseline)
        result = run.execute(self.workspace, slot, cutoff, outcome, lambda: True)
        self.assertEqual(result["commit"], self.git("rev-parse", "HEAD"))
        self.assertEqual(self.git("rev-list", "--count", f"{baseline}..HEAD"), "1")
        self.assertIn("Assisted-by: Codex", self.git("log", "-1", "--format=%B"))
        self.assertEqual(run.select_task(self.workspace, random.Random(1))[0], "P0-02")
        self.git("switch", "-c", "main")
        with self.assertRaises(ValueError):
            run.execute(self.workspace, slot, cutoff, outcome, lambda: True)

    def test_quota_event_pauses_without_commit(self):
        mock = self.root / "codex"
        mock.write_text(
            "#!/bin/sh\n"
            "if [ \"$1\" = login ]; then echo 'Logged in using ChatGPT'; exit; fi\n"
            "echo '{\"type\":\"error\",\"message\":\"Quota exceeded\"}'\n"
        )
        mock.chmod(0o700)
        before = self.git("rev-parse", "HEAD")
        with patch.object(run, "CODEX", str(mock)), \
                patch.object(run, "plan", return_value=[0]):
            self.tick("2026-01-01T09:00:00", run.execute)
        self.assertTrue((self.state / "paused").exists())
        self.assertEqual(self.git("rev-parse", "HEAD"), before)
        slot = self.read()["days"]["2026-01-01"]["slots"][0]
        self.assertEqual(slot["status"], "blocked")
        self.assertNotIn("commit", slot)

    def test_pause_and_lock(self):
        with patch.object(run, "plan", return_value=[0, 15]):
            def auth_failure(workspace, slot, cutoff):
                return run.execute(workspace, slot, cutoff, login=lambda: False)

            self.tick("2026-01-01T09:00:00", auth_failure)
            self.assertTrue((self.state / "paused").exists())
            self.tick("2026-01-01T09:15:00",
                      lambda *_: self.fail("Paused campaign ran a task"))
        with (self.state / "lock").open("a") as lock:
            fcntl.flock(lock, fcntl.LOCK_EX)
            with patch.dict(os.environ, STATE_DIRECTORY=str(self.state)), \
                    patch.object(run.sys, "argv", ["run.py", "tick"]), \
                    patch.object(run, "tick") as tick:
                self.assertEqual(run.main(), 0)
                tick.assert_not_called()


if __name__ == "__main__":
    unittest.main()
