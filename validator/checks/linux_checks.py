from __future__ import annotations

from pathlib import Path
from typing import Any

from validator.command import CommandResult, CommandRunner
from validator.checks.log_parsers import DEFAULT_LINUX_PATTERNS, scan_log_patterns, status_from_findings
from validator.models import FAIL, PASS, SKIP, WARN, ArtifactRef, CheckResult


def run_linux_checks(
    config: dict[str, Any],
    artifacts_dir: Path,
    runner: CommandRunner,
) -> tuple[list[CheckResult], dict[str, Any]]:
    command_artifacts: dict[str, CommandResult] = {}
    checks: list[CheckResult] = []
    metadata: dict[str, Any] = {}

    command_artifacts["architecture"] = _run_artifact(runner, artifacts_dir, "architecture.txt", ["uname", "-m"])
    command_artifacts["uname"] = _run_artifact(runner, artifacts_dir, "uname.txt", ["uname", "-a"])
    command_artifacts["cpuinfo"] = _run_artifact(runner, artifacts_dir, "cpuinfo.txt", ["cat", "/proc/cpuinfo"])
    command_artifacts["meminfo"] = _run_artifact(runner, artifacts_dir, "meminfo.txt", ["cat", "/proc/meminfo"])
    command_artifacts["df"] = _run_artifact(runner, artifacts_dir, "df.txt", ["df", "-h"])
    command_artifacts["df_root"] = _run_artifact(runner, artifacts_dir, "df-root.txt", ["df", "-P", "/"])
    command_artifacts["ip_addr"] = _run_artifact(runner, artifacts_dir, "ip-addr.txt", ["ip", "addr"])
    command_artifacts["ip_route"] = _run_artifact(runner, artifacts_dir, "ip-route.txt", ["ip", "route"])
    command_artifacts["dns"] = _run_artifact(runner, artifacts_dir, "dns-example.com.txt", ["getent", "hosts", "example.com"])
    command_artifacts["dmesg"] = _run_artifact(runner, artifacts_dir, "dmesg.txt", ["dmesg"])
    command_artifacts["os_release"] = _run_artifact(runner, artifacts_dir, "os-release.txt", ["cat", "/etc/os-release"])

    os_release_text = command_artifacts["os_release"].stdout

    architecture = command_artifacts["architecture"].stdout.strip()
    kernel = command_artifacts["uname"].stdout.strip()
    metadata.update(
        {
            "architecture": architecture,
            "kernel": kernel,
            "os": _parse_os_release(os_release_text),
        }
    )

    checks.append(_os_metadata_check(command_artifacts["uname"], os_release_text))
    checks.append(_architecture_check(architecture, config))
    checks.append(_memory_check(command_artifacts["meminfo"], config))
    checks.append(_disk_check(command_artifacts["df_root"], config))
    checks.append(_network_route_check(command_artifacts["ip_route"]))
    checks.append(_dns_check(command_artifacts["dns"]))
    checks.extend(_service_checks(config, runner, artifacts_dir))
    checks.append(_dmesg_check(command_artifacts["dmesg"], config))
    if _feature_enabled(config, "usb"):
        checks.append(_usb_check(config, runner, artifacts_dir))
    if _feature_enabled(config, "thermal"):
        checks.append(_thermal_check(config, runner, artifacts_dir))
    if _is_raspberry_pi_target(config):
        checks.append(_raspberry_pi_model_check(runner, artifacts_dir))
        checks.append(_raspberry_pi_throttling_check(runner, artifacts_dir))

    return checks, metadata


def _run_artifact(
    runner: CommandRunner,
    artifacts_dir: Path,
    artifact_name: str,
    command: list[str],
    timeout: int = 30,
) -> CommandResult:
    result = runner.run(command, timeout=timeout)
    output = result.stdout
    if result.stderr:
        output = f"{output}\n[stderr]\n{result.stderr}".strip()
    (artifacts_dir / artifact_name).write_text(output, encoding="utf-8")
    return result


