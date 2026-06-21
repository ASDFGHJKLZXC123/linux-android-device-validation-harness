from pathlib import Path

from validator.checks.windows_checks import run_windows_checks
from validator.command import CommandResult
from validator.models import FAIL, PASS


class FakeRunner:
    def __init__(self, responses):
        self.responses = responses

    def run(self, command, timeout=30):
        key = tuple(command)
        stdout, returncode = self.responses.get(key, ("", 0))
        return CommandResult(list(command), returncode, stdout, "" if returncode == 0 else "failed", 0.01)


def ps(command):
    return ("powershell", "-NoProfile", "-NonInteractive", "-Command", command)


def test_windows_checks_pass_basic_health_checks(tmp_path):
    disk_command = (
        "$disk = Get-CimInstance Win32_LogicalDisk -Filter \"DeviceID='C:'\"; "
        "if (-not $disk) { exit 2 }; "
        "[pscustomobject]@{FreePercent=[math]::Round(($disk.FreeSpace/$disk.Size)*100,2);"
        "FreeGB=[math]::Round($disk.FreeSpace/1GB,2)} | ConvertTo-Json -Compress"
    )
    usb_command = (
        "Get-PnpDevice -PresentOnly | Where-Object { $_.InstanceId -like 'USB*' } | "
        "Select-Object -ExpandProperty FriendlyName"
    )
    runner = FakeRunner(
        {
            ps("$PSVersionTable.PSVersion.ToString()"): ("5.1\n", 0),
            ps("(Get-CimInstance Win32_OperatingSystem).Caption"): ("Microsoft Windows 11 Pro\n", 0),
            ps("(Get-CimInstance Win32_OperatingSystem).OSArchitecture"): ("64-bit\n", 0),
            ps("(Get-CimInstance Win32_OperatingSystem).LastBootUpTime"): ("2026-01-01T00:00:00\n", 0),
            ps(disk_command): ('{"FreePercent":44.5,"FreeGB":100.0}\n', 0),
            ps("Test-NetConnection example.com -Port 443 -InformationLevel Quiet"): ("True\n", 0),
            ps(usb_command): ("USB Composite Device\n", 0),
        }
    )

    checks, metadata = run_windows_checks(
        {
            "thresholds": {"min_disk_free_percent": 15},
            "checks": {"usb": True},
            "usb": {"expected_devices": ["Composite"]},
            "services": [],
        },
        Path(tmp_path),
        runner,
    )

    by_name = {check.name: check for check in checks}
    assert metadata["architecture"] == "64-bit"
    assert by_name["PowerShell availability"].status == PASS
    assert by_name["Windows disk space"].status == PASS
    assert by_name["Windows network"].status == PASS
    assert by_name["Windows USB device detection"].status == PASS


def test_windows_checks_fail_when_powershell_missing(tmp_path):
    runner = FakeRunner({ps("$PSVersionTable.PSVersion.ToString()"): ("", 127)})

    checks, metadata = run_windows_checks({}, Path(tmp_path), runner)

    assert metadata == {}
    assert checks[0].status == FAIL
