from pathlib import Path

from validator.checks.linux_checks import run_linux_checks
from validator.command import CommandResult
from validator.models import FAIL, PASS


class FakeRunner:
    def __init__(self, responses):
        self.responses = responses

    def run(self, command, timeout=30):
        key = tuple(command)
        stdout, returncode = self.responses.get(key, ("", 0))
        return CommandResult(list(command), returncode, stdout, "" if returncode == 0 else "failed", 0.01)


def test_linux_checks_pass_core_resource_checks(tmp_path):
    runner = FakeRunner(
        {
            ("uname", "-m"): ("aarch64\n", 0),
            ("uname", "-a"): ("Linux test 6.0\n", 0),
            ("cat", "/proc/cpuinfo"): ("processor\t: 0\n", 0),
            ("cat", "/proc/meminfo"): ("MemAvailable:    1048576 kB\n", 0),
            ("df", "-h"): ("Filesystem Size Used Avail Use% Mounted on\n/dev/root 10G 2G 8G 20% /\n", 0),
            ("df", "-P", "/"): ("Filesystem 1024-blocks Used Available Capacity Mounted on\n/dev/root 100 20 80 20% /\n", 0),
            ("ip", "addr"): ("1: lo\n", 0),
            ("ip", "route"): ("default via 10.0.2.2 dev eth0\n", 0),
            ("getent", "hosts", "example.com"): ("93.184.216.34 example.com\n", 0),
            ("dmesg",): ("boot clean\n", 0),
        }
    )

    checks, metadata = run_linux_checks(
        {
            "target": {"name": "test", "supported_architectures": ["aarch64"]},
            "thresholds": {"min_disk_free_percent": 15, "min_memory_available_mb": 512},
            "services": [],
        },
        Path(tmp_path),
        runner,
    )

    by_name = {check.name: check for check in checks}
    assert metadata["architecture"] == "aarch64"
    assert by_name["Architecture"].status == PASS
    assert by_name["Memory availability"].status == PASS
    assert by_name["Disk space"].status == PASS
    assert by_name["DNS resolution"].status == PASS


def test_linux_checks_fail_low_resources(tmp_path):
    runner = FakeRunner(
        {
            ("uname", "-m"): ("x86_64\n", 0),
            ("uname", "-a"): ("Linux test 6.0\n", 0),
            ("cat", "/proc/cpuinfo"): ("processor\t: 0\n", 0),
            ("cat", "/proc/meminfo"): ("MemAvailable:    262144 kB\n", 0),
            ("df", "-h"): ("Filesystem Size Used Avail Use% Mounted on\n/dev/root 10G 9G 1G 90% /\n", 0),
            ("df", "-P", "/"): ("Filesystem 1024-blocks Used Available Capacity Mounted on\n/dev/root 100 90 10 90% /\n", 0),
            ("ip", "addr"): ("1: lo\n", 0),
            ("ip", "route"): ("", 0),
            ("getent", "hosts", "example.com"): ("", 2),
            ("dmesg",): ("segfault in test\n", 0),
        }
    )

    checks, _ = run_linux_checks(
        {
            "target": {"name": "test", "required_architecture": "aarch64"},
            "thresholds": {"min_disk_free_percent": 15, "min_memory_available_mb": 512},
            "services": [],
        },
        Path(tmp_path),
        runner,
    )

    by_name = {check.name: check for check in checks}
    assert by_name["Architecture"].status == FAIL
    assert by_name["Memory availability"].status == FAIL
    assert by_name["Disk space"].status == FAIL
    assert by_name["Network route"].status == FAIL
    assert by_name["DNS resolution"].status == FAIL
    assert by_name["Kernel log scan"].status == FAIL


def test_linux_checks_optional_usb_and_thermal_checks(tmp_path):
    runner = FakeRunner(
        {
            ("uname", "-m"): ("aarch64\n", 0),
            ("uname", "-a"): ("Linux test 6.0\n", 0),
            ("cat", "/etc/os-release"): ("PRETTY_NAME=\"Ubuntu\"\n", 0),
            ("cat", "/proc/cpuinfo"): ("processor\t: 0\n", 0),
            ("cat", "/proc/meminfo"): ("MemAvailable:    1048576 kB\n", 0),
            ("df", "-h"): ("Filesystem Size Used Avail Use% Mounted on\n/dev/root 10G 2G 8G 20% /\n", 0),
            ("df", "-P", "/"): ("Filesystem 1024-blocks Used Available Capacity Mounted on\n/dev/root 100 20 80 20% /\n", 0),
            ("ip", "addr"): ("1: lo\n", 0),
            ("ip", "route"): ("default via 10.0.2.2 dev eth0\n", 0),
            ("getent", "hosts", "example.com"): ("93.184.216.34 example.com\n", 0),
            ("dmesg",): ("boot clean\n", 0),
            ("lsusb",): ("Bus 001 Device 001: ID 1d6b:0002 Linux Foundation 2.0 root hub\n", 0),
            ("find", "/sys/class/thermal", "-maxdepth", "2", "-type", "f", "-name", "temp", "-print"): (
                "/sys/class/thermal/thermal_zone0/temp\n",
                0,
            ),
            ("cat", "/sys/class/thermal/thermal_zone0/temp"): ("45000\n", 0),
        }
    )

    checks, _ = run_linux_checks(
        {
            "target": {"name": "test"},
            "thresholds": {"min_disk_free_percent": 15, "min_memory_available_mb": 512, "max_temperature_c": 80},
            "checks": {"usb": True, "thermal": True},
            "usb": {"expected_devices": ["Linux Foundation"]},
            "services": [],
        },
        Path(tmp_path),
        runner,
    )

    by_name = {check.name: check for check in checks}
    assert by_name["USB device detection"].status == PASS
    assert by_name["Temperature"].status == PASS


def test_raspberry_pi_checks_detect_nonzero_throttling(tmp_path):
    runner = FakeRunner(
        {
            ("uname", "-m"): ("aarch64\n", 0),
            ("uname", "-a"): ("Linux raspberrypi 6.0\n", 0),
            ("cat", "/etc/os-release"): ("PRETTY_NAME=\"Raspberry Pi OS\"\n", 0),
            ("cat", "/proc/cpuinfo"): ("processor\t: 0\n", 0),
            ("cat", "/proc/meminfo"): ("MemAvailable:    1048576 kB\n", 0),
            ("df", "-h"): ("Filesystem Size Used Avail Use% Mounted on\n/dev/root 10G 2G 8G 20% /\n", 0),
            ("df", "-P", "/"): ("Filesystem 1024-blocks Used Available Capacity Mounted on\n/dev/root 100 20 80 20% /\n", 0),
            ("ip", "addr"): ("1: lo\n", 0),
            ("ip", "route"): ("default via 10.0.2.2 dev eth0\n", 0),
            ("getent", "hosts", "example.com"): ("93.184.216.34 example.com\n", 0),
            ("dmesg",): ("boot clean\n", 0),
            ("cat", "/proc/device-tree/model"): ("Raspberry Pi 5 Model B\x00", 0),
            ("vcgencmd", "get_throttled"): ("throttled=0x50000\n", 0),
        }
    )

    checks, _ = run_linux_checks(
        {
            "target": {"name": "pi", "type": "raspberry_pi", "supported_architectures": ["aarch64"]},
            "thresholds": {"min_disk_free_percent": 15, "min_memory_available_mb": 512},
            "services": [],
        },
        Path(tmp_path),
        runner,
    )

    by_name = {check.name: check for check in checks}
    assert by_name["Raspberry Pi model"].status == PASS
    assert by_name["Raspberry Pi throttling"].status == FAIL
