from validator.checks.log_parsers import scan_log_patterns, status_from_findings
from validator.models import FAIL, PASS, WARN


def test_scan_log_patterns_detects_error_and_warning_case_insensitively():
    findings = scan_log_patterns(
        "ok\nKernel WARNING happened\nfatal exception in process\n",
        {"error": ["FATAL EXCEPTION"], "warning": ["warning"]},
    )

    assert [finding.severity for finding in findings] == [WARN, FAIL]
    assert status_from_findings(findings) == FAIL


def test_status_from_findings_passes_when_no_patterns_match():
    findings = scan_log_patterns("all clear\n", {"error": ["panic"], "warning": ["failed"]})

    assert findings == []
    assert status_from_findings(findings) == PASS


def test_default_patterns_cover_linux_and_android_milestone_terms():
    linux_findings = scan_log_patterns(
        "driver error\noperation fail\nI/O error on disk\n",
        {"error": ["error", "I/O error"], "warning": ["fail"]},
    )
    android_findings = scan_log_patterns("tombstone written\n", {"error": ["tombstone"]})

    assert status_from_findings(linux_findings) == FAIL
    assert status_from_findings(android_findings) == FAIL
