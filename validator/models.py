from __future__ import annotations

from dataclasses import asdict, dataclass, field
from typing import Any


PASS = "PASS"
WARN = "WARN"
FAIL = "FAIL"
SKIP = "SKIP"


@dataclass(frozen=True)
class ArtifactRef:
    name: str
    path: str
    description: str = ""


@dataclass(frozen=True)
class LogFinding:
    severity: str
    pattern: str
    line: str
    line_number: int


@dataclass
class CheckResult:
    name: str
    status: str
    notes: str
    details: dict[str, Any] = field(default_factory=dict)
    artifacts: list[ArtifactRef] = field(default_factory=list)
    findings: list[LogFinding] = field(default_factory=list)


@dataclass
class ValidationReport:
    target_type: str
    target_name: str
    started_at: str
    completed_at: str
    metadata: dict[str, Any] = field(default_factory=dict)
    checks: list[CheckResult] = field(default_factory=list)
    artifacts: list[ArtifactRef] = field(default_factory=list)

    def summary(self) -> dict[str, Any]:
        counts = {PASS: 0, WARN: 0, FAIL: 0, SKIP: 0}
        for check in self.checks:
            counts[check.status] = counts.get(check.status, 0) + 1

        if counts.get(FAIL, 0):
            overall = FAIL
        elif counts.get(WARN, 0):
            overall = WARN
        else:
            overall = PASS

        return {
            "overall_status": overall,
            "pass_count": counts.get(PASS, 0),
            "warning_count": counts.get(WARN, 0),
            "failure_count": counts.get(FAIL, 0),
            "skip_count": counts.get(SKIP, 0),
            "total_checks": len(self.checks),
        }

    def to_dict(self) -> dict[str, Any]:
        data = asdict(self)
        data["summary"] = self.summary()
        return data

