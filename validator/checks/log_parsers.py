from __future__ import annotations

from collections.abc import Mapping

from validator.models import FAIL, WARN, LogFinding


DEFAULT_LINUX_PATTERNS: dict[str, list[str]] = {
    "error": ["error", "segfault", "I/O error", "kernel panic"],
    "warning": ["warning", "fail", "failed"],
}

DEFAULT_ANDROID_PATTERNS: dict[str, list[str]] = {
    "error": ["FATAL EXCEPTION", "AndroidRuntime", "ANR in", "tombstone"],
    "warning": ["System.err", "crash"],
}


def scan_log_patterns(
    text: str,
    pattern_config: Mapping[str, list[str]] | None,
    max_findings: int = 25,
) -> list[LogFinding]:
    patterns = pattern_config or {}
    normalized_patterns: list[tuple[str, str, str]] = []
    for severity_name, configured in patterns.items():
        status = FAIL if severity_name.lower() == "error" else WARN
        for pattern in configured:
            normalized_patterns.append((status, pattern, pattern.casefold()))

    findings: list[LogFinding] = []
    for line_number, line in enumerate(text.splitlines(), start=1):
        folded_line = line.casefold()
        for status, original_pattern, folded_pattern in normalized_patterns:
            if folded_pattern in folded_line:
                findings.append(
                    LogFinding(
                        severity=status,
                        pattern=original_pattern,
                        line=line.strip(),
                        line_number=line_number,
                    )
                )
                if len(findings) >= max_findings:
                    return findings
    return findings


def status_from_findings(findings: list[LogFinding]) -> str:
    if any(finding.severity == FAIL for finding in findings):
        return FAIL
    if any(finding.severity == WARN for finding in findings):
        return WARN
    return "PASS"
