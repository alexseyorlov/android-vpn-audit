"""Persistent local campaign scheduler and restricted Codex task runner."""

import datetime as dt
import fcntl
import json
import os
from pathlib import Path
import random
import re
import signal
import subprocess
import sys
import tempfile
import time

import integration
import report

CODEX = "/usr/bin/codex"
BRANCH = "automation/run"
DAYS = 30
ENV = {
    "HOME": os.environ["HOME"],
    "PATH": "/usr/local/bin:/usr/bin:/bin",
    "LANG": os.environ.get("LANG", "C.UTF-8"),
    "GIT_TERMINAL_PROMPT": "0",
    "GIT_CONFIG_COUNT": "1",
    "GIT_CONFIG_KEY_0": "core.hooksPath",
    "GIT_CONFIG_VALUE_0": "/dev/null",
}
for sdk_variable in ("ANDROID_HOME", "ANDROID_SDK_ROOT", "HTTP_PROXY", "HTTPS_PROXY", "ALL_PROXY", "NO_PROXY"):
    if sdk_variable in os.environ:
        ENV[sdk_variable] = os.environ[sdk_variable]
DEPENDENCIES = {
    "P0-02": {"P0-01"}, "P0-03": {"P0-01"}, "P0-04": {"P0-02"},
    "P0-05": {"P0-01"}, "P0-06": {"P0-02", "P0-04"}, "P0-07": {"P0-02", "P0-03"},
    "P2-04": {"P2-03"}, "P2-06": {"P2-02"}, "P3-05": {"P3-04"},
    "P4-03": {"P4-02"},
}
MANUAL = {"P0-08", "P4-01"}


def save(path, value):
    with tempfile.NamedTemporaryFile(mode="w", dir=path.parent, delete=False) as stream:
        json.dump(value, stream, indent=2)
        stream.write("\n")
        stream.flush()
        os.fsync(stream.fileno())
    os.replace(stream.name, path)
    directory = os.open(path.parent, os.O_RDONLY)
    try:
        os.fsync(directory)
    finally:
        os.close(directory)


def plan(rng):
    count = rng.randint(1, 3)
    # Sample starts with room for a full task between consecutive slots.
    offsets = sorted(rng.sample(range(46 - 15 * (count - 1)), count))
    return [offset + 15 * index for index, offset in enumerate(offsets)]


def git(workspace, *args, timeout=5, environment=ENV):
    return subprocess.check_output(
        ["git", *args], cwd=workspace, env=environment, text=True, timeout=timeout,
        stderr=subprocess.DEVNULL,
    ).strip()


def clean_head(workspace):
    if (not (workspace / ".git").is_dir()
            or git(workspace, "symbolic-ref", "--short", "HEAD") != BRANCH
            or git(workspace, "status", "--porcelain")):
        raise ValueError("Expected a clean independent clone on automation/run.")
    return git(workspace, "rev-parse", "HEAD")


def select_task(workspace, rng):
    history = git(workspace, "log", "--format=%B")
    completed = set(re.findall(r"^Automation-Task: (P\d-\d+)$", history, re.M))
    backlog = (workspace / "BACKLOG.md").read_text()
    eligible = []
    for task, description in re.findall(r"^- (P\d-\d+) (.+)$", backlog, re.M):
        if (task not in completed and task not in MANUAL
                and DEPENDENCIES.get(task, set()) <= completed):
            eligible.append((task, description))
    if not eligible:
        return None
    priority = min(task.split("-")[0] for task, _ in eligible)
    return rng.choice([entry for entry in eligible if entry[0].startswith(priority + "-")])


def chatgpt_login():
    auth = subprocess.run(
        [CODEX, "login", "status"], env=ENV, capture_output=True, text=True,
        timeout=10,
    )
    return auth.returncode == 0 and "Logged in using ChatGPT" in (
        auth.stdout + "\n" + auth.stderr
    ).splitlines()


