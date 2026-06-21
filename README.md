# Linux/Android Device Validation Automation Harness

Small validation harness for Linux and Android smoke testing with ARM-aware diagnostics. It collects OS and device metadata, runs basic health checks, scans logs for failure patterns, and writes JSON plus Markdown reports.

This is Linux/Android OS validation and device diagnostics work. It is BSP-adjacent validation automation, not BSP development.

## What It Validates

- Local Linux metadata: architecture, kernel, OS release, CPU, memory, disk, network, DNS, services, and dmesg
- Linux USB device enumeration and thermal zone checks
- Remote Linux validation over SSH
- QEMU ARM64 and Raspberry Pi validation profiles over SSH
- Android emulator/device metadata through ADB
- Android storage and Settings launch smoke test
- Optional APK install and launch smoke test
- Linux kernel log and Android logcat failure patterns
- Optional C++17 machine diagnostic CLI output
- Basic Windows validation through PowerShell
- JSON, Markdown, HTML, and dashboard report output

## Project Layout

```text
configs/              YAML validation configs
validator/            Python CLI, runners, checks, and report writers
cpp_diag/             C++17 diagnostic CLI
tests/                pytest suite with mocked command output
sample_reports/       Static example reports
.github/workflows/    CI, C++ build, and artifact upload workflow
```

## Setup

```bash
python3 -m venv .venv
source .venv/bin/activate
python -m pip install --upgrade pip
python -m pip install -e ".[dev]"
```

If your checkout path contains a colon, Python may refuse to create `.venv` inside the project directory. Use a venv outside the workspace instead:

```bash
python3 -m venv /tmp/device_validation_harness_venv
source /tmp/device_validation_harness_venv/bin/activate
python -m pip install -e ".[dev]"
```

## Run Tests

```bash
pytest
```

Tests mock Linux and Android command output, so CI does not require a VM, Android emulator, or real device.

## Build C++ Diagnostic

```bash
cmake -S cpp_diag -B cpp_diag/build
cmake --build cpp_diag/build
./cpp_diag/build/cpp_diag
```

## Run Linux Validation

```bash
python -m validator.cli run-linux --config configs/linux_local.yaml --out reports/linux-run
```

Outputs:

```text
reports/linux-run/report.json
reports/linux-run/report.md
reports/linux-run/report.html
reports/index.html
reports/linux-run/artifacts/
```

## Run Remote Linux Over SSH

Edit `configs/linux_ssh.yaml` with the VM or target address, then run:

```bash
python -m validator.cli run-linux-ssh --config configs/linux_ssh.yaml --out reports/linux-ssh-run
```

The SSH runner is intended for Ubuntu VMs and other Linux targets where SSH is available. It reuses the Linux checks and captures artifacts locally under the output directory.

## Run QEMU ARM64 or Raspberry Pi Validation

Start the guest or device first, make sure SSH works, then edit the matching config:

```bash
python -m validator.cli run-qemu-arm64 --config configs/qemu_arm64.yaml --out reports/qemu-arm64-run
python -m validator.cli run-raspberry-pi --config configs/raspberry_pi.yaml --out reports/raspberry-pi-run
```

QEMU ARM64 validation checks for the host `qemu-system-aarch64` binary when available and validates the guest architecture over SSH. Raspberry Pi validation adds model and throttling checks with `vcgencmd get_throttled`.

## Run Android Validation

Start an Android emulator or connect a device first, then run:

```bash
adb devices
python -m validator.cli run-android --config configs/android_emulator.yaml --out reports/android-run
```

If no Android device is connected, the command still writes a report with an ADB device detection failure.

To include an APK smoke test, set `apk.path` and `apk.package` in `configs/android_emulator.yaml`. If `apk.activity` is omitted, the harness launches through `monkey`.

## Run Windows Validation

On a Windows host with PowerShell available:

```bash
python -m validator.cli run-windows --config configs/windows_basic.yaml --out reports/windows-run
```

The Windows target collects OS, architecture, disk, network, optional service status, and optional USB device information.

## Run Everything

```bash
python -m validator.cli run-all --out reports/full-run
```

## Dashboard

Every run writes `report.html` next to `report.json` and `report.md`. A dashboard is written as `index.html` for the report root. You can rebuild it from existing reports:

```bash
python -m validator.cli render-dashboard --reports-dir reports --out reports/index.html
```

## Report Snippet

```text
| Check | Status | Notes |
|---|---|---|
| OS metadata | PASS | OS release and kernel metadata were collected. |
| Architecture | PASS | Detected architecture `aarch64`. |
| Memory availability | PASS | 2048 MB available; threshold is 512 MB. |
| Kernel log scan | WARN | 1 configured kernel log pattern(s) found. |
| C++ diagnostic | PASS | C++ diagnostic completed successfully. |
```

## Real vs Mocked Environments

- Linux validation is intended to run inside an Ubuntu VM or Linux target.
- Android validation is intended to run from the host with Android SDK Platform-Tools installed.
- SSH validation requires the target to accept non-interactive SSH from the host.
- QEMU ARM64 and Raspberry Pi validation assume the target OS is already booted and reachable over SSH.
- Windows validation is intended to run on a Windows host with PowerShell.
- CI and unit tests mock shell command output so they remain hardware-independent.
- The C++ diagnostic is built locally with CMake and included in the Linux report when the binary exists.
- GitHub Actions uploads generated validation reports and the C++ diagnostic binary as workflow artifacts.

## Resume Bullet

Built an ARM-aware Linux/Android device validation automation harness using Python, C++17, CMake, and ADB to collect OS diagnostics, parse kernel and logcat errors, run smoke checks, and generate pass/fail validation reports.
