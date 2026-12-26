"""Trang web lạ không điều khiển được server local (spec security-assurance, D163).

- `Host` không phải loopback (DNS rebinding) → 400 trước khi tới CORS và endpoint.
- Trang web chỉ gửi được không cần preflight khi `Content-Type` là một trong ba kiểu "đơn giản" hoặc thiếu hẳn (body là
  `Blob` không kiểu). Endpoint ghi phải từ chối cả hai; kiểu `application/json` thì cần preflight, và preflight từ
  origin lạ không được cho phép.
"""

from __future__ import annotations

import json
from collections.abc import Iterator
from pathlib import Path
from typing import Any

import pytest
from fastapi.routing import APIRoute
from fastapi.testclient import TestClient

from tests.conftest import SERVER_URL, SettingsFactory
from tests.fakes import FakeLLM
from tests.test_library import make_video, snapshot
from vietsub.api import create_app
from vietsub.config import Settings
from vietsub.jobs import JobManager
from vietsub.key_store import MemoryKeyStore

VID = "abcdefghijk"
EXT = "abcdefghijklmnopabcdefghijklmnop"
EVIL = "https://evil.example"


class Server:
    def __init__(self, client: TestClient, settings: Settings, runs: list[Any], llm: FakeLLM) -> None:
        self.client, self.settings, self.runs, self.llm = client, settings, runs, llm
        self.before = self.state()

    def state(self) -> tuple[Any, bool]:
        return snapshot(Path(self.settings.cache_dir)), Path(self.settings.allowlist_path).exists()

    def assert_untouched(self) -> None:
        assert self.runs == [] and self.llm.calls == []
        assert self.client.app.state.jobs.active_job(VID) is None  # type: ignore[attr-defined]
        assert self.state() == self.before


@pytest.fixture
def server(settings_factory: SettingsFactory) -> Iterator[Server]:
    s = settings_factory(extension_id=EXT)
    make_video(s, VID)
    runs: list[Any] = []

    def runner(*args: Any) -> float:
        runs.append(args)
        return 0.0

    llm = FakeLLM(lambda call: {"lemma": "x", "reading": "x", "part_of_speech": "n", "meaning": "x"})
    app = create_app(s, JobManager(s, runner=runner), key_store=MemoryKeyStore(), llm_factory=lambda key: llm)
    with TestClient(app, base_url=SERVER_URL) as client:
        yield Server(client, s, runs, llm)


# --- Host (task 2.6) -------------------------------------------------------------

BAD_HOSTS = ["evil.example:8765", "evil.example", "127.0.0.1.evil.example:8765", "localhost.evil.example",
             "evil.example#127.0.0.1", "127.0.0.1:8765@evil.example", "192.168.1.10:8765", "0.0.0.0:8765",
             "[::2]:8765", "::1", "testserver", "localhost:", ""]


@pytest.mark.parametrize("host", BAD_HOSTS)
def test_foreign_host_is_rejected(server: Server, host: str) -> None:
    """Scenario "Tên miền lạ trỏ về máy"."""
    for method, path, body in [("GET", "/videos", None), ("POST", "/jobs", {"video_id": VID})]:
        r = server.client.request(method, path, json=body, headers={"Host": host})
        assert r.status_code == 400 and r.json()["error"] == "forbidden_host", (method, path)
        assert VID not in r.text
    server.assert_untouched()


@pytest.mark.parametrize("host", ["127.0.0.1:8765", "localhost:8765", "127.0.0.1", "localhost", "LOCALHOST:9000",
                                  "[::1]:8765", "[::1]"])
def test_loopback_host_is_served(server: Server, host: str) -> None:
    """Scenario "Extension và dashboard"."""
    for path in ("/health", "/videos", "/dashboard"):
        assert server.client.get(path, headers={"Host": host}).status_code == 200
    r = server.client.post("/jobs", json={"video_id": VID}, headers={"Host": host})
    assert r.status_code == 200


def test_every_route_checks_host_even_with_extension_identity(server: Server) -> None:
    """Endpoint thêm sau này cũng được phủ; danh tính extension không thay được `Host` đúng."""
    routes = [(m, r.path) for r in server.client.app.routes if isinstance(r, APIRoute)  # type: ignore[attr-defined]
              for m in r.methods]
    assert ("POST", "/jobs") in routes and ("POST", "/lookup") in routes
    headers = {"Host": "evil.example:8765", "Origin": f"chrome-extension://{EXT}", "X-Vietsub-Extension": EXT}
    for method, path in [*routes, ("OPTIONS", "/jobs"), ("GET", "/khong-co"), ("GET", "/openapi.json")]:
        r = server.client.request(method, path.replace("{video_id}", VID), headers=headers)
        assert r.status_code == 400 and r.json()["error"] == "forbidden_host", (method, path)
        assert "access-control-allow-origin" not in r.headers
    server.assert_untouched()


# --- Request "đơn giản" từ trang web lạ (task 2.7) ---------------------------------

WRITES: list[tuple[str, str, dict[str, Any]]] = [
    ("POST", "/jobs", {"video_id": VID, "force": True}),
    ("POST", "/review/allowlist", {"word": "gradient"}),
    ("DELETE", "/review/allowlist", {"word": "gradient"}),
    ("POST", f"/subs/{VID}/review/ignore", {"key": "k", "ignored": True}),
    ("POST", f"/subs/{VID}/review/retranslate", {"ids": [0]}),
]


@pytest.mark.parametrize("method, path, body", WRITES, ids=lambda v: v if isinstance(v, str) else "")
@pytest.mark.parametrize("content_type", [None, "text/plain", "text/plain;charset=UTF-8",
                                          "application/x-www-form-urlencoded", "multipart/form-data; boundary=x"])
def test_simple_request_cannot_write(server: Server, method: str, path: str, body: dict[str, Any],
                                     content_type: str | None) -> None:
    headers = {"Origin": EVIL} | ({"Content-Type": content_type} if content_type else {})
    r = server.client.request(method, path, content=json.dumps(body).encode(), headers=headers)
    assert "content-type" not in r.request.headers or content_type  # client không tự thêm kiểu
    assert r.status_code == 422, r.text
    assert "access-control-allow-origin" not in r.headers
    server.assert_untouched()


@pytest.mark.parametrize("method, path, body", WRITES, ids=lambda v: v if isinstance(v, str) else "")
def test_preflight_from_foreign_origin_is_refused(server: Server, method: str, path: str,
                                                  body: dict[str, Any]) -> None:
    ask = {"Access-Control-Request-Method": method, "Access-Control-Request-Headers": "content-type"}
    r = server.client.options(path, headers={"Origin": EVIL, **ask})
    assert r.status_code == 400 and "access-control-allow-origin" not in r.headers
    # đối chứng: cùng preflight từ extension thì được
    ok = server.client.options(path, headers={"Origin": f"chrome-extension://{EXT}", **ask})
    assert ok.status_code == 200 and ok.headers["access-control-allow-origin"] == f"chrome-extension://{EXT}"
    server.assert_untouched()


def test_writes_list_covers_every_open_write_route(server: Server) -> None:
    """Thêm endpoint ghi không giới hạn cho extension → phải thêm vào `WRITES`."""
    open_writes = {(m, r.path) for r in server.client.app.routes  # type: ignore[attr-defined]
                   if isinstance(r, APIRoute) and not r.dependencies for m in r.methods if m != "GET"}
    assert open_writes == {(m, p.replace(VID, "{video_id}")) for m, p, _ in WRITES}
