# Local development campaign

The activation date is day one. The campaign ends at local midnight after day
30. Activate before 09:00 to use the full first day. The user timer wakes the
service each minute from 09:00 through 09:45. The first wake each day persists a
uniform random count of one, two, or three slots and samples minute starts with
at least 15 minutes between them. Each slot expires at its reserved deadline
or 10:00, whichever comes first. Missed minutes are skipped. A systemd service
and a file lock prevent overlap. Restarts reuse the state and consume interrupted
slots. Expired and terminated campaigns perform no work on future timer wakes.

Task selection uses the highest eligible backlog priority, explicit
dependencies, and completed task IDs in Git trailers. Tasks requiring a license
decision or device testing are manual. Empty slots are skipped. Codex works in a
disposable clone and stages its result. The controller checks the result, build
and test statuses, staged diff, branch, and base commit. It creates one commit
with current timestamps and a Codex attribution trailer, then fast-forwards
the dedicated checkout. Incomplete work is discarded and recorded. Build and
test statuses are reported by the task session.

The campaign log is `${XDG_STATE_HOME:-$HOME/.local/state}/android-vpn-audit/campaign.json`.
It records planned slots, selected IDs, actual timestamps, duration,
verification status, local commit, remaining days and blockers. The controller
pauses on CLI authentication, quota and runner errors. The journal records slot
outcomes without raw agent output. A service interruption can leave timestamps
or verification fields unavailable. A committed slot can be recovered by its
Git trailer.

Keep the campaign state directory, diagnostics, and systemd overrides outside
the checkout. The ignore rules cover common local copies of these files.

## Install without activating

Use a clean independent clone at `~/Документы/android-vpn-audit-automation` on
`automation/run`, containing the reviewed infrastructure in Git. Configure
`user.name` and `user.email` for that checkout and log in to Codex using
ChatGPT. The runner uses workspace-write, approvals set to never, an
environment allowlist, and the default Codex credentials location. No API keys
or provider configuration are passed to Codex. Ensure the host SDK is
discoverable by the build script. Adjust WorkingDirectory and CODEX if the host
uses other paths.

For a fresh automation checkout, copy the reviewed infrastructure from the
isolated staging checkout and make a local infrastructure commit. Run these
commands once with an unused destination directory.

```sh
stage=/tmp/android-vpn-audit-stage-01.zC7d7M
git clone --no-local --single-branch --branch automation/stage-01 "$stage" "$HOME/Документы/android-vpn-audit-automation"
cd ~/Документы/android-vpn-audit-automation
git switch -c automation/run
git remote remove origin
cp -R "$stage"/{.github,AGENTS.md,BACKLOG.md,CHANGELOG.md,PROJECT_STATE.md,automation} .
git add .github AGENTS.md BACKLOG.md CHANGELOG.md PROJECT_STATE.md automation
git commit -m 'Prepare local development campaign infrastructure' -m 'Assisted-by: Codex'
```

```sh
cd ~/Документы/android-vpn-audit-automation
install -d ~/.config/systemd/user
install -m 644 automation/android-vpn-audit.{service,timer} ~/.config/systemd/user/
systemctl --user daemon-reload
```

## Activate

```sh
cd ~/Документы/android-vpn-audit-automation
python3 automation/run.py activate && systemctl --user enable --now android-vpn-audit.timer
```

## Pause

```sh
cd ~/Документы/android-vpn-audit-automation
systemctl --user stop android-vpn-audit.timer android-vpn-audit.service &&
  python3 automation/run.py pause
```

## Resume

Review the campaign log and resolve the blocker first. Resuming keeps the
original dates and daily plans.

```sh
cd ~/Документы/android-vpn-audit-automation
python3 automation/run.py resume && systemctl --user start android-vpn-audit.timer
```

## Terminate

```sh
cd ~/Документы/android-vpn-audit-automation
systemctl --user disable --now android-vpn-audit.timer &&
  systemctl --user stop android-vpn-audit.service &&
  python3 automation/run.py terminate
```

## Status and manual scheduler check

A manual scheduler check observes the same time window, slot, and pause rules.

```sh
systemctl --user status android-vpn-audit.timer android-vpn-audit.service
journalctl --user -u android-vpn-audit.service -n 50
systemctl --user start android-vpn-audit.service
```

## Weekly GitHub integration and publishing opt-in

The same locked service checks integration at 10:05 host time, after
development slots finish. It pushes verified changes to
`refs/heads/automation/campaign` and prepares a draft PR targeting `main`
at the end of each campaign week. An existing open PR is updated rather than
creating a duplicate. The controller generates reports without a model call.
Routine integration uses zero AI review sessions. If requested, use at most
one separate AI review session per weekly integration. The final cumulative
integration review is generated after day 30's development window.

