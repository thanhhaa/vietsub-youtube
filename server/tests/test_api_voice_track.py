"""Endpoint `/subs/{video_id}/voice-track` và file `vi.ogg` (add-voice-audio-file 2.2, 2.3, design D191, D192)."""

from __future__ import annotations

import json
from collections.abc import Callable
from typing import Any

import pytest

from tests.test_library import snapshot
from tests.test_voice import KEY, VID, write_cues
from tests.test_voice_jobs import EXT, ORIGIN, URL, App, fake_ffmpeg, make_app  # noqa: F401 — fixture
from tests.test_voice_track import write_track
from vietsub.key_store import MemoryKeyStore
from vietsub.models import Meta
from vietsub.voice import audio_path, voice_dir
from vietsub.voice_track import track_path

THREE = ["en.srt", "vi.srt", "cues.json"]
FILE_URL = f"/videos/{VID}/files/vi.ogg"


def test_states(make_app: Callable[..., App]) -> None:  # noqa: F811
    """`none` → `ready` → `stale` khi dịch lại một câu: chỉ câu đó phải trả phí, file không còn tải được."""
    app = make_app()
    cache = write_cues(app.settings, {1: ["Một."], 2: ["Hai."]})
    assert app.quote()["state"] == "none" and app.files() == THREE
    assert app.client.get(FILE_URL).status_code == 404
    voice_dir(cache).mkdir()
    for text in ("Một.", "Hai."):
        audio_path(cache, text).write_bytes(b"giong")
    data = write_track(cache)
    assert app.quote() == {"state": "ready", "missing_chars": 0, "cost_usd": 0.0, "sentences": 2, "job": None,
                           "last_error": None}
    assert app.files() == [*THREE, "vi.ogg"] and app.client.get(FILE_URL).content == data

    write_cues(app.settings, {1: ["Một."], 2: ["Hai, dịch lại."]})
    quote = app.quote()
    assert quote["state"] == "stale" and quote["missing_chars"] == len("Hai, dịch lại.")
    assert app.files() == THREE
    resp = app.client.get(FILE_URL)
    assert resp.status_code == 404 and "file giọng" in resp.json()["detail"]


def test_ignoring_review_issue_keeps_file(make_app: Callable[..., App]) -> None:  # noqa: F811
    """Scenario "Chỉ đổi mục kiểm tra"."""
    app = make_app()
    cache = write_cues(app.settings, {1: ["Một."]})
    write_track(cache)
    app.client.post(f"/subs/{VID}/review/ignore", json={"key": "x|1", "ignored": True})
    assert app.quote()["state"] == "ready" and app.client.get(FILE_URL).status_code == 200


def test_track_changed_on_disk_is_not_served(make_app: Callable[..., App]) -> None:  # noqa: F811
    app = make_app()
    cache = write_cues(app.settings, {1: ["Một."]})
    write_track(cache)
    track_path(cache).write_bytes(b"cut")
    assert app.quote()["state"] == "stale" and app.client.get(FILE_URL).status_code == 404


def test_download_name_and_type(make_app: Callable[..., App]) -> None:  # noqa: F811
    """Scenario "Tải file giọng"."""
    app = make_app()
    cache = write_cues(app.settings, {1: ["Một."]})
    cache.save_meta(Meta(title="Intro to LLMs"))
    write_track(cache)
    resp = app.client.get(FILE_URL)
    assert resp.headers["content-type"] == "audio/ogg"
    assert f'filename="Intro to LLMs [{VID}].vi.ogg"' in resp.headers["content-disposition"]


def test_reading_changes_nothing(make_app: Callable[..., App], monkeypatch: pytest.MonkeyPatch) -> None:  # noqa: F811
    """Danh sách, chi phí và tải file: không ghi cache, không tạo job, không gọi mạng, không đọc kho key."""
    app = make_app()
    cache = write_cues(app.settings, {1: ["Một."], 2: ["Hai."]})
    write_track(cache)
    before = snapshot(app.settings.cache_dir)
    monkeypatch.setattr(MemoryKeyStore, "get", lambda *a: pytest.fail("không được đọc kho key"))
    assert app.quote()["missing_chars"] == 8
    assert app.files() == [*THREE, "vi.ogg"] and app.client.get(FILE_URL).status_code == 200
    assert snapshot(app.settings.cache_dir) == before
    assert app.manager.jobs == {} and app.google.texts == []


