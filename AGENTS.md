# Android VPN Audit development instructions

- Start a fresh session with this file, PROJECT_STATE.md, and the backlog entry selected by the scheduler. Use repository files as project memory. Read other files only as needed. Limit each execution to one small task and 15 minutes.
- Work in a dedicated automation branch or worktree. Check branch and working tree first and stop on unexpected changes. Protect human edits. Leave verified changes unstaged. The campaign controller stages changes and creates the commit. Keep commits local by default and if an approved push fails. Never commit to main, merge PRs, or publish releases automatically.
- Keep Java, Android API 26+ compatibility, and the dependency-free application unless explicitly approved. Avoid unrelated refactoring.
- Run the build and applicable tests before committing. Record actual results and any unavailable checks. Mark device-dependent checks pending manual validation. Stop on blockers without repeating failed operations.
- Use restricted workspace permissions. Never use sudo, install system packages without approval, search the entire home directory, or reread SDK contents, builds, or backups. Use configured tool paths and targeted checks.
- Keep personal diagnostic data, credentials, passwords, and signing keys out of agent inputs, logs, and Git. Credential use is delegated to the relevant authentication tool. Keep signing secrets outside the checkout. Require explicit user consent for external public-IP diagnostics.
- Update PROJECT_STATE.md with the task outcome, verification, blockers, and the next task before ending, including when blocked. Leave the state update and task changes unstaged for the controller. Failed and incomplete attempts are recorded in the host campaign log.