def codex(workspace, task, description, timeout):
    prompt = f"""Read AGENTS.md and PROJECT_STATE.md. Work only on {task} {description}
in this disposable checkout. Finish implementation and run the APK build and
applicable tests. Update PROJECT_STATE.md. Stage only task files. Do not commit,
push, change branches, or read secrets. The controller creates the commit.
Reply with a JSON object only. Include status (success or blocked), build
(passed or failed or unavailable), tests (passed or failed or not-applicable
or unavailable), and a short sanitized blocker if blocked. Use success only
for a meaningful completed change with a verified build and applicable tests.
Wrap up at least 15 seconds before your time limit."""
    command = [
        CODEX, "exec", "--ignore-user-config", "--ephemeral", "--json",
        "--sandbox", "workspace-write", "-c", 'approval_policy="never"',
        "--cd", str(workspace), prompt,
    ]
    with tempfile.TemporaryFile() as output:
        session = subprocess.Popen(
            command, env=ENV, stdin=subprocess.DEVNULL, stdout=output,
            stderr=subprocess.DEVNULL, start_new_session=True,
        )
        try:
            session.wait(timeout=timeout)
        except subprocess.TimeoutExpired:
            os.killpg(session.pid, signal.SIGKILL)
            session.wait()
            return {"status": "blocked", "timed_out": True}
        finally:
            # Clean up background processes left in the Codex process group.
            try:
                os.killpg(session.pid, signal.SIGKILL)
            except ProcessLookupError:
                pass
        output.seek(0)
        final = None
        finished = False
        for line in output:
            event = json.loads(line)
            message = str(event.get("message", event.get("error", ""))).lower()
            if event.get("type") in {"error", "turn.failed"}:
                return {"status": "blocked", "pause": True,
                        "blocker": "Codex reported an error. Check login and quota."}
            if any(word in message for word in ("quota", "unauthorized", "rate limit")):
                return {"status": "blocked", "pause": True,
                        "blocker": "Codex reported an authentication or usage limit."}
            item = event.get("item", {})
            if event.get("type") == "item.completed" and item.get("type") == "agent_message":
                final = item.get("text")
            finished |= event.get("type") == "turn.completed"
        if session.returncode or not finished or not final:
            return {"status": "blocked", "pause": True,
                    "blocker": "Codex did not return a successful turn."}
        result = json.loads(final)
        if not isinstance(result, dict):
            raise ValueError("Invalid Codex result.")
        state_root = Path(os.environ.get("XDG_STATE_HOME", Path.home() / ".local/state"))
        directory = Path(os.environ.get("STATE_DIRECTORY", state_root / "android-vpn-audit"))
        diagnostics = directory / "diagnostics"
        diagnostics.mkdir(mode=0o700, parents=True, exist_ok=True)
        diagnostic_file = diagnostics / "last-result.json"
        fd = os.open(diagnostic_file, os.O_WRONLY | os.O_CREAT | os.O_TRUNC | os.O_NOFOLLOW, 0o600)
        with os.fdopen(fd, "w") as diagnostic:
            os.fchmod(diagnostic.fileno(), 0o600)
            json.dump(result, diagnostic, ensure_ascii=False, indent=2)
        return result


