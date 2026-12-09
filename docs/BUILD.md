# Build Instructions

## 1. Requirements

- Linux
- Java Development Kit 17
- Android SDK Platform 35
- Android SDK Build Tools 35.0.0
- Python 3
- ADB (optional, for device installation)

Android Studio and Gradle are not required.

## 2. Project Structure

```text
android-vpn-audit/
├── app/
│   ├── src/
│   │   └── MainActivity.java
│   └── AndroidManifest.xml
├── docs/
├── .gitignore
└── README.md
```

## 3. Build Pipeline

The application is built using standard Android SDK command-line tools:

| Stage | Tool | Output |
|---|---|---|
| Java compilation | javac | Java bytecode |
| DEX conversion | d8 | classes.dex |
| APK packaging | aapt2 | Unsigned APK |
| DEX insertion | Python zipfile | Complete unsigned APK |
| APK alignment | zipalign | Aligned APK |
| APK signing | apksigner | Signed APK |
| Signature verification | apksigner verify | Verification result |

## 4. Signing

Each developer must generate and maintain their own signing key.

Store private signing keys, signing property files, and passwords outside the
checkout. Write signed APKs and any accompanying signature files to a local
output directory outside the checkout. The build script produces an unsigned APK
from the application manifest and compiled Java sources.

## 5. Installation

Install the signed APK:

```bash
adb install vpn-audit.apk
```

For a specific Android user:

```bash
adb install --user 12 vpn-audit.apk
```

List available Android users:

```bash
adb shell pm list users
```

## 6. Verification

Launch VPN Audit and inspect the generated network diagnostics report.

When testing multi-user VPN isolation, install the same APK under both users and compare their results.

## 7. Current Build Limitations

The original prototype was compiled manually using Android SDK command-line tools.

An automated build script and continuous integration pipeline are planned for a future release.

The original signing key and local SDK installation are intentionally excluded from the repository.
