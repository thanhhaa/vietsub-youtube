"""Worker và server phải khớp nhau: CSP (D93) và danh sách file tải được (add-voice-audio-file D195)."""

from __future__ import annotations

import json
import re

from vietsub.api import DASHBOARD_CSP
from vietsub.config import SERVER_DIR
from vietsub.downloads import DOWNLOAD_MEDIA_TYPES

WORKER_JS = SERVER_DIR.parent / "cloud" / "src" / "worker.js"


def test_worker_csp_matches_dashboard_csp() -> None:
    assert DASHBOARD_CSP in WORKER_JS.read_text(encoding="utf-8")


def test_worker_serves_same_files_as_server() -> None:
    names = re.search(r"FILE_NAMES = new Set\((\[.*?\])\)", WORKER_JS.read_text(encoding="utf-8"))
    assert names is not None and set(json.loads(names.group(1))) == set(DOWNLOAD_MEDIA_TYPES)
