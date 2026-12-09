# Backlog

Each entry is a separate execution. The campaign chooses among eligible entries at the highest available priority. Scheduler dependencies and tasks requiring manual intervention are defined in automation/run.py. Record verified progress in PROJECT_STATE.md.

## P0 — Engineering foundation

- P0-01 Add a repeatable unsigned APK build script for JDK 17 and Android SDK Platform 35 / Build Tools 35.0.0. Expose `bash scripts/build-apk.sh --output /absolute/path.apk` and honor `SOURCE_DATE_EPOCH` for deterministic output. Verify from a clean checkout that the APK contains the manifest and classes.dex. Record exact tool versions and any byte-for-byte reproducibility limits.
- P0-02 Add APK verification for package ID, SDK levels, DEX contents, alignment, and signatures when applicable.
- P0-03 Add basic automated tests for build-script input validation and failure handling.
- P0-04 Provide opt-in local signing and verify the resulting signature. Keep credentials outside the checkout and logs.
- P0-05 Review ignore rules and build outputs for secret exposure. Cover local signing and automation files that could contain private data.
- P0-06 Document the automated build, verification, signing, and troubleshooting commands.
- P0-07 Validate the staged GitHub CI build and verification on the dedicated branch after publishing is approved. Verify runner eligibility and allowance.
- P0-08 Confirm the maintainer’s license choice and add the approved open-source license.

## P1 — Reliability

- P1-01 Handle interface enumeration exceptions and empty results while preserving other diagnostics.
- P1-02 Handle a missing active network explicitly.
- P1-03 Report when there are no visible VPN networks.
- P1-04 Classify diagnostic exceptions and distinguish access denial from connectivity failures such as refusal or timeout.

## P2 — Network diagnostics

- P2-01 Make the connectivity destination configurable and validate host and port.
- P2-02 Detect public IPv4 and IPv6 with explicit consent before sending requests.
- P2-03 Present DNS configuration for visible networks.
- P2-04 Add consent-based DNS leak diagnostics and document what the observations establish.
- P2-05 Add split tunneling diagnostics and document what the observations establish.
- P2-06 Label VPN server endpoints and public egress addresses separately where evidence supports either.
- P2-07 Improve multi-user reporting and document positive controls and scope.

## P3 — User experience

- P3-01 Present diagnostics in a structured interface.
- P3-02 Render human-readable statuses and error messages.
- P3-03 Add a refresh action with safe handling of overlapping runs.
- P3-04 Add redaction for sensitive diagnostic fields.
- P3-05 Add user-initiated export with redaction enabled by default.
- P3-06 Localize the interface in English and Russian.

## P4 — Product maturity

- P4-01 Define a compatibility matrix and run checks on additional devices and Android versions.
- P4-02 Set and document Android version codes and version names.
- P4-03 Automate release preparation with manual publication.
- P4-04 Add product documentation and screenshots using sanitized sample data.
- P4-05 Add a release regression checklist and record each device result.
