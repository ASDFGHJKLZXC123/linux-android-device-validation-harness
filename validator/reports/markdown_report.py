from __future__ import annotations

from pathlib import Path
from typing import Any

from validator.models import ValidationReport


def write_markdown_report(report: ValidationReport, out_dir: Path) -> Path:
    path = out_dir / "report.md"
    path.write_text(render_markdown_report(report), encoding="utf-8")
    return path


def render_markdown_report(report: ValidationReport) -> str:
    summary = report.summary()
    lines = [
        f"# Device Validation Report: {report.target_name}",
        "",
        "## Summary",
        "",
        f"- Target: {report.target_name}",
        f"- Target type: {report.target_type}",
        f"- Overall status: {summary['overall_status']}",
        f"- Checks passed: {summary['pass_count']}",
        f"- Warnings: {summary['warning_count']}",
        f"- Failures: {summary['failure_count']}",
        f"- Skipped: {summary['skip_count']}",
        f"- Started: {report.started_at}",
        f"- Completed: {report.completed_at}",
        "",
    ]

    if report.metadata:
        lines.extend(["## Metadata", ""])
        for key, value in report.metadata.items():
            lines.append(f"- {key}: {_format_value(value)}")
        lines.append("")

    lines.extend(
        [
            "## Findings",
            "",
            "| Check | Status | Notes |",
            "|---|---|---|",
        ]
    )
    for check in report.checks:
        lines.append(f"| {_cell(check.name)} | {_cell(check.status)} | {_cell(check.notes)} |")
    lines.append("")

    log_findings = [finding for check in report.checks for finding in check.findings]
    if log_findings:
        lines.extend(
            [
                "## Log Excerpts",
                "",
                "| Severity | Pattern | Line | Excerpt |",
                "|---|---|---:|---|",
            ]
        )
        for finding in log_findings:
            lines.append(
                f"| {_cell(finding.severity)} | {_cell(finding.pattern)} | {finding.line_number} | {_cell(finding.line[:180])} |"
            )
        lines.append("")

    artifacts = report.artifacts
    if artifacts:
        lines.extend(["## Artifacts", ""])
        for artifact in artifacts:
            description = f" - {artifact.description}" if artifact.description else ""
            lines.append(f"- `{artifact.name}`: `{artifact.path}`{description}")
        lines.append("")

    return "\n".join(lines)


def _cell(value: Any) -> str:
    return str(value).replace("|", "\\|").replace("\n", " ").strip()


def _format_value(value: Any) -> str:
    if isinstance(value, dict):
        if "PRETTY_NAME" in value:
            return str(value["PRETTY_NAME"])
        return ", ".join(f"{key}={val}" for key, val in value.items())
    return str(value)

