"""JSON and self-contained HTML test execution report generator."""

from __future__ import annotations

import html
import json
from dataclasses import asdict, dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Iterable


@dataclass
class TestCaseRecord:
    """Structured outcome record for a single executed test scenario."""

    __test__ = False

    nodeid: str
    name: str
    suite: str
    outcome: str  # "passed", "failed", "skipped"
    duration_ms: float
    error_message: str = ""


def build_report_payload(
    records: Iterable[TestCaseRecord],
    *,
    suite_name: str = "NovaCart E2E Automation Report",
) -> dict:
    """Aggregate test records into a structured summary + case list payload."""
    items = list(records)
    total = len(items)
    passed = sum(1 for r in items if r.outcome == "passed")
    failed = sum(1 for r in items if r.outcome == "failed")
    skipped = sum(1 for r in items if r.outcome == "skipped")
    total_duration_ms = round(sum(r.duration_ms for r in items), 2)
    pass_rate = round((passed / total) * 100.0, 2) if total > 0 else 0.0

    return {
        "suite_name": suite_name,
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "summary": {
            "total": total,
            "passed": passed,
            "failed": failed,
            "skipped": skipped,
            "pass_rate_pct": pass_rate,
            "total_duration_ms": total_duration_ms,
        },
        "tests": [asdict(r) for r in items],
    }


def generate_json_report(
    records: Iterable[TestCaseRecord],
    output_path: Path,
    *,
    suite_name: str = "NovaCart E2E Automation Report",
) -> Path:
    """Write structured JSON execution report to disk."""
    output_path.parent.mkdir(parents=True, exist_ok=True)
    payload = build_report_payload(records, suite_name=suite_name)
    output_path.write_text(json.dumps(payload, indent=2), encoding="utf-8")
    return output_path


def generate_html_report(
    records: Iterable[TestCaseRecord],
    output_path: Path,
    *,
    suite_name: str = "NovaCart E2E Automation Report",
) -> Path:
    """Write a standalone, styled HTML test execution report."""
    output_path.parent.mkdir(parents=True, exist_ok=True)
    payload = build_report_payload(records, suite_name=suite_name)
    summary = payload["summary"]

    rows_html = []
    for test in payload["tests"]:
        outcome = test["outcome"]
        badge_cls = (
            "badge-pass"
            if outcome == "passed"
            else "badge-fail" if outcome == "failed" else "badge-skip"
        )
        err_html = (
            f"<pre class='err-box'>{html.escape(test['error_message'])}</pre>"
            if test["error_message"]
            else "<span class='muted'>—</span>"
        )
        rows_html.append(
            f"""
            <tr>
              <td>{html.escape(test['suite'])}</td>
              <td><code>{html.escape(test['name'])}</code></td>
              <td><span class="badge {badge_cls}">{html.escape(outcome.upper())}</span></td>
              <td>{test['duration_ms']:.2f} ms</td>
              <td>{err_html}</td>
            </tr>
            """
        )

    document = f"""<!DOCTYPE html>
<html lang="en">
<head>
  <meta charset="UTF-8" />
  <meta name="viewport" content="width=device-width, initial-scale=1.0" />
  <title>{html.escape(suite_name)}</title>
  <style>
    body {{ font-family: Inter, system-ui, sans-serif; background: #0b1120; color: #e2e8f0; margin: 0; padding: 32px; }}
    .wrap {{ max-width: 1120px; margin: 0 auto; }}
    h1 {{ margin: 0 0 6px; font-size: 1.6rem; }}
    .meta {{ color: #94a3b8; font-size: 0.88rem; margin-bottom: 24px; }}
    .cards {{ display: grid; grid-template-columns: repeat(auto-fit, minmax(170px, 1fr)); gap: 14px; margin-bottom: 26px; }}
    .card {{ background: #131c31; border: 1px solid #283655; border-radius: 12px; padding: 16px; }}
    .card-label {{ color: #94a3b8; font-size: 0.78rem; text-transform: uppercase; }}
    .card-val {{ font-size: 1.55rem; font-weight: 700; margin-top: 6px; }}
    .pass {{ color: #10b981; }}
    .fail {{ color: #ef4444; }}
    table {{ width: 100%; border-collapse: collapse; background: #131c31; border: 1px solid #283655; border-radius: 12px; overflow: hidden; }}
    th, td {{ text-align: left; padding: 12px 14px; border-bottom: 1px solid #283655; vertical-align: top; font-size: 0.88rem; }}
    th {{ background: #1b2742; color: #cbd5e1; font-weight: 600; }}
    .badge {{ display: inline-block; padding: 3px 9px; border-radius: 999px; font-size: 0.74rem; font-weight: 700; }}
    .badge-pass {{ background: rgba(16, 185, 129, 0.16); color: #10b981; }}
    .badge-fail {{ background: rgba(239, 68, 68, 0.18); color: #ef4444; }}
    .badge-skip {{ background: rgba(245, 158, 11, 0.18); color: #f59e0b; }}
    .err-box {{ background: #0b1120; color: #fca5a5; padding: 8px; border-radius: 6px; margin: 0; white-space: pre-wrap; font-size: 0.78rem; }}
    .muted {{ color: #64748b; }}
  </style>
</head>
<body>
  <div class="wrap">
    <h1>{html.escape(suite_name)}</h1>
    <div class="meta">Generated at {html.escape(payload['generated_at'])}</div>
    <div class="cards">
      <div class="card"><div class="card-label">Total Scenarios</div><div class="card-val">{summary['total']}</div></div>
      <div class="card"><div class="card-label">Passed</div><div class="card-val pass">{summary['passed']}</div></div>
      <div class="card"><div class="card-label">Failed</div><div class="card-val fail">{summary['failed']}</div></div>
      <div class="card"><div class="card-label">Pass Rate</div><div class="card-val">{summary['pass_rate_pct']:.1f}%</div></div>
      <div class="card"><div class="card-label">Total Duration</div><div class="card-val">{summary['total_duration_ms']:.1f} ms</div></div>
    </div>
    <table>
      <thead>
        <tr>
          <th>Suite</th>
          <th>Scenario</th>
          <th>Outcome</th>
          <th>Duration</th>
          <th>Details</th>
        </tr>
      </thead>
      <tbody>
        {''.join(rows_html)}
      </tbody>
    </table>
  </div>
</body>
</html>
"""
    output_path.write_text(document, encoding="utf-8")
    return output_path
