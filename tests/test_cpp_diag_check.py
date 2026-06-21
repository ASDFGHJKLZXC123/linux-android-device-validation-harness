from pathlib import Path

from validator.checks.cpp_diag_check import run_cpp_diagnostic
from validator.command import CommandResult
from validator.models import FAIL, PASS, WARN


class FakeRunner:
    def __init__(self, result):
        self.result = result

    def run(self, command, timeout=30):
        return self.result


def _touch_binary(project_root: Path):
    binary = project_root / "cpp_diag" / "build" / "cpp_diag"
    binary.parent.mkdir(parents=True)
    binary.write_text("#!/bin/sh\n", encoding="utf-8")
    return binary


def test_cpp_diag_warns_when_binary_is_missing(tmp_path):
    result = run_cpp_diagnostic(tmp_path, tmp_path, FakeRunner(None))

    assert result.status == WARN


def test_cpp_diag_fails_on_invalid_json(tmp_path):
    _touch_binary(tmp_path)
    command_result = CommandResult(["cpp_diag"], 0, "not-json", "", 0.01)

    result = run_cpp_diagnostic(tmp_path, tmp_path, FakeRunner(command_result))

    assert result.status == FAIL


def test_cpp_diag_fails_when_diagnostic_status_fails(tmp_path):
    _touch_binary(tmp_path)
    command_result = CommandResult(
        ["cpp_diag"],
        1,
        '{"cpu_count":1,"page_size":4096,"memory_total_kb":1024,"temp_dir":"/tmp","write_test":{"status":"fail"},"diagnostic_status":"fail"}',
        "",
        0.01,
    )

    result = run_cpp_diagnostic(tmp_path, tmp_path, FakeRunner(command_result))

    assert result.status == FAIL


def test_cpp_diag_passes_on_successful_json_payload(tmp_path):
    _touch_binary(tmp_path)
    command_result = CommandResult(
        ["cpp_diag"],
        0,
        '{"cpu_count":1,"page_size":4096,"memory_total_kb":1024,"temp_dir":"/tmp","write_test":{"status":"pass"},"diagnostic_status":"pass"}',
        "",
        0.01,
    )

    result = run_cpp_diagnostic(tmp_path, tmp_path, FakeRunner(command_result))

    assert result.status == PASS
