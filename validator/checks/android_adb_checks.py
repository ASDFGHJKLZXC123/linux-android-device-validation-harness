from __future__ import annotations

from pathlib import Path
from typing import Any

from validator.command import CommandResult, CommandRunner
from validator.checks.log_parsers import DEFAULT_ANDROID_PATTERNS, scan_log_patterns, status_from_findings
from validator.models import FAIL, PASS, SKIP, WARN, CheckResult


GETPROP_KEYS = {
    "android_version": "ro.build.version.release",
    "sdk_version": "ro.build.version.sdk",
    "device_model": "ro.product.model",
    "manufacturer": "ro.product.manufacturer",
    "abi": "ro.product.cpu.abi",
}


def run_android_checks(
    config: dict[str, Any],
    artifacts_dir: Path,
    runner: CommandRunner,
) -> tuple[list[CheckResult], dict[str, Any]]:
    checks: list[CheckResult] = []
    metadata: dict[str, Any] = {}

    adb_config = config.get("adb", {})
    serial = str(adb_config.get("serial", "") or "").strip()

    devices = _run_artifact(runner, artifacts_dir, "adb-devices.txt", ["adb", "devices"], timeout=15)
    connected = _parse_adb_devices(devices.stdout)
    device_check = _device_check(devices, connected, serial)
    checks.append(device_check)
    if device_check.status == FAIL:
        return checks, metadata

    getprop_lines: list[str] = []
    getprop_failures: list[str] = []
    for metadata_key, prop_key in GETPROP_KEYS.items():
        result = runner.run(_adb_command(serial, ["shell", "getprop", prop_key]), timeout=15)
        value = result.stdout.strip()
        metadata[metadata_key] = value
        getprop_lines.append(f"{prop_key}={value}")
        if not result.ok or not value:
            getprop_failures.append(prop_key)
    (artifacts_dir / "getprop.txt").write_text("\n".join(getprop_lines) + "\n", encoding="utf-8")

    if getprop_failures:
        checks.append(
            CheckResult(
                "Android metadata",
                WARN,
                "Some Android getprop values were missing.",
                {"missing_properties": getprop_failures, "metadata": metadata},
            )
        )
    else:
        checks.append(CheckResult("Android metadata", PASS, "Android build properties were collected.", metadata.copy()))

    storage = _run_artifact(runner, artifacts_dir, "android-df.txt", _adb_command(serial, ["shell", "df", "-h"]), timeout=20)
    checks.append(_storage_check(storage))

    settings = runner.run(_adb_command(serial, ["shell", "am", "start", "-a", "android.settings.SETTINGS"]), timeout=20)
    home = runner.run(_adb_command(serial, ["shell", "input", "keyevent", "KEYCODE_HOME"]), timeout=20)
    (artifacts_dir / "settings-smoke.txt").write_text(
        f"$ {' '.join(settings.command)}\n{settings.stdout}\n{settings.stderr}\n"
        f"$ {' '.join(home.command)}\n{home.stdout}\n{home.stderr}\n",
        encoding="utf-8",
    )
    checks.append(_smoke_check(settings, home))
    checks.append(_apk_smoke_check(config, serial, runner, artifacts_dir))

    logcat = _run_artifact(runner, artifacts_dir, "logcat.txt", _adb_command(serial, ["logcat", "-d"]), timeout=30)
    checks.append(_logcat_check(logcat, config))

    return checks, metadata


def _adb_command(serial: str, args: list[str]) -> list[str]:
    if serial:
        return ["adb", "-s", serial, *args]
    return ["adb", *args]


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


def _parse_adb_devices(output: str) -> list[str]:
    devices: list[str] = []
    for line in output.splitlines():
        stripped = line.strip()
        if not stripped or stripped.startswith("List of devices"):
            continue
        parts = stripped.split()
        if len(parts) >= 2 and parts[1] == "device":
            devices.append(parts[0])
    return devices


