"""Thư mục xuất (add-export-dir task 2.1, 2.2, design D52, D53)."""

from __future__ import annotations

import logging
import os
from pathlib import Path

import pytest

from tests.fakes import FakeLLM
from tests.test_pipeline import VID, CountingSource, Responder
from tests.test_review_actions import fixed
from vietsub.cache import VideoCache
from vietsub.config import Settings
from vietsub.export import EXPORT_FILES, export_video
from vietsub.models import VideoResult
from vietsub.pipeline import run_pipeline
from vietsub.review_actions import retranslate


def translate(settings: Settings) -> VideoCache:
    return run_pipeline(settings, VID, llm=FakeLLM(Responder()), source=CountingSource(10)).cache


def assert_export_matches(cache: VideoCache, export_dir: Path) -> None:
    target = export_dir / cache.video_id
    for name in EXPORT_FILES:
        assert (target / name).read_bytes() == cache.path(name).read_bytes(), name


def no_tmp_files(directory: Path) -> bool:
    return not [p for p in directory.iterdir() if p.name.endswith(".tmp")]


# --- 2.1 export_video ------------------------------------------------------------------------


def test_export_copies_three_files_byte_for_byte(settings: Settings, tmp_path: Path) -> None:
    cache = translate(settings)
    dest = tmp_path / "khac"
    assert export_video(cache, dest) is True
    assert_export_matches(cache, dest)
    assert sorted(p.name for p in (dest / VID).iterdir()) == sorted(EXPORT_FILES)
    assert no_tmp_files(dest / VID)


def test_export_keeps_other_files(settings: Settings, tmp_path: Path) -> None:
    """Scenario "File khác trong thư mục"."""
    cache = translate(settings)
    dest = tmp_path / "khac"
    (dest / VID).mkdir(parents=True)
    (dest / VID / "ghi-chu.txt").write_text("của tôi", encoding="utf-8")
    (dest / VID / "cues.json").write_text("cũ", encoding="utf-8")
    assert export_video(cache, dest)
    assert (dest / VID / "ghi-chu.txt").read_text(encoding="utf-8") == "của tôi"
    assert_export_matches(cache, dest)


def test_export_regenerates_missing_srt(settings: Settings, tmp_path: Path) -> None:
    cache = translate(settings)
    expected = cache.path("en.srt").read_bytes()
    cache.path("en.srt").unlink()
    dest = tmp_path / "khac"
    assert export_video(cache, dest, max_chars=settings.cue_max_chars_per_line)
    assert (dest / VID / "en.srt").read_bytes() == expected
    assert (dest / VID / "vi.srt").read_bytes() == cache.path("vi.srt").read_bytes()


def test_export_disabled_does_nothing(settings: Settings) -> None:
    cache = translate(settings)
    assert export_video(cache, None) is False


# Windows bỏ qua bit quyền của thư mục, root bỏ qua quyền chỉ đọc: trường hợp này không dựng được ở đó.
IGNORES_READONLY_DIR = os.name == "nt" or os.geteuid() == 0


@pytest.mark.parametrize("kind", [
    "file",
    pytest.param("readonly", marks=pytest.mark.skipif(
        IGNORES_READONLY_DIR, reason="thư mục chỉ đọc không chặn được ghi (Windows hoặc root)")),
])
def test_export_unwritable_warns_and_returns_false(
    settings: Settings, tmp_path: Path, caplog: pytest.LogCaptureFixture, kind: str
) -> None:
    """Scenario "Thư mục xuất không ghi được": cảnh báo nêu đường dẫn, không ném lỗi."""
    cache = translate(settings)
    if kind == "file":
        dest = tmp_path / "la-file"
        dest.write_text("x", encoding="utf-8")
    else:
        dest = tmp_path / "chi-doc"
        dest.mkdir()
        dest.chmod(0o500)
    try:
        with caplog.at_level(logging.WARNING, logger="vietsub.export"):
            assert export_video(cache, dest) is False
    finally:
        if kind == "readonly":
            dest.chmod(0o700)
    assert str(dest / VID) in caplog.text
    if kind == "readonly":
        assert not (dest / VID).exists()


