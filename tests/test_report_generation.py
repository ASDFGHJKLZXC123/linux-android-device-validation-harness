import json

from validator.models import PASS, ArtifactRef, CheckResult, ValidationReport
from validator.reports.dashboard import write_dashboard
from validator.reports.html_report import render_html_report, write_html_report
from validator.reports.json_report import write_json_report
from validator.reports.markdown_report import render_markdown_report, write_markdown_report


def test_report_summary_and_markdown_rendering(tmp_path):
    report = ValidationReport(
        target_type="linux",
        target_name="ubuntu-vm",
        started_at="2026-01-01T00:00:00+00:00",
        completed_at="2026-01-01T00:00:01+00:00",
        metadata={"architecture": "aarch64"},
        checks=[CheckResult("Architecture", PASS, "Detected architecture `aarch64`.")],
        artifacts=[ArtifactRef("uname", "artifacts/uname.txt")],
    )

    markdown = render_markdown_report(report)
    html = render_html_report(report)

    assert "Overall status: PASS" in markdown
    assert "| Architecture | PASS |" in markdown
    assert "Device Validation Report" in html
    assert "status-pass" in html

    json_path = write_json_report(report, tmp_path)
    markdown_path = write_markdown_report(report, tmp_path)
    html_path = write_html_report(report, tmp_path)
    dashboard_path = write_dashboard(tmp_path)

    assert json.loads(json_path.read_text(encoding="utf-8"))["summary"]["pass_count"] == 1
    assert markdown_path.read_text(encoding="utf-8").startswith("# Device Validation Report")
    assert html_path.read_text(encoding="utf-8").startswith("<!doctype html>")
    assert "ubuntu-vm" in dashboard_path.read_text(encoding="utf-8")
