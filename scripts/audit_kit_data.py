"""Regenerate the committed kit data-quality report.

Usage (from the repository root):

    uv run python scripts/audit_kit_data.py           # rewrite report + markdown
    uv run python scripts/audit_kit_data.py --check   # exit 1 if any issue count grew

Outputs:
    data/verification/kit_quality_report.json   machine-readable report (ratchet baseline)
    docs/KIT_DATA_QUALITY.md                     human-readable summary

`tests/data_quality/test_kit_audit.py` fails if any error/warning count rises above
the committed report, so fixes must regenerate this file and regressions cannot
land silently.
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from wr_damage_lab.data_loader import load_all_kits, load_game_database  # noqa: E402
from wr_damage_lab.data_quality import audit_all_kits, render_markdown_summary  # noqa: E402

REPORT_JSON = ROOT / "data" / "verification" / "kit_quality_report.json"
REPORT_MD = ROOT / "docs" / "KIT_DATA_QUALITY.md"


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--check", action="store_true", help="Compare against committed report; do not write")
    args = parser.parse_args()

    db = load_game_database()
    kits = load_all_kits(expected_patch=db.metadata.patch_version)
    report = audit_all_kits(kits, db.champions, patch_version=db.metadata.patch_version)

    if args.check:
        committed = json.loads(REPORT_JSON.read_text(encoding="utf-8"))
        grew = {
            code: (committed["issue_counts"].get(code, 0), n)
            for code, n in report.issue_counts.items()
            if n > committed["issue_counts"].get(code, 0)
        }
        if grew:
            print("Kit data-quality regressions (committed -> current):", grew)
            return 1
        print("No kit data-quality regressions.")
        return 0

    payload = report.model_dump(mode="json")
    # Keep counts for info-level findings but not their per-issue detail (keeps the file reviewable).
    for audit in payload["audits"]:
        audit["issues"] = [i for i in audit["issues"] if i["severity"] != "info"]
    REPORT_JSON.write_text(json.dumps(payload, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    REPORT_MD.write_text(render_markdown_summary(report), encoding="utf-8")
    print(f"Wrote {REPORT_JSON.relative_to(ROOT)} and {REPORT_MD.relative_to(ROOT)}")
    print(f"Severity counts: {report.severity_counts}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
