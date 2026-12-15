"""Unit & integration tests for the E2E Framework JSON/HTML Report Generator."""

from __future__ import annotations

import json
from pathlib import Path

from framework.reporter import (
    TestCaseRecord,
    build_report_payload,
    generate_html_report,
    generate_json_report,
)


def test_json_and_html_report_generation(tmp_path: Path) -> None:
    """Verify summary math, JSON schema, and escaped HTML output from TestCaseRecords."""
    records = [
        TestCaseRecord(
            nodeid="tests/test_auth_e2e.py::test_login",
            name="test_login",
            suite="test_auth_e2e",
            outcome="passed",
            duration_ms=12.5,
        ),
        TestCaseRecord(
            nodeid="tests/test_checkout_e2e.py::test_stock_guard",
            name="test_stock_guard",
            suite="test_checkout_e2e",
            outcome="failed",
            duration_ms=18.25,
            error_message="AssertionError: expected <400> got <200>",
        ),
    ]

    payload = build_report_payload(records, suite_name="Smoke Suite")
    assert payload["summary"]["total"] == 2
    assert payload["summary"]["passed"] == 1
    assert payload["summary"]["failed"] == 1
    assert payload["summary"]["pass_rate_pct"] == 50.0
    assert payload["summary"]["total_duration_ms"] == 30.75

    json_path = generate_json_report(records, tmp_path / "out.json", suite_name="Smoke Suite")
    html_path = generate_html_report(records, tmp_path / "out.html", suite_name="Smoke Suite")

    assert json_path.exists()
    loaded = json.loads(json_path.read_text(encoding="utf-8"))
    assert loaded["summary"]["pass_rate_pct"] == 50.0

    html_text = html_path.read_text(encoding="utf-8")
    assert "Smoke Suite" in html_text
    assert "test_stock_guard" in html_text
    # Ensure HTML special chars in failure messages are safely escaped.
    assert "&lt;400&gt;" in html_text
