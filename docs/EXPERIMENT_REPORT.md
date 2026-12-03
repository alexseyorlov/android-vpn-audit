# Android Multi-User VPN Isolation Research

## 1. Research Objective

Determine whether an unprivileged Android application running under a secondary user can detect or access a VPN connection established by the primary user.

## 2. Test Environment

- Device: Honor Magic 6 Pro
- VPN provider: Red Shield
- Primary Android user: ID 0
- Secondary Android user: ID 12
- Diagnostic application: VPN Audit v0.2.0
- Root access: Not used
- Network types: Wi-Fi and mobile data
- Development environment: Linux, Java 17, Android SDK 35
- Research date: December 3, 2026

## 3. Hypotheses

- H1: Secondary-user applications cannot establish connections using the primary user's VPN network.
- H2: Secondary-user applications cannot discover the public VPN server endpoint.
- H3: Network access isolation remains effective after changes in device and network state.

## 4. Experimental Methodology

The same diagnostic application was installed under both Android users.

The application inspected network capabilities, link properties, routing metadata, application package visibility and attempted to establish a TCP connection to 1.1.1.1:443 using sockets explicitly associated with visible VPN networks.

The primary user served as the positive control.

## 5. Experimental Results

| Experiment | Observation |
|---|---|
| Default network detection | Different VPN states |
| Browser public IP comparison | Different public IP addresses |
| VPN package visibility | Not visible to secondary user |
| VPN network enumeration | Visible to both users |
| VPN interface metadata | Visible to both users |
| Primary-user VPN socket test | SUCCESS |
| Secondary-user VPN socket test | EPERM |
| VPN reconnection | Isolation preserved |
| Network type switching | Isolation preserved |
| Device reboot | Isolation preserved |

## 6. Hypothesis Assessment

### H1 — Supported

The tested method of accessing the primary user's VPN network was denied for the secondary user.

### H2 — Inconclusive

The public VPN endpoint was not exposed through the inspected metadata. However, alternative discovery mechanisms were not comprehensively tested.

### H3 — Supported

The tested access restriction remained effective after user switching, VPN reconnection, network type changes and device reboot.

## 7. Research Limitations

- Single device and VPN provider.
- No privileged application testing.
- No packet capture analysis.
- No comprehensive endpoint discovery testing.
- No independent verification of actual TCP traffic paths.
- NetworkInterface enumeration encountered an exception.
- Results cannot be generalized to all Android implementations.

## 8. Conclusion

Android multi-user separation provided effective VPN socket access isolation under the tested conditions.

However, network metadata remained visible across user boundaries.

The experiment supports the effectiveness of Android multi-user network separation for the tested access method, but does not establish complete VPN endpoint confidentiality.