def _parse_os_release(text: str) -> dict[str, str]:
    parsed: dict[str, str] = {}
    for line in text.splitlines():
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, value = line.split("=", 1)
        parsed[key] = value.strip().strip('"')
    return parsed


def _os_metadata_check(uname_result: CommandResult, os_release_text: str) -> CheckResult:
    if uname_result.ok and "PRETTY_NAME" in os_release_text:
        return CheckResult("OS metadata", PASS, "OS release and kernel metadata were collected.")
    if uname_result.ok:
        return CheckResult("OS metadata", WARN, "Kernel metadata was collected, but OS release metadata was incomplete.")
    return CheckResult("OS metadata", FAIL, "Unable to collect kernel metadata.", {"stderr": uname_result.stderr})


def _architecture_check(architecture: str, config: dict[str, Any]) -> CheckResult:
    target = config.get("target", {})
    required = target.get("required_architecture")
    supported = target.get("supported_architectures")
    if required and architecture != required:
        return CheckResult(
            "Architecture",
            FAIL,
            f"Architecture `{architecture}` does not match required `{required}`.",
            {"architecture": architecture, "required": required},
        )
    if supported and architecture not in supported:
        return CheckResult(
            "Architecture",
            FAIL,
            f"Architecture `{architecture}` is not in supported list.",
            {"architecture": architecture, "supported": supported},
        )
    if architecture:
        return CheckResult("Architecture", PASS, f"Detected architecture `{architecture}`.", {"architecture": architecture})
    return CheckResult("Architecture", WARN, "Architecture command returned no output.")


def _memory_check(meminfo: CommandResult, config: dict[str, Any]) -> CheckResult:
    if not meminfo.ok:
        return CheckResult("Memory availability", FAIL, "Unable to read `/proc/meminfo`.", {"stderr": meminfo.stderr})

    available_kb = _parse_mem_available_kb(meminfo.stdout)
    if available_kb is None:
        return CheckResult("Memory availability", WARN, "Could not parse MemAvailable from `/proc/meminfo`.")

    available_mb = available_kb // 1024
    threshold = int(config.get("thresholds", {}).get("min_memory_available_mb", 512))
    status = PASS if available_mb >= threshold else FAIL
    notes = f"{available_mb} MB available; threshold is {threshold} MB."
    return CheckResult("Memory availability", status, notes, {"available_mb": available_mb, "threshold_mb": threshold})


def _parse_mem_available_kb(text: str) -> int | None:
    for line in text.splitlines():
        if line.startswith("MemAvailable:"):
            parts = line.split()
            if len(parts) >= 2 and parts[1].isdigit():
                return int(parts[1])
    return None


def _disk_check(df_root: CommandResult, config: dict[str, Any]) -> CheckResult:
    if not df_root.ok:
        return CheckResult("Disk space", FAIL, "Unable to collect root filesystem disk usage.", {"stderr": df_root.stderr})

    free_percent = _parse_df_free_percent(df_root.stdout)
    if free_percent is None:
        return CheckResult("Disk space", WARN, "Could not parse `df -P /` output.")

    threshold = int(config.get("thresholds", {}).get("min_disk_free_percent", 15))
    status = PASS if free_percent >= threshold else FAIL
    notes = f"{free_percent}% free on root filesystem; threshold is {threshold}%."
    return CheckResult("Disk space", status, notes, {"free_percent": free_percent, "threshold_percent": threshold})


def _parse_df_free_percent(text: str) -> int | None:
    lines = [line for line in text.splitlines() if line.strip()]
    if len(lines) < 2:
        return None
    fields = lines[-1].split()
    if len(fields) < 5:
        return None
    used_field = fields[4]
    if not used_field.endswith("%"):
        return None
    try:
        used_percent = int(used_field[:-1])
    except ValueError:
        return None
    return max(0, 100 - used_percent)