Before enabling publishing, create a `main` branch ruleset requiring at least
one approving human review, dismissal of stale approvals on new commits, and
the **APK build and tests** and **Secret scan** checks. Disable force-pushes
and bypass for the automation identity. Use GitHub's **Create a merge commit**
option so the merged source commits retain their identities. After detecting a
human merge, the runner only fast-forwards the local automation branch.
Divergence, squash/rebase merges that cannot be fast-forwarded, and dirty
checkouts pause integration and preserve local work. Reconcile the dedicated
checkout before resuming. The runner never merges PRs or publishes releases.

The GitHub identity needs repository access to `alexseyorlov/android-vpn-audit`
and permission to update `automation/campaign`. For a fine-grained credential,
grant **Contents: Read and write**, **Pull requests: Read and write**, and
**Workflows: Read and write** when pushing changes under `.github/workflows`.
GitHub includes **Metadata: Read**. For a classic credential on a private repo,
use `repo`, or `public_repo` for public-repository-only access, and `workflow`
when pushing workflow changes. Keep credentials in the existing Git helper,
SSH agent, and GitHub CLI credential store. No admin, release, or merge token
is needed. Actions run with `contents: read`.

Sources: [GitHub pull request permissions](https://docs.github.com/en/rest/pulls/pulls#create-a-pull-request)
and [workflow file permissions](https://docs.github.com/en/rest/repos/contents#create-or-update-file-contents).

Only after explicit publishing approval, authenticate the existing Git and
GitHub CLI tools and configure the remote from the dedicated checkout.

```sh
cd ~/Документы/android-vpn-audit-automation
gh auth status --hostname github.com
git remote add campaign-push https://github.com/alexseyorlov/android-vpn-audit.git
systemctl --user edit android-vpn-audit.service
```

In the drop-in, set the following. Replace the placeholders with the exact
reviewed infrastructure commit and verified controlled P0-01 commit IDs
that are not yet on GitHub main. Regular campaign commits are verified against
the persistent slot records and need no allowlist entry.

```ini
[Service]
Environment=VPN_AUDIT_AUTO_PUSH=1
Environment="VPN_AUDIT_APPROVED_BOOTSTRAP=<infrastructure-sha> <controlled-p0-01-sha>"
```

Run `systemctl --user daemon-reload`. Remove the enable flag to return to
local-only operation. An authentication failure pauses the service workflow,
preserves commits locally, and writes `reports/integration-blocker.md`.
After expiry, use `python3 automation/run.py resume-publishing` to clear an
integration pause without restarting development. Review the final record in
`reports/integration-final.md`.

## CI contract

P0-01 supplies `bash scripts/build-apk.sh --output /absolute/path.apk`.
The script must produce an unsigned APK, use JDK 17 and pinned Android SDK
components and honor `SOURCE_DATE_EPOCH`. CI builds twice and compares bytes,
checks archive integrity and verifies the manifest and DEX entries. CI runs
the automation tests and `scripts/test.sh` when present. The secret gate
scans common credential signatures and private key file types in tracked Git
history and prints only the pass/fail result. The gate also checks staged
changes before automated commits. It does not guarantee that every type of
secret will be detected.

## Markdown reports and notifications

Reports live under
`${XDG_STATE_HOME:-$HOME/.local/state}/android-vpn-audit/reports/`. The runner
regenerates daily files, cumulative seven-day reports anchored to the activation
date, and `campaign.md` from the local execution record. Generate the reports
on demand with `python3 automation/run.py report`. Changes are summarized by
repository area and line counts. Task messages, paths, remote errors, and raw
model output are excluded.

If `notify-send` and a desktop notification session are available, the runner
sends a short task outcome. For optional Telegram notifications, place a JSON
object with `bot_token` and `chat_id` in a private file outside the repository
with mode `0600`. Set `VPN_AUDIT_TELEGRAM_CONFIG` to its absolute path in a
systemd user service drop-in and reload the user manager. Notifications carry
only the task ID, outcome and campaign day. Delivery is best effort.

## Run one controlled P0-01 task before activating the campaign

After installing the units, use the command below from the dedicated checkout.
It runs one task immediately, outside the recurring schedule, with the same
branch checks, lock, sandbox and time limit. It keeps the verified commit local
and writes `reports/controlled-p0-01.md` under the state directory. The timer
stays inactive. P0-01 implements the APK build during this execution, so have
the existing JDK 17 and SDK Platform 35 / Build Tools 35.0.0 ready. If your SDK uses a custom location, add `--setenv=ANDROID_HOME="$ANDROID_HOME"` to the command with the host SDK path set. If an
authentication failure pauses the run, correct the login and remove the
state directory's `paused` marker before trying again.

```sh
cd ~/Документы/android-vpn-audit-automation
systemd-run --user --wait --collect --unit=android-vpn-audit-controlled \
  --working-directory="$PWD" \
  --property=StateDirectory=android-vpn-audit \
  --property=StateDirectoryMode=0700 \
  --property=RuntimeMaxSec=14min55s --property=TimeoutStopSec=5s \
  --property=KillMode=control-group --property=NoNewPrivileges=yes \
  /usr/bin/python3 automation/run.py controlled-p0-01
```
