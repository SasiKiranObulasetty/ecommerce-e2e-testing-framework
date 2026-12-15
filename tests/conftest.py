"""Pytest fixtures and automatic JSON/HTML report generation for E2E tests."""

from __future__ import annotations

import sys
from pathlib import Path
from typing import Callable

import pytest
from fastapi.testclient import TestClient

PROJ_DIR = Path(__file__).resolve().parent.parent
if str(PROJ_DIR) not in sys.path:
    sys.path.insert(0, str(PROJ_DIR))

from backend.app import app  # noqa: E402
from backend.db import init_db  # noqa: E402
from framework.client import StoreClient  # noqa: E402
from framework.reporter import (  # noqa: E402
    TestCaseRecord,
    generate_html_report,
    generate_json_report,
)

_REPORT_RECORDS: list[TestCaseRecord] = []


@pytest.hookimpl(hookwrapper=True)
def pytest_runtest_makereport(item, call):
    """Capture call-phase test outcomes for framework reporting."""
    outcome = yield
    report = outcome.get_result()
    if report.when == "call" or (report.when == "setup" and report.failed):
        suite = Path(item.fspath).stem
        err = ""
        if report.failed and report.longrepr:
            err = str(report.longrepr)
        _REPORT_RECORDS.append(
            TestCaseRecord(
                nodeid=report.nodeid,
                name=item.name,
                suite=suite,
                outcome=report.outcome,
                duration_ms=round(report.duration * 1000.0, 2),
                error_message=err,
            )
        )


def pytest_sessionfinish(session, exitstatus):
    """Emit JSON and HTML E2E execution reports at the end of the pytest run."""
    if not _REPORT_RECORDS:
        return
    reports_dir = PROJ_DIR / "reports"
    generate_json_report(_REPORT_RECORDS, reports_dir / "e2e_report.json")
    generate_html_report(_REPORT_RECORDS, reports_dir / "e2e_report.html")


@pytest.fixture()
def isolated_db(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    """Provide a fresh, isolated SQLite database for each test function."""
    db_file = tmp_path / "test_store.db"
    monkeypatch.setenv("ECOMMERCE_DB_PATH", str(db_file))
    monkeypatch.setenv("ECOMMERCE_SECRET_KEY", "test-only-hmac-signing-key-2026")
    init_db(db_path=db_file)
    return db_file


@pytest.fixture()
def test_client(isolated_db: Path):
    """Yield a FastAPI TestClient wired to the isolated temporary SQLite DB."""
    with TestClient(app) as client:
        yield client


@pytest.fixture()
def store_client(test_client: TestClient) -> StoreClient:
    """Provide a StoreClient automation facade for the test."""
    return StoreClient(session=test_client)


@pytest.fixture()
def make_client(test_client: TestClient) -> Callable[[], StoreClient]:
    """Factory creating independent StoreClient sessions against the same isolated DB."""

    def _factory() -> StoreClient:
        return StoreClient(session=test_client)

    return _factory