def _network_route_check(route: CommandResult) -> CheckResult:
    if not route.ok:
        return CheckResult("Network route", FAIL, "Unable to collect network routes.", {"stderr": route.stderr})
    if "default" in route.stdout:
        return CheckResult("Network route", PASS, "Default network route is present.")
    return CheckResult("Network route", FAIL, "No default network route was found.")


def _dns_check(dns: CommandResult) -> CheckResult:
    if dns.ok and dns.stdout.strip():
        return CheckResult("DNS resolution", PASS, "example.com resolved successfully.")
    return CheckResult("DNS resolution", FAIL, "DNS lookup for example.com failed.", {"stderr": dns.stderr})


def _service_checks(config: dict[str, Any], runner: CommandRunner, artifacts_dir: Path) -> list[CheckResult]:
    services = config.get("services") or []
    if not services:
        return [CheckResult("Service status", SKIP, "No services configured for validation.")]

    checks: list[CheckResult] = []
    for service in services:
        safe_name = str(service).replace("/", "_")
        result = _run_artifact(
            runner,
            artifacts_dir,
            f"service-{safe_name}.txt",
            ["systemctl", "is-active", str(service)],
            timeout=10,
        )
        if result.ok and result.stdout.strip() == "active":
            checks.append(CheckResult(f"Service `{service}`", PASS, "Service is active."))
        else:
            checks.append(
                CheckResult(
                    f"Service `{service}`",
                    FAIL,
                    "Service is not active or could not be queried.",
                    {"stdout": result.stdout.strip(), "stderr": result.stderr.strip(), "returncode": result.returncode},
                )
            )
    return checks


def _dmesg_check(dmesg: CommandResult, config: dict[str, Any]) -> CheckResult:
    if not dmesg.ok:
        return CheckResult(
            "Kernel log scan",
            WARN,
            "Unable to read dmesg output. This can require elevated permissions on some systems.",
            {"stderr": dmesg.stderr, "returncode": dmesg.returncode},
        )

    patterns = config.get("log_patterns") or DEFAULT_LINUX_PATTERNS
    findings = scan_log_patterns(dmesg.stdout, patterns)
    status = status_from_findings(findings)
    if not findings:
        notes = "No configured kernel log patterns were found."
    else:
        notes = f"{len(findings)} configured kernel log pattern(s) found."
    return CheckResult("Kernel log scan", status, notes, findings=findings)


def _feature_enabled(config: dict[str, Any], name: str) -> bool:
    checks = config.get("checks") if isinstance(config.get("checks"), dict) else {}
    return bool(checks.get(name, False))


def _usb_check(config: dict[str, Any], runner: CommandRunner, artifacts_dir: Path) -> CheckResult:
    result = _run_artifact(runner, artifacts_dir, "usb-devices.txt", ["lsusb"], timeout=15)
    if result.returncode == 127:
        return CheckResult("USB device detection", WARN, "`lsusb` was not found. Install usbutils to enable USB validation.")
    if not result.ok:
        return CheckResult("USB device detection", WARN, "Unable to enumerate USB devices.", {"stderr": result.stderr})

    output = result.stdout.strip()
    usb_config = config.get("usb") if isinstance(config.get("usb"), dict) else {}
    expected_devices = [str(item) for item in usb_config.get("expected_devices", [])]
    missing = [pattern for pattern in expected_devices if pattern.casefold() not in output.casefold()]
    if missing:
        return CheckResult(
            "USB device detection",
            FAIL,
            "One or more expected USB device patterns were not found.",
            {"missing_patterns": missing},
        )
    if output:
        device_count = len([line for line in output.splitlines() if line.strip()])
        return CheckResult("USB device detection", PASS, f"Detected {device_count} USB device(s).", {"device_count": device_count})
    return CheckResult("USB device detection", WARN, "No USB devices were reported by `lsusb`.")


