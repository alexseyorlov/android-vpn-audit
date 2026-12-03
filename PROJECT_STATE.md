# Project state

- Baseline v0.2.0 at commit `13d02fe`. Java, minimum API 26, target API 35, no external dependencies.
- Stage 01 added development instructions, backlog, changelog, and proposed local automation. Application and manifest are at baseline.
- The baseline APK was manually built and tested on Honor Magic 6 Pro. Under the tested conditions, a secondary user could read VPN metadata and received EPERM when opening a VPN-bound socket. Endpoint confidentiality and the actual TCP path remain unverified.
- Known gaps include interface enumeration failures, missing-network handling, a fixed TCP destination, coarse failures, and a manual APK pipeline.
- Stage 01 verification covers file scope and automation checks. APK build verification awaits an executable build procedure. Future device checks are pending manual validation.
- Stage 02 implements a 30-calendar-day campaign with a persistent daily plan, isolated task checkouts, and a local execution log. The timer is inactive.
- Codex CLI 0.172.0 supports the selected flags. Live service verification requires the host user manager and a clean automation checkout.
- P0-01 establishes the build needed to verify campaign task commits.
- Stage 03 adds deterministic local reports, optional notifications, and tested opt-in publication to the automation branch. The controlled P0-01 run is available before campaign activation. Live GitHub credentials and notification delivery await host validation.
- Stage 04 adds weekly draft PR integration, verified fast-forward synchronization, a final review, and CI/secret checks. Publishing and the campaign are inactive. GitHub CLI, repository rules, and live CI still need host verification after P0-01.
