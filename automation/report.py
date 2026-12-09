"""Render Markdown from approved campaign fields and send status notifications."""

from datetime import date, datetime, timedelta
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import tempfile
from urllib.parse import urlencode
from urllib.request import Request, urlopen

STATUSES = {
    "active", "expired", "terminated", "planned", "running", "missed",
    "interrupted", "skipped", "blocked", "completed", "paused",
}
AREAS = {"Android app", "GitHub CI", "tooling", "documentation", "repository files"}
CHECKS = {"passed", "failed", "unavailable", "not-applicable"}
BLOCKERS = {
    "Run ended before reporting.",
    "Recovered commit after interrupted reporting.",
    "Base checkout unavailable or unsafe.",
    "No eligible backlog task.",
    "Runner, Git, or Codex result failed validation.",
    "ChatGPT CLI login could not be confirmed.",
    "Codex reported an error. Check login and quota.",
    "Codex reported an authentication or usage limit.",
    "Codex did not return a successful turn.",
    "Task timed out.",
    "Insufficient time for verification.",
    "Codex did not report a verified completed task.",
    "Missing staged task changes or state update.",
    "Optional push failed. Commit retained locally.",
    "GitHub authentication or push failed. Commit retained locally.",
    "P0-01 is unavailable or already completed.",
}


def allowed(value, choices):
    return value if isinstance(value, str) and value in choices else "—"


def timestamp(value):
    if not isinstance(value, str):
        return "—"
    try:
        return datetime.fromisoformat(value).isoformat(timespec="seconds")
    except ValueError:
        return "—"


def integer(value):
    return str(value) if type(value) is int and value >= 0 else "—"


def slot_line(slot):
    task = slot.get("task", "")
    task = task if isinstance(task, str) and re.fullmatch(r"P[0-4]-\d{2}", task) else "—"
    commit = slot.get("commit", "")
    commit = commit if isinstance(commit, str) and re.fullmatch(r"[0-9a-f]{40,64}", commit) else "—"
    minute = slot.get("minute")
    planned = f"09:{minute:02}" if type(minute) is int and 0 <= minute <= 45 else "manual"
    blocker = allowed(slot.get("blocker"), BLOCKERS)
    if blocker == "—" and slot.get("blocker"):
        blocker = "See local runner status."
    areas = ", ".join(area for area in sorted(AREAS) if area in slot.get("areas", []))
    changes = f"{areas} · " if areas else ""
    return (
        f"| {planned} | {task} | {timestamp(slot.get('started'))} | "
        f"{timestamp(slot.get('completed'))} | {allowed(slot.get('status'), STATUSES)} | "
        f"{changes}{integer(slot.get('files_changed'))} files / "
        f"+{integer(slot.get('insertions'))} / −{integer(slot.get('deletions'))} | "
        f"{allowed(slot.get('build'), CHECKS)} | {allowed(slot.get('tests'), CHECKS)} | "
        f"`{commit}` | {blocker} |"
    )


def day_rows(slots):
    return "\n".join([
        "| Planned | Task | Started | Finished | Outcome | Changes | Build | Tests | Commit | Blocker |",
        "| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |",
        *(slot_line(slot) for slot in slots),
    ])


def write_report(path, content):
    if path.exists() and path.read_text() == content:
        return
    with tempfile.NamedTemporaryFile(mode="w", encoding="utf-8", dir=path.parent,
                                     delete=False) as stream:
        stream.write(content)
    Path(stream.name).replace(path)


def render(directory, campaign, today, paused):
    reports = directory / "reports"
    reports.mkdir(mode=0o700, exist_ok=True)
    start = date.fromisoformat(campaign["start"])
    end = date.fromisoformat(campaign["end"])
    progress = min(30, max(0, (today - start).days + 1))
    status = allowed(campaign["status"], STATUSES)
    if paused and status == "active":
        status = "paused"
    header = f"Campaign day **{progress} / 30** · {status}\n"
    days = {date.fromisoformat(day): entry["slots"] for day, entry in campaign["days"].items()}
    if start <= today < end and status in {"active", "paused"}:
        days.setdefault(today, [])
    write_report(reports / "campaign.md", "# Campaign progress\n\n" + header)
    sections = []
    for day in sorted(days):
        day_number = (day - start).days + 1
        rows = day_rows(days[day])
        write_report(reports / f"daily-{day.isoformat()}.md",
                     f"# Daily development report · {day}\n\n"
                     f"Campaign day **{day_number} / 30** · {status}\n\n{rows}\n")
        sections.append((day_number, f"## {day}\n\n{rows}\n"))
    for week in range(1, (progress + 6) // 7 + 1):
        last_day = min(start + timedelta(days=week * 7 - 1), end - timedelta(days=1))
        cumulative = "\n".join(section for number, section in sections if number <= week * 7)
        write_report(reports / f"week-{week:02}.md",
                     f"# Cumulative development report through {last_day}\n\n"
                     f"{header}\n{cumulative}")


def notify(message):
    desktop = shutil.which("notify-send")
    if desktop:
        try:
            subprocess.run([desktop, "--app-name=Android VPN Audit",
                            "Android VPN Audit", message], timeout=2,
                           stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        except (OSError, subprocess.TimeoutExpired):
            print("Desktop notification unavailable.", flush=True)
    config = os.environ.get("VPN_AUDIT_TELEGRAM_CONFIG")
    if not config:
        return
    try:
        path = Path(config)
        if path.stat().st_mode & 0o077:
            raise ValueError("Telegram config must be private.")
        settings = json.loads(path.read_text())
        token, chat = settings["bot_token"], str(settings["chat_id"])
        if not re.fullmatch(r"\d+:[A-Za-z0-9_-]+", token) or not re.fullmatch(r"-?\d+", chat):
            raise ValueError("Invalid Telegram config.")
        request = Request(f"https://api.telegram.org/bot{token}/sendMessage",
                          data=urlencode({"chat_id": chat, "text": message}).encode())
        with urlopen(request, timeout=3):
            pass
    except (OSError, ValueError, KeyError, TypeError):
        print("Telegram notification unavailable.", flush=True)
