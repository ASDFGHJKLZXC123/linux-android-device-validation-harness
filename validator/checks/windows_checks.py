from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from validator.command import CommandResult, CommandRunner
from validator.models import FAIL, PASS, SKIP, WARN, CheckResult


def run_windows_checks(
    config: dict[str, Any],
    artifacts_dir: Path,
    runner: CommandRunner,
) -> tuple[list[CheckResult], dict[str, Any]]:
    checks: list[CheckResult] = []
    metadata: dict[str, Any] = {}
    shell = _shell(config)

    ps_version = _run_powershell_artifact(runner, artifacts_dir, "powershell-version.txt", shell, "$PSVersionTable.PSVersion.ToString()")
    availability = _powershell_availability_check(ps_version)
    checks.append(availability)
    if availability.status == FAIL:
        return checks, metadata

    os_result = _run_powershell_artifact(
        runner,
        artifacts_dir,
        "windows-os.txt",
        shell,
        "(Get-CimInstance Win32_OperatingSystem).Caption",
    )
    arch_result = _run_powershell_artifact(
        runner,
        artifacts_dir,
        "windows-architecture.txt",
        shell,
        "(Get-CimInstance Win32_OperatingSystem).OSArchitecture",
    )
    boot_result = _run_powershell_artifact(
        runner,
        artifacts_dir,
        "windows-last-boot.txt",
        shell,
        "(Get-CimInstance Win32_OperatingSystem).LastBootUpTime",
    )
    metadata.update(
        {
            "powershell_version": ps_version.stdout.strip(),
            "os": os_result.stdout.strip(),
            "architecture": arch_result.stdout.strip(),
            "last_boot": boot_result.stdout.strip(),
        }
    )
    checks.append(_metadata_check(os_result, arch_result))
    checks.append(_disk_check(config, runner, artifacts_dir, shell))
    checks.append(_network_check(runner, artifacts_dir, shell))
    checks.extend(_service_checks(config, runner, artifacts_dir, shell))
    if _feature_enabled(config, "usb"):
        checks.append(_usb_check(config, runner, artifacts_dir, shell))

    return checks, metadata


def _shell(config: dict[str, Any]) -> str:
    windows_config = config.get("windows") if isinstance(config.get("windows"), dict) else {}
    return str(windows_config.get("shell") or "powershell")


def _ps(shell: str, command: str) -> list[str]:
    return [shell, "-NoProfile", "-NonInteractive", "-Command", command]


def _run_powershell_artifact(
    runner: CommandRunner,
    artifacts_dir: Path,
    artifact_name: str,
    shell: str,
    command: str,
    timeout: int = 30,
) -> CommandResult:
    result = runner.run(_ps(shell, command), timeout=timeout)
    output = result.stdout
    if result.stderr:
        output = f"{output}\n[stderr]\n{result.stderr}".strip()
    (artifacts_dir / artifact_name).write_text(output, encoding="utf-8")
    return result


def _powershell_availability_check(result: CommandResult) -> CheckResult:
    if result.returncode == 127:
        return CheckResult("PowerShell availability", FAIL, "PowerShell was not found on PATH.", {"stderr": result.stderr})
    if not result.ok:
        return CheckResult("PowerShell availability", FAIL, "Unable to run PowerShell.", {"stderr": result.stderr})
    return CheckResult("PowerShell availability", PASS, "PowerShell command execution is available.")


def _metadata_check(os_result: CommandResult, arch_result: CommandResult) -> CheckResult:
    if os_result.ok and os_result.stdout.strip() and arch_result.ok and arch_result.stdout.strip():
        return CheckResult("Windows metadata", PASS, "Windows OS and architecture metadata were collected.")
    return CheckResult(
        "Windows metadata",
        WARN,
        "Windows metadata was incomplete.",
        {"os_stderr": os_result.stderr, "architecture_stderr": arch_result.stderr},
    )


