# Device Validation Report: ubuntu-vm

## Summary

- Target: ubuntu-vm
- Target type: linux
- Overall status: WARN
- Checks passed: 10
- Warnings: 1
- Failures: 0
- Skipped: 0

## Findings

| Check | Status | Notes |
|---|---|---|
| OS metadata | PASS | OS release and kernel metadata were collected. |
| Architecture | PASS | Detected architecture `aarch64`. |
| Memory availability | PASS | 2048 MB available; threshold is 512 MB. |
| Disk space | PASS | 62% free on root filesystem; threshold is 15%. |
| Network route | PASS | Default network route is present. |
| DNS resolution | PASS | example.com resolved successfully. |
| Service `ssh` | PASS | Service is active. |
| Kernel log scan | WARN | 1 configured kernel log pattern(s) found. |
| USB device detection | PASS | Detected 2 USB device(s). |
| Temperature | PASS | Maximum reported temperature is 45.0 C; threshold is 85.0 C. |
| C++ diagnostic | PASS | C++ diagnostic completed successfully. |
