from __future__ import annotations

from pathlib import Path
from typing import Any

from validator.command import CommandRunner
from validator.models import FAIL, PASS, WARN, CheckResult


def run_qemu_host_checks(config: dict[str, Any], artifacts_dir: Path, runner: CommandRunner) -> list[CheckResult]:
    qemu_config = config.get("qemu") if isinstance(config.get("qemu"), dict) else {}
    binary = str(qemu_config.get("binary") or "qemu-system-aarch64")
    required = bool(qemu_config.get("require_binary", True))

    result = runner.run([binary, "--version"], timeout=15)
    output = result.stdout
    if result.stderr:
        output = f"{output}\n[stderr]\n{result.stderr}".strip()
    (artifacts_dir / "qemu-version.txt").write_text(output, encoding="utf-8")

    if result.ok:
        first_line = result.stdout.splitlines()[0] if result.stdout.splitlines() else binary
        return [CheckResult("QEMU ARM64 binary", PASS, f"Detected `{first_line}`.", {"binary": binary})]

    status = FAIL if required else WARN
    return [
        CheckResult(
            "QEMU ARM64 binary",
            status,
            f"`{binary}` was not available on the host. Validate against an already-running ARM64 guest or install QEMU.",
            {"binary": binary, "stderr": result.stderr, "returncode": result.returncode},
        )
    ]