def _device_check(devices_result: CommandResult, connected: list[str], serial: str) -> CheckResult:
    if devices_result.returncode == 127:
        return CheckResult("ADB device detection", FAIL, "adb was not found on PATH.", {"stderr": devices_result.stderr})
    if not devices_result.ok:
        return CheckResult("ADB device detection", FAIL, "Unable to query adb devices.", {"stderr": devices_result.stderr})
    if serial and serial not in connected:
        return CheckResult(
            "ADB device detection",
            FAIL,
            f"Configured device `{serial}` was not connected.",
            {"connected_devices": connected},
        )
    if not serial and len(connected) > 1:
        return CheckResult(
            "ADB device detection",
            FAIL,
            "Multiple adb devices were detected. Set `adb.serial` in the config to choose one.",
            {"connected_devices": connected},
        )
    if connected:
        return CheckResult("ADB device detection", PASS, f"Detected {len(connected)} connected adb device(s).", {"devices": connected})
    return CheckResult("ADB device detection", FAIL, "No connected adb devices were detected.")


def _storage_check(storage: CommandResult) -> CheckResult:
    if storage.ok and storage.stdout.strip():
        return CheckResult("Android storage", PASS, "Android storage information was collected.")
    return CheckResult("Android storage", FAIL, "Unable to collect Android storage information.", {"stderr": storage.stderr})


def _smoke_check(settings: CommandResult, home: CommandResult) -> CheckResult:
    if settings.ok and home.ok:
        return CheckResult("Android settings smoke test", PASS, "Settings launched and HOME keyevent completed.")
    return CheckResult(
        "Android settings smoke test",
        FAIL,
        "Settings launch or HOME keyevent failed.",
        {
            "settings_returncode": settings.returncode,
            "settings_stderr": settings.stderr,
            "home_returncode": home.returncode,
            "home_stderr": home.stderr,
        },
    )


def _apk_smoke_check(config: dict[str, Any], serial: str, runner: CommandRunner, artifacts_dir: Path) -> CheckResult:
    apk_config = config.get("apk") if isinstance(config.get("apk"), dict) else {}
    apk_path = str(apk_config.get("path") or "").strip()
    if not apk_path:
        return CheckResult("APK install and launch", SKIP, "No APK path configured.")

    install = _run_artifact(runner, artifacts_dir, "apk-install.txt", _adb_command(serial, ["install", "-r", apk_path]), timeout=120)
    if not install.ok:
        return CheckResult(
            "APK install and launch",
            FAIL,
            "APK install failed.",
            {"returncode": install.returncode, "stdout": install.stdout.strip(), "stderr": install.stderr.strip()},
        )

    package = str(apk_config.get("package") or "").strip()
    if not package:
        return CheckResult("APK install and launch", WARN, "APK installed, but no package was configured for launch.")

    activity = str(apk_config.get("activity") or "").strip()
    if activity:
        launch_args = ["shell", "am", "start", "-n", f"{package}/{activity}"]
    else:
        launch_args = ["shell", "monkey", "-p", package, "-c", "android.intent.category.LAUNCHER", "1"]
    launch = _run_artifact(runner, artifacts_dir, "apk-launch.txt", _adb_command(serial, launch_args), timeout=30)
    home = runner.run(_adb_command(serial, ["shell", "input", "keyevent", "KEYCODE_HOME"]), timeout=20)
    if launch.ok and home.ok:
        return CheckResult("APK install and launch", PASS, "APK installed and launch smoke test completed.")
    return CheckResult(
        "APK install and launch",
        FAIL,
        "APK launch smoke test failed.",
        {
            "launch_returncode": launch.returncode,
            "launch_stdout": launch.stdout.strip(),
            "launch_stderr": launch.stderr.strip(),
            "home_returncode": home.returncode,
            "home_stderr": home.stderr.strip(),
        },
    )


def _logcat_check(logcat: CommandResult, config: dict[str, Any]) -> CheckResult:
    if not logcat.ok:
        return CheckResult("Logcat scan", WARN, "Unable to capture logcat output.", {"stderr": logcat.stderr})

    patterns = config.get("logcat_patterns") or DEFAULT_ANDROID_PATTERNS
    findings = scan_log_patterns(logcat.stdout, patterns)
    status = status_from_findings(findings)
    if not findings:
        notes = "No configured Android logcat failure patterns were found."
    else:
        notes = f"{len(findings)} configured Android logcat pattern(s) found."
    return CheckResult("Logcat scan", status, notes, findings=findings)
