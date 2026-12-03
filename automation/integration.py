"""Weekly GitHub integration. This module has no model or merge API calls."""

from datetime import date, timedelta
import json
import os
import re
import subprocess

import report

REPO = "alexseyorlov/android-vpn-audit"
HEAD = "automation/campaign"
REMOTE = "campaign-push"
FAILURE = "GitHub integration stopped. Check authentication, branch history, and remote configuration."


def github(*args, environment):
    output = subprocess.check_output(
        ["gh", "api", *args], env=environment, text=True, timeout=15,
        stderr=subprocess.DEVNULL,
    )
    return json.loads(output)


def description(campaign, heading, start, end, commits=None):
    slots = []
    for day, record in sorted(campaign["days"].items()):
        if start <= date.fromisoformat(day) <= end:
            slots.extend(slot for slot in record["slots"] if slot.get("task")
                         and (commits is None or not slot.get("commit")
                              or slot["commit"] in commits))
    return (
        f"# {heading}\n\n"
        f"Campaign dates covered: {start} through {end}.\n\n"
        + report.day_rows(slots)
        + "\n\n## Known limitations and pending validation\n\n"
        "- Local build and test results are recorded above. GitHub checks must pass before approval.\n"
        "- Multi-device VPN, IPv4/IPv6 and Android multi-user diagnostics need manual device validation.\n"
        "- The prototype experiment covered one device and VPN provider.\n"
        "- Development assisted by Codex. Human review and merge are required.\n"
    )


def sync_main(workspace, head, local_main, pulls, git):
    """Fast-forward the automation checkout after a verified GitHub merge."""
    merged = next((pr for pr in pulls if pr.get("merged_at")), None)
    if merged is None:
        return head
    merge_base = git(workspace, "merge-base", head, local_main)
    if merge_base == head:
        git(workspace, "merge", "--ff-only", local_main)
        return local_main
    if merge_base == local_main:
        return head
    merged_head = merged["head"]["sha"]
    try:
        git(workspace, "merge-base", "--is-ancestor", merged_head, local_main)
    except subprocess.CalledProcessError:
        raise ValueError("The merged automation history is not in main.") from None
    # The merge preserved its source history. Any newer local commits stay in
    # place until a maintainer reconciles the diverged automation branch.
    raise ValueError("Main and the automation checkout diverged.")


def integrate(directory, workspace, campaign, today, *, git, clean, publish,
              environment, api=github, publishing=False):
    start = date.fromisoformat(campaign["start"])
    day = (today - start).days + 1
    if day < 1 or campaign["status"] == "terminated":
        return
    reports = directory / "reports"
    reports.mkdir(mode=0o700, exist_ok=True)
    weeks_completed = min(day, 30) // 7
    final = day >= 30
    if final:
        review = "final"
        first, last = start, start + timedelta(days=29)
    elif weeks_completed:
        review = f"week-{weeks_completed:02}"
        first = start + timedelta(days=(weeks_completed - 1) * 7)
        last = first + timedelta(days=6)
    else:
        review = None
    body = ""
    if review:
        heading = "Final campaign integration review" if final else f"Campaign {review} integration"
        body = description(campaign, heading, first, last)
        report.write_report(reports / f"integration-{review}.md", body)
    if not publishing or (directory / "paused").exists():
        return

    state_file = directory / "integration.json"
    state = json.loads(state_file.read_text()) if state_file.exists() else {}
    if state.get("finished") or state.get("last_checked") == today.isoformat():
        return

    endpoint = f"repos/{REPO}/pulls"
    try:
        head = clean(workspace)
        push_url = git(workspace, "remote", "get-url", "--push", REMOTE)
        fetch_url = git(workspace, "remote", "get-url", REMOTE)
        approved_urls = {f"https://github.com/{REPO}.git", f"git@github.com:{REPO}.git"}
        if push_url not in approved_urls or fetch_url not in approved_urls:
            raise ValueError("Unexpected GitHub repository.")
        git(workspace, "fetch", "--no-tags", REMOTE, "refs/heads/main",
            environment=environment)
        main = git(workspace, "rev-parse", "FETCH_HEAD")
        pulls = api(f"{endpoint}?state=all&base=main&head={REPO.split('/')[0]}:{HEAD}&per_page=100",
                    environment=environment)
        head = sync_main(workspace, head, main, pulls, git)
        if head != main:
            # Avoid publishing base-only or unrelated local commits.
            git(workspace, "merge-base", "--is-ancestor", main, head)
            commits = git(workspace, "log", "--format=%H", f"{main}..{head}").splitlines()
            verify_commits(workspace, commits, campaign, git)
            remote = git(workspace, "ls-remote", "--heads", REMOTE, f"refs/heads/{HEAD}",
                         environment=environment)
            if remote.split()[:1] != [head]:
                publish(workspace, head)
        if review and review not in state and head != main:
            body = description(campaign, heading, start, last, commits=set(commits))
            marker = f"<!-- vpn-audit:{campaign['start']}:{review} -->"
            existing = next((pr for pr in pulls if marker in (pr.get("body") or "")), None)
            open_pr = next((pr for pr in pulls if pr["state"] == "open"), None)
            if existing is not None:
                state[review] = existing["number"]
            else:
                if open_pr is None:
                    pr = api(endpoint, "-X", "POST", "-f", f"title={heading}",
                             "-f", f"head={HEAD}", "-f", "base=main", "-F", "draft=true",
                             "-f", f"body={marker}\n\n{body}", environment=environment)
                else:
                    pr = api(f"{endpoint}/{open_pr['number']}", "-X", "PATCH",
                             "-f", f"body={marker}\n\n{body}", environment=environment)
                state[review] = pr["number"]
        if final and head == main:
            state["finished"] = True
        state["last_checked"] = today.isoformat()
        report.write_report(state_file, json.dumps(state, sort_keys=True) + "\n")
    except (OSError, ValueError, KeyError, subprocess.SubprocessError):
        (directory / "paused").touch()
        report.write_report(reports / "integration-blocker.md", f"# Integration blocked\n\n{FAILURE}\n")
        print(FAILURE, flush=True)


def verify_commits(workspace, commits, campaign, git):
    verified = {
        slot.get("commit")
        for record in campaign["days"].values()
        for slot in record["slots"]
        if slot.get("status") == "completed" and slot.get("build") == "passed"
        and slot.get("tests") in {"passed", "not-applicable"}
    }
    for commit in commits:
        message = git(workspace, "show", "-s", "--format=%B", commit)
        if commit in verified and re.search(r"^Assisted-by: Codex$", message, re.M):
            continue
        # A maintainer may explicitly approve the infrastructure commit and
        # a separately verified controlled P0-01 commit by full SHA.
        allowed = os.environ.get("VPN_AUDIT_APPROVED_BOOTSTRAP", "").split()
        if commit not in allowed:
            raise ValueError("Unverified commit in the publication range.")