def execute(workspace, slot, cutoff, runner=codex, login=chatgpt_login):
    original = clean_head(workspace)
    if not login():
        return {"status": "blocked", "pause": True,
                "blocker": "ChatGPT CLI login could not be confirmed."}
    task, description = slot["task"], slot["description"]
    with tempfile.TemporaryDirectory(prefix="android-vpn-audit-task-") as temp:
        checkout = Path(temp)
        git(workspace, "clone", "--quiet", "--no-local", "--single-branch",
            "--branch", BRANCH, str(workspace), temp)
        git(checkout, "remote", "remove", "origin")
        available = cutoff - time.monotonic() - 35
        if available <= 0:
            return {"status": "blocked", "blocker": "Insufficient time for verification."}
        result = runner(checkout, task, description, available)
        build = result.get("build", "unavailable")
        tests = result.get("tests", "unavailable")
        status = {
            "status": "blocked",
            "build": build if build in ("passed", "failed", "unavailable") else "unavailable",
            "tests": tests if tests in ("passed", "failed", "not-applicable", "unavailable")
            else "unavailable",
            "blocker": "Codex did not report a verified completed task.",
        }
        if result.get("timed_out"):
            status["blocker"] = "Task timed out."
        if result.get("pause"):
            status.update(pause=True, blocker=report.allowed(result.get("blocker"), report.BLOCKERS))
        if (result.get("status") != "success" or build != "passed"
                or tests not in ("passed", "not-applicable")):
            return status

        if (git(checkout, "rev-parse", "HEAD") != original
                or git(checkout, "symbolic-ref", "--short", "HEAD") != BRANCH
                or git(checkout, "diff", "--name-only")
                or git(checkout, "ls-files", "--others", "--exclude-standard")):
            raise ValueError("Task changed Git history or left unstaged changes.")
        staged = git(checkout, "diff", "--cached", "--name-only").splitlines()
        if "PROJECT_STATE.md" not in staged or len(staged) < 2:
            return {**status, "blocker": "Missing staged task changes or state update."}
        git(checkout, "diff", "--cached", "--check")
        scan(checkout, "--tree", git(checkout, "write-tree"), timeout=8)
        if clean_head(workspace) != original or time.monotonic() >= cutoff - 25:
            raise ValueError("Base checkout changed or publication time ran out.")
        name = git(workspace, "config", "--get", "user.name")
        email = git(workspace, "config", "--get", "user.email")
        git(checkout, "-c", f"user.name={name}", "-c", f"user.email={email}",
            "commit", "-m", f"{task} {description.split('. ')[0]}",
            "-m", f"Automation-Task: {task}\nAutomation-Slot: {slot['id']}\n"
                  "Assisted-by: Codex")
        commit = git(checkout, "rev-parse", "HEAD")
        git(workspace, "fetch", "--no-tags", "--no-write-fetch-head", temp, commit)
        if clean_head(workspace) != original:
            raise ValueError("Base checkout changed during task publication.")
        git(workspace, "merge", "--ff-only", commit)
        outcome = {"status": "completed", "build": build, "tests": tests, "commit": commit}
        outcome.update(change_counts(workspace, commit))
        return outcome


def change_counts(workspace, commit):
    rows = git(workspace, "diff-tree", "--no-commit-id", "--numstat", "-r", commit).splitlines()
    numbers = [row.split("\t", 2)[:2] for row in rows]
    names = git(workspace, "diff-tree", "--no-commit-id", "--name-only", "-r", commit)
    areas = set()
    for name in names.splitlines():
        if name.startswith("app/"):
            areas.add("Android app")
        elif name.startswith(".github/"):
            areas.add("GitHub CI")
        elif name.startswith(("automation/", "scripts/")) or name.endswith(".sh"):
            areas.add("tooling")
        elif name.endswith(".md"):
            areas.add("documentation")
        else:
            areas.add("repository files")
    return {
        "areas": sorted(areas),
        "files_changed": len(rows),
        "insertions": sum(int(added) for added, _ in numbers if added.isdigit()),
        "deletions": sum(int(removed) for _, removed in numbers if removed.isdigit()),
    }


def publication_environment():
    push_env = dict(ENV)
    for key in ("SSH_AUTH_SOCK", "XDG_RUNTIME_DIR", "DBUS_SESSION_BUS_ADDRESS"):
        if key in os.environ:
            push_env[key] = os.environ[key]
    push_env["GIT_SSH_COMMAND"] = "ssh -o BatchMode=yes"
    push_env["GH_PROMPT_DISABLED"] = "1"
    return push_env


def scan(workspace, *args, timeout):
    subprocess.run(
        ["/usr/bin/python3", str(Path(__file__).with_name("secret_gate.py")), *args],
        cwd=workspace, env=ENV, timeout=timeout, check=True,
        stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
    )


