from __future__ import annotations

from collections.abc import Callable
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

try:
    import yaml
except ModuleNotFoundError:  # pragma: no cover - exercised only without dependency installed
    yaml = None

from validator.checks.android_adb_checks import run_android_checks
from validator.checks.cpp_diag_check import run_cpp_diagnostic
from validator.checks.linux_checks import run_linux_checks
from validator.checks.qemu_checks import run_qemu_host_checks
from validator.checks.windows_checks import run_windows_checks
from validator.command import CommandRunner, SshCommandRunner
from validator.models import ArtifactRef, ValidationReport
from validator.reports.dashboard import write_dashboard
from validator.reports.html_report import write_html_report
from validator.reports.json_report import write_json_report
from validator.reports.markdown_report import write_markdown_report


PROJECT_ROOT = Path(__file__).resolve().parents[1]


def load_config(path: str | Path) -> dict[str, Any]:
    if yaml is None:
        raise RuntimeError("PyYAML is required to load config files. Install with `pip install pyyaml`.")
    config_path = Path(path)
    with config_path.open("r", encoding="utf-8") as handle:
        loaded = yaml.safe_load(handle) or {}
    if not isinstance(loaded, dict):
        raise ValueError(f"Config file must contain a YAML mapping: {config_path}")
    return loaded


def run_linux(config_path: str | Path, out_dir: str | Path) -> ValidationReport:
    config = load_config(config_path)
    return _run_target("linux", config, out_dir, CommandRunner(), "linux")


def run_linux_ssh(config_path: str | Path, out_dir: str | Path) -> ValidationReport:
    config = load_config(config_path)
    return _run_target("linux-ssh", config, out_dir, SshCommandRunner.from_config(config), "linux")


def run_qemu_arm64(config_path: str | Path, out_dir: str | Path) -> ValidationReport:
    config = load_config(config_path)
    return _run_target(
        "qemu-arm64",
        config,
        out_dir,
        SshCommandRunner.from_config(config),
        "linux",
        pre_checks=lambda artifacts_dir: run_qemu_host_checks(config, artifacts_dir, CommandRunner()),
    )


def run_raspberry_pi(config_path: str | Path, out_dir: str | Path) -> ValidationReport:
    config = load_config(config_path)
    return _run_target("raspberry-pi", config, out_dir, SshCommandRunner.from_config(config), "linux")


def run_android(config_path: str | Path, out_dir: str | Path) -> ValidationReport:
    config = load_config(config_path)
    return _run_target("android", config, out_dir, CommandRunner(), "android")


def run_windows(config_path: str | Path, out_dir: str | Path) -> ValidationReport:
    config = load_config(config_path)
    return _run_target("windows", config, out_dir, CommandRunner(), "windows")


def run_all(out_dir: str | Path) -> list[ValidationReport]:
    root = Path(out_dir)
    reports = [
        run_linux(PROJECT_ROOT / "configs" / "linux_local.yaml", root / "linux-run"),
        run_android(PROJECT_ROOT / "configs" / "android_emulator.yaml", root / "android-run"),
    ]
    write_dashboard(root)
    return reports


def _run_target(
    target_type: str,
    config: dict[str, Any],
    out_dir: str | Path,
    runner: CommandRunner,
    check_family: str,
    pre_checks: Callable[[Path], list[Any]] | None = None,
) -> ValidationReport:
    output_dir = Path(out_dir)
    artifacts_dir = output_dir / "artifacts"
    artifacts_dir.mkdir(parents=True, exist_ok=True)

    started_at = _now()
    configured_target = config.get("target", {})
    target_name = str(configured_target.get("name") or target_type)

    checks = pre_checks(artifacts_dir) if pre_checks else []
    if check_family == "linux":
        target_checks, metadata = run_linux_checks(config, artifacts_dir, runner)
        checks.extend(target_checks)
        if target_type == "linux" and _cpp_diag_enabled(config):
            checks.append(run_cpp_diagnostic(PROJECT_ROOT, artifacts_dir, runner))
    elif check_family == "android":
        target_checks, metadata = run_android_checks(config, artifacts_dir, runner)
        checks.extend(target_checks)
    elif check_family == "windows":
        target_checks, metadata = run_windows_checks(config, artifacts_dir, runner)
        checks.extend(target_checks)
    else:
        raise ValueError(f"Unsupported check family: {check_family}")

    if isinstance(config.get("ssh"), dict):
        metadata["connection"] = "ssh"

    report = ValidationReport(
        target_type=target_type,
        target_name=target_name,
        started_at=started_at,
        completed_at=_now(),
        metadata=metadata,
        checks=checks,
        artifacts=_collect_artifacts(artifacts_dir, checks),
    )
    write_json_report(report, output_dir)
    write_markdown_report(report, output_dir)
    write_html_report(report, output_dir)
    write_dashboard(_dashboard_root(output_dir))
    return report


def _collect_artifacts(artifacts_dir: Path, checks: list[Any]) -> list[ArtifactRef]:
    artifacts: dict[str, ArtifactRef] = {}
    for path in sorted(artifacts_dir.glob("*")):
        artifacts[str(path.resolve())] = ArtifactRef(path.stem, str(path), "Captured validation artifact")
    for check in checks:
        for artifact in getattr(check, "artifacts", []):
            artifacts[str(Path(artifact.path).resolve())] = artifact
    return list(artifacts.values())


def _now() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat()


def _cpp_diag_enabled(config: dict[str, Any]) -> bool:
    cpp_config = config.get("cpp_diag")
    if isinstance(cpp_config, dict):
        return bool(cpp_config.get("enabled", True))
    return True


def _dashboard_root(output_dir: Path) -> Path:
    if output_dir.name.endswith("-run"):
        return output_dir.parent
    return output_dir
