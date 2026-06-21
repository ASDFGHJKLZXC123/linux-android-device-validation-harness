from __future__ import annotations

from html import escape
from pathlib import Path
from typing import Any

from validator.models import ValidationReport


def write_html_report(report: ValidationReport, out_dir: Path) -> Path:
    path = out_dir / "report.html"
    path.write_text(render_html_report(report), encoding="utf-8")
    return path


def render_html_report(report: ValidationReport) -> str:
    summary = report.summary()
    status = str(summary["overall_status"]).lower()
    metadata = "\n".join(
        f"<tr><th>{escape(str(key))}</th><td>{escape(_format_value(value))}</td></tr>" for key, value in report.metadata.items()
    )
    checks = "\n".join(
        "<tr>"
        f"<td>{escape(check.name)}</td>"
        f"<td><span class=\"status status-{escape(check.status.lower())}\">{escape(check.status)}</span></td>"
        f"<td>{escape(check.notes)}</td>"
        "</tr>"
        for check in report.checks
    )
    findings = [finding for check in report.checks for finding in check.findings]
    finding_rows = "\n".join(
        "<tr>"
        f"<td>{escape(finding.severity)}</td>"
        f"<td>{escape(finding.pattern)}</td>"
        f"<td>{finding.line_number}</td>"
        f"<td><code>{escape(finding.line[:240])}</code></td>"
        "</tr>"
        for finding in findings
    )
    artifact_items = "\n".join(
        f"<li><code>{escape(artifact.name)}</code>: <code>{escape(artifact.path)}</code>"
        f"{' - ' + escape(artifact.description) if artifact.description else ''}</li>"
        for artifact in report.artifacts
    )

    return f"""<!doctype html>
<html lang="en">
<head>
  <meta charset="utf-8">
  <meta name="viewport" content="width=device-width, initial-scale=1">
  <title>Device Validation Report - {escape(report.target_name)}</title>
  <style>
    :root {{
      color-scheme: light;
      font-family: Inter, ui-sans-serif, system-ui, -apple-system, BlinkMacSystemFont, "Segoe UI", sans-serif;
      background: #f6f7f9;
      color: #17202a;
    }}
    body {{ margin: 0; }}
    main {{ max-width: 1120px; margin: 0 auto; padding: 32px 20px 48px; }}
    header {{ display: flex; flex-wrap: wrap; justify-content: space-between; gap: 16px; align-items: flex-start; margin-bottom: 24px; }}
    h1 {{ font-size: 2rem; margin: 0 0 8px; letter-spacing: 0; }}
    h2 {{ font-size: 1.1rem; margin: 28px 0 12px; letter-spacing: 0; }}
    p {{ margin: 0; color: #4e5b68; }}
    table {{ width: 100%; border-collapse: collapse; background: #fff; border: 1px solid #d9e0e7; }}
    th, td {{ padding: 10px 12px; border-bottom: 1px solid #e6ebf0; text-align: left; vertical-align: top; }}
    th {{ width: 220px; color: #405060; background: #f9fafb; }}
    code {{ font-family: "SFMono-Regular", Consolas, monospace; font-size: 0.92em; }}
    ul {{ background: #fff; border: 1px solid #d9e0e7; margin: 0; padding: 14px 18px 14px 34px; }}
    li + li {{ margin-top: 8px; }}
    .summary {{ display: grid; grid-template-columns: repeat(auto-fit, minmax(140px, 1fr)); gap: 10px; margin: 18px 0 8px; }}
    .metric {{ background: #fff; border: 1px solid #d9e0e7; padding: 12px; }}
    .metric span {{ display: block; color: #5b6875; font-size: 0.78rem; text-transform: uppercase; }}
    .metric strong {{ display: block; font-size: 1.4rem; margin-top: 4px; }}
    .status {{ display: inline-flex; min-width: 52px; justify-content: center; padding: 3px 8px; border-radius: 4px; font-weight: 700; font-size: 0.82rem; }}
    .status-pass {{ background: #dff3e6; color: #17633a; }}
    .status-warn {{ background: #fff1c7; color: #7a5300; }}
    .status-fail {{ background: #ffe1e1; color: #a42222; }}
    .status-skip {{ background: #e9edf2; color: #44515f; }}
    .overall.status-{status} {{ font-size: 1rem; }}
  </style>
</head>
<body>
  <main>
    <header>
      <div>
        <h1>{escape(report.target_name)}</h1>
        <p>{escape(report.target_type)} validation report</p>
      </div>
      <span class="overall status status-{status}">{escape(str(summary["overall_status"]))}</span>
    </header>
    <section class="summary" aria-label="Summary">
      <div class="metric"><span>Passed</span><strong>{summary["pass_count"]}</strong></div>
      <div class="metric"><span>Warnings</span><strong>{summary["warning_count"]}</strong></div>
      <div class="metric"><span>Failures</span><strong>{summary["failure_count"]}</strong></div>
      <div class="metric"><span>Skipped</span><strong>{summary["skip_count"]}</strong></div>
      <div class="metric"><span>Total</span><strong>{summary["total_checks"]}</strong></div>
    </section>
    <h2>Run</h2>
    <table>
      <tr><th>Started</th><td>{escape(report.started_at)}</td></tr>
      <tr><th>Completed</th><td>{escape(report.completed_at)}</td></tr>
    </table>
    {_section_table("Metadata", metadata) if metadata else ""}
    <h2>Checks</h2>
    <table>
      <tr><th>Check</th><th>Status</th><th>Notes</th></tr>
      {checks}
    </table>
    {_section_table("Log Excerpts", finding_rows, headings="<tr><th>Severity</th><th>Pattern</th><th>Line</th><th>Excerpt</th></tr>") if finding_rows else ""}
    {_section_list("Artifacts", artifact_items) if artifact_items else ""}
  </main>
</body>
</html>
"""


def _section_table(title: str, rows: str, headings: str = "") -> str:
    return f"""
    <h2>{escape(title)}</h2>
    <table>
      {headings}
      {rows}
    </table>"""


def _section_list(title: str, items: str) -> str:
    return f"""
    <h2>{escape(title)}</h2>
    <ul>
      {items}
    </ul>"""


def _format_value(value: Any) -> str:
    if isinstance(value, dict):
        if "PRETTY_NAME" in value:
            return str(value["PRETTY_NAME"])
        return ", ".join(f"{key}={val}" for key, val in value.items())
    if isinstance(value, list):
        return ", ".join(str(item) for item in value)
    return str(value)