# --- 2.2 write_outputs gọi export -------------------------------------------------------------


def test_pipeline_exports_to_default_dir(settings: Settings) -> None:
    """Scenario "Cấu hình mặc định" (conftest trỏ export_dir vào tmp_path/export)."""
    assert settings.export_dir is not None
    cache = translate(settings)
    assert_export_matches(cache, settings.export_dir)


def test_pipeline_custom_dir_only(settings_factory, tmp_path: Path) -> None:  # type: ignore[no-untyped-def]
    """Scenario "Thư mục tự đặt": chỉ ghi vào thư mục đã đặt."""
    s = settings_factory(export_dir=tmp_path / "GoogleDrive" / "vietsub")
    cache = translate(s)
    assert_export_matches(cache, tmp_path / "GoogleDrive" / "vietsub")
    assert not (tmp_path / "export").exists()


def test_pipeline_export_disabled(settings_factory, tmp_path: Path) -> None:  # type: ignore[no-untyped-def]
    """Scenario "Tắt xuất": không có file nào ngoài cache."""
    s = settings_factory(export_dir=None)
    translate(s)
    assert sorted(p.name for p in tmp_path.iterdir()) == ["cache"]


def test_pipeline_survives_unwritable_export(settings_factory, tmp_path: Path) -> None:  # type: ignore[no-untyped-def]
    blocker = tmp_path / "la-file"
    blocker.write_text("x", encoding="utf-8")
    s = settings_factory(export_dir=blocker)
    result = run_pipeline(s, VID, llm=FakeLLM(Responder()), source=CountingSource(10))
    assert VideoResult.model_validate_json(result.cache.step_path("cues").read_bytes()).cues
    for name in EXPORT_FILES:
        assert result.cache.path(name).exists()


def test_exported_cues_json_has_no_glossary(settings: Settings) -> None:
    """`cues.json` xuất ra không có `glossary`, cue không có `terms` (D116)."""
    import json

    cache = translate(settings)
    assert settings.export_dir is not None
    exported = json.loads((settings.export_dir / VID / "cues.json").read_text(encoding="utf-8"))
    assert set(exported) == {"video_id", "cues", "meta"}
    assert all(set(c) == {"id", "start", "end", "en", "vi", "sid"} for c in exported["cues"])  # sid: D131
    assert "keep_terms" not in json.dumps(exported)
    assert_export_matches(cache, settings.export_dir)


def test_retranslate_updates_export(settings: Settings) -> None:
    """Scenario "Dịch lại câu"."""
    cache = translate(settings)
    assert settings.export_dir is not None
    retranslate(settings, VID, [5], llm=FakeLLM(fixed))
    assert "tham số" in (settings.export_dir / VID / "vi.srt").read_text(encoding="utf-8")
    assert_export_matches(cache, settings.export_dir)


def test_export_has_no_stale_from(settings: Settings, monkeypatch: pytest.MonkeyPatch) -> None:
    """Scenario "File cues.json xuất ra không chứa cờ" (align-cue-timing D75)."""
    import json

    from vietsub import cache as cache_mod

    cache = translate(settings)
    monkeypatch.setitem(cache_mod.STEP_VERSIONS, "sentences", cache_mod.STEP_VERSIONS["sentences"] + 1)
    assert cache.stale_from(settings) == "sentences"
    retranslate(settings, VID, [5], llm=FakeLLM(fixed))  # ghi lại kết quả + bản xuất khi cache đang cũ
    exported = json.loads((settings.export_dir / VID / "cues.json").read_text(encoding="utf-8"))
    assert "stale_from" not in exported
    assert "stale_from" not in cache.read_step("cues")