def publish(workspace, commit):
    if clean_head(workspace) != commit or not re.fullmatch(r"[0-9a-f]{40,64}", commit):
        raise ValueError("Only the verified automation HEAD can be pushed.")
    scan(workspace, commit, timeout=45)
    git(workspace, "-c", "push.followTags=false", "-c", "remote.campaign-push.mirror=false",
        "push", "--no-force", "--recurse-submodules=no", "campaign-push",
        f"{commit}:refs/heads/automation/campaign", environment=publication_environment())


def reconcile(workspace, slot):
    slot.update(status="interrupted", blocker="Run ended before reporting.")
    try:
        record = git(workspace, "log", "--format=%H", "--fixed-strings",
                     f"--grep=Automation-Slot: {slot['id']}")
        if record:
            commit = record.splitlines()[0]
            slot.update(status="completed", commit=commit,
                        blocker="Recovered commit after interrupted reporting.")
            slot.update(change_counts(workspace, commit))
    except subprocess.SubprocessError:
        pass


def tick(directory, workspace, now, rng, executor=execute):
    tick_started = time.monotonic()
    path = directory / "campaign.json"
    if not path.exists():
        return
    campaign = json.loads(path.read_text())
    today = now.date().isoformat()
    remaining = (dt.date.fromisoformat(campaign["end"]) - now.date()).days
    if campaign["status"] == "terminated":
        return
    changed = False
    for date, prior_day in campaign["days"].items():
        if date >= today:
            continue
        for slot in prior_day["slots"]:
            if slot["status"] == "planned":
                slot.update(status="missed")
                changed = True
            elif slot["status"] == "running":
                reconcile(workspace, slot)
                changed = True
    if changed:
        save(path, campaign)
    if remaining <= 0 and campaign["status"] != "expired":
        campaign["status"] = "expired"
        save(path, campaign)
    if now.hour == 10 and now.minute == 5:
        integration.integrate(
            directory, workspace, campaign, now.date(), git=git, clean=clean_head,
            publish=publish, environment=publication_environment(),
            publishing=os.environ.get("VPN_AUDIT_AUTO_PUSH") == "1",
        )
        return
    if remaining <= 0:
        return
    if (directory / "paused").exists():
        return
    if today < campaign["start"] or now.hour != 9:
        return
    day = campaign["days"].get(today)
    if day is None:
        day = {"remaining_days": remaining, "slots": [
            {"id": f"{today}/09:{minute:02}", "minute": minute, "status": "planned"}
            for minute in plan(rng)
        ]}
        campaign["days"][today] = day
        save(path, campaign)

    for slot in day["slots"]:
        if slot["status"] == "running":
            reconcile(workspace, slot)
        if slot["status"] != "planned":
            continue
        if slot["minute"] < now.minute:
            slot.update(status="missed")
            continue
        if slot["minute"] != now.minute:
            continue
        try:
            clean_head(workspace)
            task = select_task(workspace, rng)
        except (ValueError, subprocess.SubprocessError):
            slot.update(status="blocked", blocker="Base checkout unavailable or unsafe.")
            (directory / "paused").touch()
            break
        if task is None:
            slot.update(status="skipped", blocker="No eligible backlog task.")
            continue
        started = time.monotonic()
        slot.update(status="running", task=task[0], description=task[1],
                    started=now.isoformat(), build="unavailable", tests="unavailable")
        save(path, campaign)
        # The deadline is the end of the reserved slot, even for a late dispatch.
        deadline = now.replace(minute=0, second=0, microsecond=0) + dt.timedelta(
            minutes=slot["minute"] + 15
        )
        cutoff = tick_started + (deadline - now).total_seconds()
        try:
            result = executor(workspace, slot, cutoff)
        except (OSError, ValueError, subprocess.SubprocessError):
            result = {"status": "blocked", "pause": True,
                      "blocker": "Runner, Git, or Codex result failed validation."}
        if result.pop("pause", False):
            (directory / "paused").touch()
        slot.update(result, completed=dt.datetime.now().isoformat(),
                    duration_seconds=round(time.monotonic() - started, 2))
        slot.pop("description")
        save(path, campaign)
        print(f"{slot['id']} {slot['task']} {slot['status']}", flush=True)
        report.notify(f"{task[0]} {slot['status']} · campaign day {DAYS - remaining + 1}/{DAYS}")
    save(path, campaign)