def test_chars_changed(make_app: Callable[..., App]) -> None:  # noqa: F811
    """Scenario "Bản dịch đổi sau khi xem giá"."""
    app = make_app()
    write_cues(app.settings, {1: ["Một hai ba."]})
    resp = app.client.post(URL, json={"confirmed_chars": 10}, headers=ORIGIN)
    assert resp.status_code == 409 and set(resp.json()) == {"error", "message"}
    assert resp.json()["error"] == "chars_changed" and "11 ký tự" in resp.json()["message"]
    assert app.manager.jobs == {} and app.google.texts == []
    # xác nhận nhiều hơn mức cần thì vẫn chạy
    job = app.client.post(URL, json={"confirmed_chars": 12}, headers=ORIGIN)
    assert job.status_code == 200 and set(job.json()) == {"job_id", "status"}
    app.finish(job.json()["job_id"], "done")


@pytest.mark.parametrize("body", [
    {}, {"confirmed_chars": -1}, {"confirmed_chars": "9"}, {"confirmed_chars": 9.0}, {"confirmed_chars": True},
    {"confirmed_chars": 9, "key": KEY},
])
def test_invalid_body_422(make_app: Callable[..., App], body: dict[str, Any]) -> None:  # noqa: F811
    app = make_app()
    write_cues(app.settings, {1: ["Một."]})
    resp = app.client.post(URL, json=body, headers=ORIGIN)
    assert resp.status_code == 422 and "SECRET123" not in resp.text and app.manager.jobs == {}


@pytest.mark.parametrize("content", [None, "{hỏng", '{"cues": null}', "[]"])
def test_no_usable_subtitles_404(make_app: Callable[..., App], content: str | None) -> None:  # noqa: F811
    app = make_app()
    cache = write_cues(app.settings, {1: ["Một."]})
    if content is None:
        cache.step_path("cues").unlink()
    else:
        cache.step_path("cues").write_text(content, encoding="utf-8")
    for resp in (app.client.get(URL, headers=ORIGIN),
                 app.client.post(URL, json={"confirmed_chars": 100}, headers=ORIGIN)):
        assert resp.status_code == 404 and "hụ đề" in resp.json()["detail"]
    assert app.manager.jobs == {}


def test_old_subtitles_without_sentence_ids_404(make_app: Callable[..., App]) -> None:  # noqa: F811
    app = make_app()
    cache = write_cues(app.settings, {1: ["Một."]}, sid=False)
    assert app.quote()["sentences"] == 1  # suy được từ sentences.json
    cache.step_path("sentences").unlink()
    resp = app.client.get(URL, headers=ORIGIN)
    assert resp.status_code == 404 and "làm mới phụ đề" in resp.json()["detail"]


def test_requests_as_chrome_sends_them(make_app: Callable[..., App]) -> None:  # noqa: F811
    """`GET` không có `Origin` nhưng có `X-Vietsub-Extension`; `POST` có `Origin`."""
    app = make_app()
    write_cues(app.settings, {1: ["Một."]})
    mine = {"X-Vietsub-Extension": EXT, "Sec-Fetch-Site": "none"}
    assert app.client.get(URL, headers=mine).status_code == 200
    job = app.client.post(URL, json={"confirmed_chars": 4}, headers={**mine, **ORIGIN})
    assert job.status_code == 200
    app.finish(job.json()["job_id"], "done")


@pytest.mark.parametrize("headers", [{}, {"Origin": "https://example.com"},
                                     {"X-Vietsub-Extension": EXT, "Sec-Fetch-Site": "same-origin"}])
def test_other_origin_403(make_app: Callable[..., App], headers: dict[str, str]) -> None:  # noqa: F811
    """Scenario "Trang web khác gọi"."""
    app = make_app()
    write_cues(app.settings, {1: ["Một."]})
    for resp in (app.client.get(URL, headers=headers),
                 app.client.post(URL, json={"confirmed_chars": 100}, headers=headers)):
        assert resp.status_code == 403 and resp.json()["error"] == "forbidden_origin"
    assert app.manager.jobs == {} and app.google.texts == []


def test_missing_extension_id_403(make_app: Callable[..., App]) -> None:  # noqa: F811
    app = make_app(extension_id="")
    resp = app.client.get(URL, headers=ORIGIN)
    assert resp.status_code == 403 and resp.json()["error"] == "extension_id_missing"
    assert "file giọng" in resp.json()["message"]


def test_dashboard_has_voice_link(make_app: Callable[..., App]) -> None:  # noqa: F811
    page = make_app().client.get("/dashboard").text
    assert '{ name: "vi.ogg", label: "Giọng"' in page


def test_broken_track_info_does_not_break_list(make_app: Callable[..., App]) -> None:  # noqa: F811
    app = make_app()
    cache = write_cues(app.settings, {1: ["Một."]})
    write_track(cache)
    (voice_dir(cache) / "track.json").write_text(json.dumps({"v": 1}), encoding="utf-8")
    assert app.files() == THREE and app.quote()["state"] == "stale"
