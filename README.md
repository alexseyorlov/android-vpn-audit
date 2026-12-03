# Android VPN Audit

**Version:** 0.2.0  
**Status:** Experimental Prototype  
**Platform:** Android 8.0+ (API 26)

## Overview

Android VPN Audit is a lightweight, rootless network diagnostics tool designed to investigate VPN visibility, network metadata exposure, and network isolation between Android users.

## Features

- Application UID identification
- Active VPN detection
- Visible network enumeration
- Network capabilities inspection
- Network interface inspection
- IP address and DNS metadata inspection
- Routing information inspection
- Red Shield VPN package visibility check
- Active TCP connectivity testing through visible VPN networks
- Operating system permission enforcement testing

## Technical Architecture

- Language: Java
- Target SDK: Android API 35
- Minimum SDK: Android API 26
- External dependencies: None
- Root access: Not required
- Background services: None

## Experimental Results

Tested on Honor Magic 6 Pro using separate Android user accounts.

| Test | Result |
|---|---|
| Application isolation | PASS |
| Default traffic separation | PASS |
| VPN socket access isolation | PASS |
| User switching | PASS |
| VPN reconnection | PASS |
| Wi-Fi / mobile network switching | PASS |
| Device reboot | PASS |
| VPN metadata isolation | FAIL |
| Complete VPN endpoint IP isolation | Not established |

The tested secondary user could observe VPN network metadata but received an EPERM error when attempting to establish a TCP connection using the VPN network.

## Privacy

The application processes diagnostic information locally. The active connectivity test establishes a TCP connection to 1.1.1.1:443.

No analytics libraries, background monitoring, or automatic report uploads are implemented.

## Known Limitations

- VPN package detection is specific to Red Shield.
- The TCP test destination is hardcoded.
- Network interface enumeration may fail on some devices.
- Public VPN endpoint discovery is not implemented.
- Successful TCP connectivity alone does not verify the actual traffic path.
- Privileged system applications are outside the current testing scope.

## Roadmap

- Configurable connectivity tests
- Public IPv4 and IPv6 detection
- DNS leak testing
- Split tunneling diagnostics
- Network isolation reports
- Improved user interface
- Multi-device compatibility testing
- Report export and comparison

## Disclaimer

This application is an experimental network diagnostics tool. Its results do not constitute a comprehensive security audit or guarantee complete VPN isolation.
