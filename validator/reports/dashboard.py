from __future__ import annotations

import json
from html import escape
from pathlib import Path
from typing import Any


def write_dashboard(reports_root: str | Path, out_path: str | Path | None = None) -> Path:
    root = Path(reports_root)
    output = Path(out_path) if out_path else root / "index.html"
    output.parent.mkdir(parents=True, exist_ok=True)
    runs = _collect_runs(root)
    output.write_text(render_dashboard(root, runs), encoding="utf-8")
    return output


def render_dashboard(reports_root: Path, runs: list[dict[str, Any]]) -> str:
    rows = "\n".join(_run_row(reports_root, run) for run in runs)
    empty = "<tr><td colspan=\"7\">No report.json files found.</td></tr>" if not rows else ""
    return f"""<!doctype html>
<html lang="en">
<head>
  <meta charset="utf-8">
  <meta name="viewport" content="width=device-width, initial-scale=1">
  <title>Validation Runs</title>
  <style>
    :root {{
      font-family: Inter, ui-sans-serif, system-ui, -apple-system, BlinkMacSystemFont, "Segoe UI", sans-serif;
      background: #f6f7f9;
      color: #17202a;
    }}
    body {{ margin: 0; }}
    main {{ max-width: 1180px; margin: 0 auto; padding: 32px 20px 48px; }}
    h1 {{ margin: 0 0 8px; font-size: 2rem; letter-spacing: 0; }}
    p {{ margin: 0 0 24px; color: #53606d; }}
    table {{ width: 100%; border-collapse: collapse; background: #fff; border: 1px solid #d9e0e7; }}
    th, td {{ padding: 10px 12px; border-bottom: 1px solid #e6ebf0; text-align: left; vertical-align: top; }}
    th {{ background: #f9fafb; color: #405060; }}
    a {{ color: #215f9a; text-decoration: none; }}
    a:hover {{ text-decoration: underline; }}
    .status {{ display: inline-flex; min-width: 52px; justify-content: center; padding: 3px 8px; border-radius: 4px; font-weight: 700; font-size: 0.82rem; }}
    .status-pass {{ background: #dff3e6; color: #17633a; }}
    .status-warn {{ background: #fff1c7; color: #7a5300; }}
    .status-fail {{ background: #ffe1e1; color: #a42222; }}
    .status-skip {{ background: #e9edf2; color: #44515f; }}
  </style>
</head>
<body>
  <main>
    <h1>Validation Runs</h1>
    <p>Reports under {escape(str(reports_root))}</p>
    <table>
      <tr>
        <th>Target</th>
        <th>Type</th>
        <th>Status</th>
        <th>Passed</th>
        <th>Warnings</th>
        <th>Failures</th>
        <th>Links</th>
      </tr>
      {rows or empty}
    </table>
  </main>
</body>
</html>
"""


def _collect_runs(root: Path) -> list[dict[str, Any]]:
    runs: list[dict[str, Any]] = []
    for path in sorted(root.rglob("report.json")):
        try:
            payload = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            continue
        if isinstance(payload, dict):
            payload["_report_dir"] = path.parent
            runs.append(payload)
    return sorted(runs, key=lambda run: str(run.get("completed_at") or ""), reverse=True)


def _run_row(root: Path, run: dict[str, Any]) -> str:
    report_dir = Path(run["_report_dir"])
    summary = run.get("summary") if isinstance(run.get("summary"), dict) else {}
    status = str(summary.get("overall_status", "UNKNOWN"))
    links = _links(root, report_dir)
    return (
        "<tr>"
        f"<td>{escape(str(run.get('target_name', 'unknown')))}</td>"
        f"<td>{escape(str(run.get('target_type', 'unknown')))}</td>"
        f"<td><span class=\"status status-{escape(status.lower())}\">{escape(status)}</span></td>"
        f"<td>{escape(str(summary.get('pass_count', 0)))}</td>"
        f"<td>{escape(str(summary.get('warning_count', 0)))}</td>"
        f"<td>{escape(str(summary.get('failure_count', 0)))}</td>"
        f"<td>{links}</td>"
        "</tr>"
    )


def _links(root: Path, report_dir: Path) -> str:
    links = []
    for filename, label in (("report.html", "HTML"), ("report.md", "Markdown"), ("report.json", "JSON")):
        path = report_dir / filename
        if path.exists():
            links.append(f"<a href=\"{escape(_relative_href(root, path))}\">{label}</a>")
    return " / ".join(links)


def _relative_href(root: Path, path: Path) -> str:
    try:
        return path.relative_to(root).as_posix()
    except ValueError:
        return path.as_posix()
