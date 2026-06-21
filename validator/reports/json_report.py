from __future__ import annotations

import json
from pathlib import Path

from validator.models import ValidationReport


def write_json_report(report: ValidationReport, out_dir: Path) -> Path:
    path = out_dir / "report.json"
    path.write_text(json.dumps(report.to_dict(), indent=2, sort_keys=True) + "\n", encoding="utf-8")
    return path