def controlled(directory, workspace, executor=execute):
    """Run the first backlog task once without initializing the campaign."""
    if (directory / "campaign.json").exists() or (directory / "paused").exists():
        raise SystemExit("Controlled P0-01 requires an inactive, unpaused campaign.")
    clean_head(workspace)
    task = select_task(workspace, random.SystemRandom())
    if task is None or task[0] != "P0-01":
        raise SystemExit("P0-01 is unavailable or already completed.")
    started = dt.datetime.now()
    slot = {"id": started.isoformat(timespec="seconds"), "task": task[0],
            "description": task[1], "started": started.isoformat(), "status": "running",
            "local_only": True}
    path = directory / "controlled.json"
    save(path, {key: value for key, value in slot.items() if key != "description"})
    try:
        result = executor(workspace, slot, time.monotonic() + 880)
    except (OSError, ValueError, subprocess.SubprocessError):
        result = {"status": "blocked", "pause": True,
                  "blocker": "Runner, Git, or Codex result failed validation."}
    if result.pop("pause", False):
        (directory / "paused").touch()
    slot.update(result, completed=dt.datetime.now().isoformat())
    del slot["description"]
    save(path, slot)
    report.notify(f"P0-01 {slot['status']} · controlled run")
    return 0 if slot["status"] == "completed" else 1


def main():
    state_root = Path(os.environ.get("XDG_STATE_HOME", Path.home() / ".local/state"))
    directory = Path(os.environ.get("STATE_DIRECTORY", state_root / "android-vpn-audit"))
    os.umask(0o077)
    directory.mkdir(mode=0o700, parents=True, exist_ok=True)
    action = sys.argv[1] if len(sys.argv) > 1 else "tick"
    path = directory / "campaign.json"
    paused = directory / "paused"
    with (directory / "lock").open("a") as lock:
        try:
            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            return 0 if action == "tick" else 1
        if action == "activate":
            if path.exists():
                raise SystemExit("Campaign already initialized. Preserve its state and log.")
            start = dt.date.today()
            save(path, {"start": start.isoformat(),
                        "end": (start + dt.timedelta(days=DAYS)).isoformat(),
                        "status": "active", "days": {}})
            paused.unlink(missing_ok=True)
        elif action == "pause":
            paused.touch()
        elif action == "resume":
            campaign = json.loads(path.read_text())
            if campaign["status"] != "active" or dt.date.today().isoformat() >= campaign["end"]:
                raise SystemExit("Campaign is expired or terminated.")
            paused.unlink(missing_ok=True)
        elif action == "resume-publishing":
            campaign = json.loads(path.read_text())
            if campaign["status"] != "expired":
                raise SystemExit("Use resume for an active campaign.")
            paused.unlink(missing_ok=True)
        elif action == "terminate":
            campaign = json.loads(path.read_text())
            campaign["status"] = "terminated"
            save(path, campaign)
            paused.touch()
        elif action == "tick":
            tick(directory, Path.cwd(), dt.datetime.now(), random.SystemRandom())
        elif action == "controlled-p0-01":
            try:
                return controlled(directory, Path.cwd())
            finally:
                controlled_path = directory / "controlled.json"
                if controlled_path.exists():
                    reports = directory / "reports"
                    reports.mkdir(mode=0o700, exist_ok=True)
                    slot = json.loads(controlled_path.read_text())
                    report.write_report(reports / "controlled-p0-01.md",
                                        "# Controlled P0-01 run · campaign inactive\n\n"
                                        + report.day_rows([slot]) + "\n")
        elif action != "report":
            raise SystemExit("Expected activate, pause, resume, terminate, resume-publishing, tick, report, or controlled-p0-01.")
        if path.exists():
            report.render(directory, json.loads(path.read_text()), dt.date.today(), paused.exists())
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
