# Project state

- Baseline v0.2.0 at commit `13d02fe`. Java, minimum API 26, target API 35, no external dependencies.
- Stage 01 added development instructions, backlog, changelog, and proposed local automation. Application and manifest are at baseline.
- The baseline APK was manually built and tested on Honor Magic 6 Pro. Under the tested conditions, a secondary user could read VPN metadata and received EPERM when opening a VPN-bound socket. Endpoint confidentiality and the actual TCP path remain unverified.
- Known gaps include interface enumeration failures, missing-network handling, a fixed TCP destination, and coarse failures.
- Stage 01 verification covers file scope and automation checks. APK build verification awaits an executable build procedure. Future device checks are pending manual validation.
- Stage 02 implements a 30-calendar-day campaign with a persistent daily plan, isolated task checkouts, and a local execution log. The timer is inactive.
- Codex CLI 0.172.0 supports the selected flags. Live service verification requires the host user manager and a clean automation checkout.
- Stage 03 adds deterministic local reports, optional notifications, and tested opt-in publication to the automation branch. The controlled P0-01 run is available before campaign activation. Live GitHub credentials and notification delivery await host validation.
- Stage 04 adds weekly draft PR integration, verified fast-forward synchronization, a final review, and CI/secret checks. Publishing and the campaign are inactive. GitHub CLI, repository rules, and live CI still need host verification after P0-01.

## P0-01 completed

- Build with `bash scripts/build-apk.sh --output /absolute/path.apk`. The script requires JDK 17, Python 3, Android SDK Platform 35 and Build Tools 35.0.0. It resolves the SDK from `ANDROID_HOME`, `ANDROID_SDK_ROOT`, or the checkout's `sdk/` directory, in that order. It produces an aligned unsigned APK.
- Verified on Linux x86-64 with OpenJDK 17.0.21.1+2, Android SDK Platform 35 revision 2, Build Tools 35.0.0 (AAPT2 2.19-11948202, D8 8.6.2-dev build abaab469b5ebd4dd2bb91ba0ed6f45277faae4ca, and bundled zipalign), Bash 5.3.20(1), and Python 3.14.10.
- Built from two clean exports of the tracked application with the new script, using different source paths and caller time zones. At `SOURCE_DATE_EPOCH=1700000000`, the APKs matched byte for byte with SHA-256 `7ee2f43b9942ecc628cc4f24ff6b15ea251e86a536e78330fe8bc3a33e7a7954`. Archive integrity, manifest and DEX presence, DEX magic, timestamps, and alignment passed. Signature verification confirmed the expected absence of signatures.
- ZIP timestamps are UTC with two-second resolution and clamp to the ZIP range (1980 through 2107). An unset epoch uses 1980-01-01 UTC. Byte equality was verified with the toolchain above. Other JDK patches, SDK revisions, tool builds, hosts, or effective timestamps may change the output.
- All 14 automation tests passed. Bash syntax, the default timestamp, rejection of relative output paths and invalid epochs, and preservation of existing output after failure passed. Device checks are pending manual validation. No build blockers remain.
- Next task is P0-02, APK verification.

## P0-05 completed

- Expanded Git ignores for local signing files, environment variants, Android build outputs and temporary directories, and common campaign state, notification settings, logs, diagnostics, and service overrides. Documented where to keep private files and signed output.
- Built the unsigned APK in a temporary directory with JDK 17 and Android Build Tools 35.0.0. Archive integrity, expected entry names, DEX magic, alignment, and absence of signature entries and the APK signing block passed.
- All 14 automation tests and 37 filename-only ignore checks passed. No tracked files matched the ignore rules. No local secret files were opened. No blockers. Device checks remain pending manual validation.
- Next in the backlog after P0-05 is P0-06, build, verification, signing, and troubleshooting documentation. The prior P0-02 handoff still applies to unfinished earlier work.
