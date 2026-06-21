from __future__ import annotations

import json
from pathlib import Path

from validator.command import CommandRunner
from validator.models import FAIL, PASS, WARN, ArtifactRef, CheckResult


def run_cpp_diagnostic(
    project_root: Path,
    artifacts_dir: Path,
    runner: CommandRunner,
) -> CheckResult:
    binary = project_root / "cpp_diag" / "build" / "cpp_diag"
    if not binary.exists():
        return CheckResult(
            name="C++ diagnostic",
            status=WARN,
            notes="C++ diagnostic binary was not found. Build it with `cmake -S cpp_diag -B cpp_diag/build && cmake --build cpp_diag/build`.",
            details={"expected_binary": str(binary)},
        )

    result = runner.run([str(binary)], timeout=10)
    stdout_path = artifacts_dir / "cpp_diag_stdout.json"
    stderr_path = artifacts_dir / "cpp_diag_stderr.txt"
    stdout_path.write_text(result.stdout, encoding="utf-8")
    stderr_path.write_text(result.stderr, encoding="utf-8")

    artifacts = [
        ArtifactRef("cpp_diag_stdout", str(stdout_path), "Raw C++ diagnostic stdout"),
        ArtifactRef("cpp_diag_stderr", str(stderr_path), "Raw C++ diagnostic stderr"),
    ]

    try:
        payload = json.loads(result.stdout)
    except json.JSONDecodeError as exc:
        return CheckResult(
            name="C++ diagnostic",
            status=FAIL,
            notes=f"C++ diagnostic did not emit parseable JSON: {exc}",
            details={"returncode": result.returncode},
            artifacts=artifacts,
        )

    diagnostic_status = str(payload.get("diagnostic_status", "")).lower()
    if result.ok and diagnostic_status == "pass":
        status = PASS
        notes = "C++ diagnostic completed successfully."
    else:
        status = FAIL
        notes = "C++ diagnostic reported a failure."

    return CheckResult(
        name="C++ diagnostic",
        status=status,
        notes=notes,
        details={"returncode": result.returncode, "diagnostic": payload},
        artifacts=artifacts,
    )

