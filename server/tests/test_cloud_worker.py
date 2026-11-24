"""add-cloud-dashboard 7.2: CSP của Worker giống dashboard local (D93)."""

from __future__ import annotations

from vietsub.api import DASHBOARD_CSP
from vietsub.config import SERVER_DIR

WORKER_JS = SERVER_DIR.parent / "cloud" / "src" / "worker.js"


def test_worker_csp_matches_dashboard_csp() -> None:
    assert DASHBOARD_CSP in WORKER_JS.read_text(encoding="utf-8")