def _disk_check(config: dict[str, Any], runner: CommandRunner, artifacts_dir: Path, shell: str) -> CheckResult:
    command = (
        "$disk = Get-CimInstance Win32_LogicalDisk -Filter \"DeviceID='C:'\"; "
        "if (-not $disk) { exit 2 }; "
        "[pscustomobject]@{FreePercent=[math]::Round(($disk.FreeSpace/$disk.Size)*100,2);"
        "FreeGB=[math]::Round($disk.FreeSpace/1GB,2)} | ConvertTo-Json -Compress"
    )
    result = _run_powershell_artifact(runner, artifacts_dir, "windows-disk.json", shell, command)
    if not result.ok:
        return CheckResult("Windows disk space", FAIL, "Unable to collect Windows C: disk usage.", {"stderr": result.stderr})
    try:
        payload = json.loads(result.stdout)
    except json.JSONDecodeError:
        return CheckResult("Windows disk space", WARN, "Unable to parse Windows disk usage JSON.", {"stdout": result.stdout})

    free_percent = float(payload.get("FreePercent", 0))
    threshold = float(config.get("thresholds", {}).get("min_disk_free_percent", 10))
    status = PASS if free_percent >= threshold else FAIL
    return CheckResult(
        "Windows disk space",
        status,
        f"{free_percent:.1f}% free on C:; threshold is {threshold:.1f}%.",
        {"free_percent": free_percent, "threshold_percent": threshold, "free_gb": payload.get("FreeGB")},
    )


def _network_check(runner: CommandRunner, artifacts_dir: Path, shell: str) -> CheckResult:
    result = _run_powershell_artifact(
        runner,
        artifacts_dir,
        "windows-network.txt",
        shell,
        "Test-NetConnection example.com -Port 443 -InformationLevel Quiet",
        timeout=45,
    )
    if result.ok and result.stdout.strip().casefold() == "true":
        return CheckResult("Windows network", PASS, "example.com:443 was reachable.")
    return CheckResult("Windows network", FAIL, "Windows network connectivity check failed.", {"stdout": result.stdout, "stderr": result.stderr})


def _service_checks(config: dict[str, Any], runner: CommandRunner, artifacts_dir: Path, shell: str) -> list[CheckResult]:
    services = config.get("services") or []
    if not services:
        return [CheckResult("Windows service status", SKIP, "No Windows services configured for validation.")]

    checks: list[CheckResult] = []
    for service in services:
        service_name = str(service)
        safe_name = service_name.replace("/", "_").replace("\\", "_")
        command = f"Get-Service -Name '{_ps_quote(service_name)}' | Select-Object -ExpandProperty Status"
        result = _run_powershell_artifact(runner, artifacts_dir, f"windows-service-{safe_name}.txt", shell, command)
        if result.ok and result.stdout.strip().casefold() == "running":
            checks.append(CheckResult(f"Windows service `{service_name}`", PASS, "Service is running."))
        else:
            checks.append(
                CheckResult(
                    f"Windows service `{service_name}`",
                    FAIL,
                    "Service is not running or could not be queried.",
                    {"stdout": result.stdout.strip(), "stderr": result.stderr.strip(), "returncode": result.returncode},
                )
            )
    return checks


def _usb_check(config: dict[str, Any], runner: CommandRunner, artifacts_dir: Path, shell: str) -> CheckResult:
    command = (
        "Get-PnpDevice -PresentOnly | Where-Object { $_.InstanceId -like 'USB*' } | "
        "Select-Object -ExpandProperty FriendlyName"
    )
    result = _run_powershell_artifact(runner, artifacts_dir, "windows-usb-devices.txt", shell, command)
    if not result.ok:
        return CheckResult("Windows USB device detection", WARN, "Unable to enumerate Windows USB devices.", {"stderr": result.stderr})

    output = result.stdout.strip()
    usb_config = config.get("usb") if isinstance(config.get("usb"), dict) else {}
    expected_devices = [str(item) for item in usb_config.get("expected_devices", [])]
    missing = [pattern for pattern in expected_devices if pattern.casefold() not in output.casefold()]
    if missing:
        return CheckResult("Windows USB device detection", FAIL, "Expected USB device patterns were not found.", {"missing_patterns": missing})
    if output:
        device_count = len([line for line in output.splitlines() if line.strip()])
        return CheckResult("Windows USB device detection", PASS, f"Detected {device_count} Windows USB device(s).")
    return CheckResult("Windows USB device detection", WARN, "No Windows USB devices were reported.")


def _feature_enabled(config: dict[str, Any], name: str) -> bool:
    checks = config.get("checks") if isinstance(config.get("checks"), dict) else {}
    return bool(checks.get(name, False))


def _ps_quote(value: str) -> str:
    return value.replace("'", "''")