def _thermal_check(config: dict[str, Any], runner: CommandRunner, artifacts_dir: Path) -> CheckResult:
    zone_list = runner.run(["find", "/sys/class/thermal", "-maxdepth", "2", "-type", "f", "-name", "temp", "-print"], timeout=15)
    zone_paths = [line.strip() for line in zone_list.stdout.splitlines() if line.strip()]
    artifact_path = artifacts_dir / "thermal-zones.txt"
    lines = []
    temperatures: list[float] = []

    for zone_path in zone_paths:
        value = runner.run(["cat", zone_path], timeout=10)
        raw = value.stdout.strip()
        lines.append(f"{zone_path}: {raw}")
        parsed = _parse_temperature_c(raw)
        if parsed is not None:
            temperatures.append(parsed)

    if zone_list.stderr:
        lines.append(f"[stderr]\n{zone_list.stderr}")
    artifact_path.write_text("\n".join(lines) + ("\n" if lines else ""), encoding="utf-8")
    artifact = ArtifactRef("thermal_zones", str(artifact_path), "Linux thermal zone readings")

    if zone_list.returncode == 127:
        return CheckResult("Temperature", WARN, "`find` was not found; unable to inspect Linux thermal zones.", artifacts=[artifact])
    if not zone_list.ok:
        return CheckResult("Temperature", WARN, "Unable to enumerate Linux thermal zones.", {"stderr": zone_list.stderr}, [artifact])
    if not zone_paths:
        return CheckResult("Temperature", WARN, "No Linux thermal zone temperature files were found.", artifacts=[artifact])
    if not temperatures:
        return CheckResult("Temperature", WARN, "Thermal zones were found, but no temperatures could be parsed.", artifacts=[artifact])

    max_temperature = max(temperatures)
    threshold = float(config.get("thresholds", {}).get("max_temperature_c", 85))
    status = PASS if max_temperature <= threshold else FAIL
    notes = f"Maximum reported temperature is {max_temperature:.1f} C; threshold is {threshold:.1f} C."
    return CheckResult(
        "Temperature",
        status,
        notes,
        {"max_temperature_c": max_temperature, "threshold_c": threshold, "readings_c": temperatures},
        [artifact],
    )


def _parse_temperature_c(raw: str) -> float | None:
    try:
        value = float(raw)
    except ValueError:
        return None
    if value > 1000:
        value = value / 1000
    return value


def _is_raspberry_pi_target(config: dict[str, Any]) -> bool:
    target = config.get("target") if isinstance(config.get("target"), dict) else {}
    return str(target.get("type") or "").replace("-", "_") == "raspberry_pi"


def _raspberry_pi_model_check(runner: CommandRunner, artifacts_dir: Path) -> CheckResult:
    result = _run_artifact(runner, artifacts_dir, "raspberry-pi-model.txt", ["cat", "/proc/device-tree/model"], timeout=10)
    model = result.stdout.replace("\x00", "").strip()
    if result.ok and "raspberry pi" in model.casefold():
        return CheckResult("Raspberry Pi model", PASS, f"Detected `{model}`.", {"model": model})
    if result.ok and model:
        return CheckResult("Raspberry Pi model", FAIL, "Target does not report a Raspberry Pi model.", {"model": model})
    return CheckResult("Raspberry Pi model", WARN, "Unable to read Raspberry Pi model metadata.", {"stderr": result.stderr})


def _raspberry_pi_throttling_check(runner: CommandRunner, artifacts_dir: Path) -> CheckResult:
    result = _run_artifact(runner, artifacts_dir, "raspberry-pi-throttled.txt", ["vcgencmd", "get_throttled"], timeout=10)
    output = result.stdout.strip()
    if result.returncode == 127:
        return CheckResult("Raspberry Pi throttling", WARN, "`vcgencmd` was not found on the target.")
    if not result.ok:
        return CheckResult("Raspberry Pi throttling", WARN, "Unable to query Raspberry Pi throttling state.", {"stderr": result.stderr})
    if output.endswith("0x0"):
        return CheckResult("Raspberry Pi throttling", PASS, "No current or historical throttling flags were reported.", {"raw": output})
    return CheckResult("Raspberry Pi throttling", FAIL, "Raspberry Pi throttling flags were reported.", {"raw": output})
