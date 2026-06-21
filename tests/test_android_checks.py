from pathlib import Path

from validator.checks.android_adb_checks import _parse_adb_devices, run_android_checks
from validator.command import CommandResult
from validator.models import FAIL, PASS


class FakeRunner:
    def __init__(self, responses):
        self.responses = responses

    def run(self, command, timeout=30):
        key = tuple(command)
        stdout, returncode = self.responses.get(key, ("", 0))
        return CommandResult(list(command), returncode, stdout, "" if returncode == 0 else "failed", 0.01)


def test_parse_adb_devices_only_returns_ready_devices():
    output = "List of devices attached\nemulator-5554\tdevice\nabc\toffline\n"

    assert _parse_adb_devices(output) == ["emulator-5554"]


def test_android_checks_collect_metadata_and_detect_logcat_failure(tmp_path):
    runner = FakeRunner(
        {
            ("adb", "devices"): ("List of devices attached\nemulator-5554\tdevice\n", 0),
            ("adb", "shell", "getprop", "ro.build.version.release"): ("15\n", 0),
            ("adb", "shell", "getprop", "ro.build.version.sdk"): ("35\n", 0),
            ("adb", "shell", "getprop", "ro.product.model"): ("Pixel\n", 0),
            ("adb", "shell", "getprop", "ro.product.manufacturer"): ("Google\n", 0),
            ("adb", "shell", "getprop", "ro.product.cpu.abi"): ("arm64-v8a\n", 0),
            ("adb", "shell", "df", "-h"): ("Filesystem Size Used Avail Use% Mounted on\n", 0),
            ("adb", "shell", "am", "start", "-a", "android.settings.SETTINGS"): ("Starting\n", 0),
            ("adb", "shell", "input", "keyevent", "KEYCODE_HOME"): ("", 0),
            ("adb", "logcat", "-d"): ("FATAL EXCEPTION: main\n", 0),
        }
    )

    checks, metadata = run_android_checks({"adb": {"serial": ""}}, Path(tmp_path), runner)
    by_name = {check.name: check for check in checks}

    assert metadata["abi"] == "arm64-v8a"
    assert by_name["ADB device detection"].status == PASS
    assert by_name["Logcat scan"].status == FAIL


def test_android_checks_fail_when_adb_is_missing(tmp_path):
    runner = FakeRunner({("adb", "devices"): ("", 127)})

    checks, metadata = run_android_checks({"adb": {"serial": ""}}, Path(tmp_path), runner)

    assert metadata == {}
    assert checks[0].status == FAIL
    assert "adb" in checks[0].notes


def test_android_checks_fail_when_multiple_devices_have_no_configured_serial(tmp_path):
    runner = FakeRunner(
        {
            ("adb", "devices"): (
                "List of devices attached\nemulator-5554\tdevice\nemulator-5556\tdevice\n",
                0,
            )
        }
    )

    checks, metadata = run_android_checks({"adb": {"serial": ""}}, Path(tmp_path), runner)

    assert metadata == {}
    assert checks[0].status == FAIL
    assert "Multiple adb devices" in checks[0].notes


def test_android_checks_install_and_launch_configured_apk(tmp_path):
    runner = FakeRunner(
        {
            ("adb", "devices"): ("List of devices attached\nemulator-5554\tdevice\n", 0),
            ("adb", "shell", "getprop", "ro.build.version.release"): ("15\n", 0),
            ("adb", "shell", "getprop", "ro.build.version.sdk"): ("35\n", 0),
            ("adb", "shell", "getprop", "ro.product.model"): ("Pixel\n", 0),
            ("adb", "shell", "getprop", "ro.product.manufacturer"): ("Google\n", 0),
            ("adb", "shell", "getprop", "ro.product.cpu.abi"): ("arm64-v8a\n", 0),
            ("adb", "shell", "df", "-h"): ("Filesystem Size Used Avail Use% Mounted on\n", 0),
            ("adb", "shell", "am", "start", "-a", "android.settings.SETTINGS"): ("Starting\n", 0),
            ("adb", "shell", "input", "keyevent", "KEYCODE_HOME"): ("", 0),
            ("adb", "install", "-r", "app-debug.apk"): ("Success\n", 0),
            (
                "adb",
                "shell",
                "monkey",
                "-p",
                "com.example.app",
                "-c",
                "android.intent.category.LAUNCHER",
                "1",
            ): ("Events injected: 1\n", 0),
            ("adb", "logcat", "-d"): ("boot clean\n", 0),
        }
    )

    checks, _ = run_android_checks(
        {"adb": {"serial": ""}, "apk": {"path": "app-debug.apk", "package": "com.example.app"}},
        Path(tmp_path),
        runner,
    )

    by_name = {check.name: check for check in checks}
    assert by_name["APK install and launch"].status == PASS
