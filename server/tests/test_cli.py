from __future__ import annotations

from pathlib import Path
from typing import Any

import pytest

from tests.fakes import ExplodingClient, FakeLLM  # noqa: F401
from tests.test_pipeline import CountingSource, Responder
from vietsub import cli, config
from vietsub.config import Settings

VID = "abcdefghijk"


def test_help_lists_commands(capsys: pytest.CaptureFixture[str]) -> None:
    with pytest.raises(SystemExit):
        cli.main(["--help"])
    out = capsys.readouterr().out
    assert "run" in out and "review" in out


def test_run_parses_url_with_t(monkeypatch: pytest.MonkeyPatch) -> None:
    seen: dict[str, Any] = {}
    monkeypatch.setattr(cli, "cmd_run", lambda settings, vid, **k: (seen.update(id=vid), 0)[1])
    assert cli.main(["run", f"https://www.youtube.com/watch?v={VID}&t=30s"]) == 0
    assert seen["id"] == VID


def test_invalid_id_exit_2(capsys: pytest.CaptureFixture[str]) -> None:
    assert cli.main(["run", "bad id!"]) == 2
    assert "Không nhận ra ID" in capsys.readouterr().err


def test_cmd_run_prints_cost_and_review(settings: Settings, capsys: pytest.CaptureFixture[str]) -> None:
    code = cli.cmd_run(settings, VID, llm=FakeLLM(Responder()), source=CountingSource(10))
    out = capsys.readouterr()
    assert code == 0
    assert "chi phí ≈ $" in out.out
    assert "review.md:" in out.out
    assert "[Dịch] 100%" in out.err
    assert (settings.cache_dir / VID / "review.md").exists()


def test_cmd_run_error_still_renders_review(settings: Settings, capsys: pytest.CaptureFixture[str]) -> None:
    code = cli.cmd_run(settings, VID, llm=FakeLLM(Responder(fail_ids={45})), source=CountingSource(60))
    out = capsys.readouterr()
    assert code == 1
    assert "Lỗi: Bước translation thất bại" in out.err
    text = (settings.cache_dir / VID / "review.md").read_text(encoding="utf-8")
    assert "Câu đã dịch: 40/60" in text and "chưa dịch" in text


def test_review_command_no_calls(settings: Settings, capsys: pytest.CaptureFixture[str]) -> None:
    cli.cmd_run(settings, VID, llm=FakeLLM(Responder()), source=CountingSource(5))
    (settings.cache_dir / VID / "review.md").unlink()
    assert cli.main(["review", VID]) == 0
    assert (settings.cache_dir / VID / "review.md").exists()


def test_review_without_cache(capsys: pytest.CaptureFixture[str]) -> None:
    assert cli.main(["review", VID]) == 1
    assert "vietsub run" in capsys.readouterr().err


# --- 8.2 --force, serve ---------------------------------------------------------


def test_help_lists_commands_without_reglossary(capsys: pytest.CaptureFixture[str]) -> None:
    with pytest.raises(SystemExit):
        cli.main(["--help"])
    out = capsys.readouterr().out
    for name in ("run", "review", "serve", "cleanup-glossary", "refresh-stale"):
        assert name in out
    assert "reglossary" not in out


@pytest.mark.parametrize(("argv", "expected"), [
    (["run", VID], None),
    (["run", VID, "--force"], "translation"),
    (["run", "--force", "--", VID], "translation"),
    (["run", VID, "--force=translation"], "translation"),
    (["run", VID, "--force", "cues"], "cues"),
])
def test_run_force_parsing(monkeypatch: pytest.MonkeyPatch, argv: list[str], expected: str | None) -> None:
    seen: dict[str, Any] = {}
    monkeypatch.setattr(cli, "cmd_run", lambda s, vid, **k: (seen.update(k), 0)[1])
    assert cli.main(argv) == 0
    assert seen["force"] == expected


@pytest.mark.parametrize("step", ["abc", "glossary"])
def test_run_force_invalid(capsys: pytest.CaptureFixture[str], step: str) -> None:
    with pytest.raises(SystemExit) as info:
        cli.main(["run", VID, f"--force={step}"])
    assert info.value.code == 2
    assert "không hợp lệ" in capsys.readouterr().err


def test_reglossary_command_removed(settings: Settings, capsys: pytest.CaptureFixture[str]) -> None:
    """Scenario "Lệnh áp lại glossary đã bỏ": CLI báo lệnh không tồn tại, không sửa cache."""
    cli.cmd_run(settings, VID, llm=FakeLLM(Responder()), source=CountingSource(10))
    before = {p.name: p.read_bytes() for p in (settings.cache_dir / VID).iterdir() if p.is_file()}
    with pytest.raises(SystemExit) as info:
        cli.main(["reglossary", VID])
    assert info.value.code == 2 and "invalid choice" in capsys.readouterr().err
    assert {p.name: p.read_bytes() for p in (settings.cache_dir / VID).iterdir() if p.is_file()} == before


# --- add-export-dir 3.1: `vietsub export` (D54) ------------------------------------------------

EXPORT_IDS = ["aaaaaaaaaaa", "bbbbbbbbbbb", "ccccccccccc"]


def _translate_without_export(settings: Settings, ids: list[str]) -> None:
    import shutil

    from vietsub.pipeline import run_pipeline

    for vid in ids:
        run_pipeline(settings, vid, llm=FakeLLM(Responder()), source=CountingSource(10))
    assert settings.export_dir is not None
    shutil.rmtree(settings.export_dir)  # bản xuất tự động của pipeline — lệnh export phải tự tạo lại


def test_export_all(settings: Settings, capsys: pytest.CaptureFixture[str]) -> None:
    """Scenario "Xuất toàn bộ"."""
    _translate_without_export(settings, EXPORT_IDS)
    assert cli.main(["export", "--all"]) == 0
    assert settings.export_dir is not None
    assert sorted(p.name for p in settings.export_dir.iterdir()) == EXPORT_IDS
    for vid in EXPORT_IDS:
        assert sorted(p.name for p in (settings.export_dir / vid).iterdir()) == ["cues.json", "en.srt", "vi.srt"]
    assert f"Đã xuất 3 video vào {settings.export_dir}" in capsys.readouterr().out


def test_export_named_ids_and_url(settings: Settings) -> None:
    _translate_without_export(settings, EXPORT_IDS)
    assert cli.main(["export", EXPORT_IDS[0], f"https://www.youtube.com/watch?v={EXPORT_IDS[2]}"]) == 0
    assert settings.export_dir is not None
    assert sorted(p.name for p in settings.export_dir.iterdir()) == [EXPORT_IDS[0], EXPORT_IDS[2]]


def test_export_unknown_id(settings: Settings, capsys: pytest.CaptureFixture[str]) -> None:
    """Scenario "ID chưa dịch": báo lỗi nêu ID, mã 1, không tạo thư mục cho video đó."""
    _translate_without_export(settings, EXPORT_IDS[:1])
    assert cli.main(["export", "xyz987uvw65", EXPORT_IDS[0]]) == 1
    err = capsys.readouterr().err
    assert "xyz987uvw65" in err and "chưa có cues.json" in err
    assert settings.export_dir is not None
    assert not (settings.export_dir / "xyz987uvw65").exists()
    assert (settings.export_dir / EXPORT_IDS[0] / "cues.json").exists()


def test_export_disabled(settings_factory, monkeypatch: pytest.MonkeyPatch, tmp_path, capsys) -> None:  # type: ignore[no-untyped-def]
    """Scenario "Xuất đang tắt"."""
    from vietsub import config

    s = settings_factory(export_dir=None)
    monkeypatch.setattr(config, "get_settings", lambda: s)
    assert cli.main(["export", "--all"]) == 1
    assert "VIETSUB_EXPORT_DIR" in capsys.readouterr().err
    assert not (tmp_path / "export").exists()


@pytest.mark.parametrize("argv", [["export"], ["export", "--all", "aaaaaaaaaaa"]])
def test_export_needs_ids_xor_all(argv: list[str]) -> None:
    with pytest.raises(SystemExit) as info:
        cli.main(argv)
    assert info.value.code == 2


# --- add-cloud-dashboard 2.1: cảnh báo cấu hình R2 thiếu khi serve (D95) --------------


def test_serve_warns_on_partial_r2_config(
    settings_factory: Any, monkeypatch: pytest.MonkeyPatch, caplog: pytest.LogCaptureFixture
) -> None:
    import uvicorn

    s = settings_factory(r2_account_id="acc123", r2_access_key_id="AKID", r2_bucket="vietsub")
    monkeypatch.setattr(uvicorn, "run", lambda *a, **k: None)
    with caplog.at_level("WARNING"):
        assert cli.cmd_serve(s) == 0
    assert "VIETSUB_R2_SECRET_ACCESS_KEY" in caplog.text


def test_serve_no_warning_without_r2_config(
    settings: Settings, monkeypatch: pytest.MonkeyPatch, caplog: pytest.LogCaptureFixture
) -> None:
    import uvicorn

    monkeypatch.setattr(uvicorn, "run", lambda *a, **k: None)
    with caplog.at_level("WARNING"):
        assert cli.cmd_serve(settings) == 0
    assert "R2" not in caplog.text


def test_serve_warns_without_extension_id(
    settings_factory: Any, monkeypatch: pytest.MonkeyPatch, caplog: pytest.LogCaptureFixture
) -> None:
    """remove-glossary-add-word-lookup D125: thiếu ID thì tab Dịch vụ AI và tra từ luôn 403 — báo ngay khi serve."""
    import uvicorn

    monkeypatch.setattr(uvicorn, "run", lambda *a, **k: None)
    with caplog.at_level("WARNING"):
        assert cli.cmd_serve(settings_factory(extension_id="")) == 0
    assert "VIETSUB_EXTENSION_ID" in caplog.text
    caplog.clear()
    with caplog.at_level("WARNING"):
        assert cli.cmd_serve(settings_factory(extension_id="abcdefghijklmnopabcdefghijklmnop")) == 0
    assert "VIETSUB_EXTENSION_ID" not in caplog.text


def test_serve_warns_when_env_file_missing(
    settings: Settings, monkeypatch: pytest.MonkeyPatch, caplog: pytest.LogCaptureFixture, tmp_path: Path
) -> None:
    """Worktree mới không có `server/.env` (gitignore) → server chạy thiếu key/ID mà không ai biết."""
    import uvicorn

    from vietsub import config

    monkeypatch.setattr(uvicorn, "run", lambda *a, **k: None)
    missing = tmp_path / "server" / "env-file"
    monkeypatch.setattr(config, "ENV_FILE", missing)
    with caplog.at_level("WARNING"):
        assert cli.cmd_serve(settings) == 0
    assert str(missing) in caplog.text and "worktree" in caplog.text
    caplog.clear()
    missing.parent.mkdir()
    missing.write_text("")
    with caplog.at_level("WARNING"):
        assert cli.cmd_serve(settings) == 0
    assert str(missing) not in caplog.text


@pytest.mark.parametrize(("where", "warned"), [("store", False), ("env", False), (None, True), ("broken", True)])
def test_serve_warns_without_google_key(
    settings_factory: Any, monkeypatch: pytest.MonkeyPatch, caplog: pytest.LogCaptureFixture,
    where: str | None, warned: bool,
) -> None:
    """add-voice-sub 2.6: một dòng khi không có key Google ở cả kho key lẫn `.env`; kho lỗi vẫn chạy server."""
    import uvicorn
    from pydantic import SecretStr

    from vietsub import key_store

    class Broken(key_store.MemoryKeyStore):
        def get(self, provider: str) -> SecretStr | None:
            raise key_store.KeyStoreError("kho đang khoá")

    store = Broken() if where == "broken" else key_store.MemoryKeyStore()
    if where == "store":
        store.set("google", SecretStr("test-google-SECRET123"), "t")
    env = {"google_tts_api_key": SecretStr("test-google-SECRET123")} if where == "env" else {}
    monkeypatch.setattr(key_store, "make_key_store", lambda s: store)
    served: list[Any] = []
    monkeypatch.setattr(uvicorn, "run", lambda app, **k: served.append(app))
    with caplog.at_level("WARNING"):
        assert cli.cmd_serve(settings_factory(extension_id="abcdefghijklmnopabcdefghijklmnop", **env)) == 0
    lines = [r.getMessage() for r in caplog.records if "Voice sub" in r.getMessage()]
    assert len(lines) == int(warned)
    if warned:
        assert "GOOGLE_TTS_API_KEY" in lines[0] and "Dịch vụ AI" in lines[0] and "\n" not in lines[0]
    assert "SECRET123" not in caplog.text
    assert len(served) == 1 and served[0].state.key_store is store


# --- add-cloud-dashboard 5.1: vietsub push (D90) ---------------------------------------

A_ID = "abc123def45"
B_ID = "xyz987uvw65"


def _push_env(settings_factory: Any, monkeypatch: pytest.MonkeyPatch, **store_kw: Any) -> tuple[Settings, Any]:
    from tests.test_cloud import R2, FakeStore
    from vietsub import cloud

    s = settings_factory(**R2)
    monkeypatch.setattr(config, "get_settings", lambda: s)
    store = FakeStore(**store_kw)
    monkeypatch.setattr(cloud, "cloud_store", lambda _: store)
    return s, store


def test_push_all_pushes_done_videos_and_full_index(
    settings_factory: Any, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    import json

    from tests.test_cloud import SECRET, translated
    from vietsub.cache import VideoCache

    s, store = _push_env(settings_factory, monkeypatch)
    translated(s, A_ID)
    VideoCache(s.cache_dir, B_ID).dir.mkdir(parents=True)  # dở dang
    store.puts.clear()
    assert cli.main(["push", "--all"]) == 0
    out = capsys.readouterr()
    assert store.keys == [f"videos/{A_ID}/cues.json", f"videos/{A_ID}/en.srt", f"videos/{A_ID}/vi.srt",
                          "index.json"]
    index = json.loads(store.last("index.json")["data"])
    assert sorted(v["video_id"] for v in index["videos"]) == [A_ID, B_ID]
    assert "Đã đồng bộ 1 video" in out.out
    assert SECRET not in out.out + out.err


def test_push_includes_fresh_voice_track(
    settings_factory: Any, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    """Scenario "Video có file giọng": bốn file, không gọi dịch vụ đọc."""
    from tests.test_cloud import translated
    from tests.test_voice_track import write_track
    from vietsub import voice

    s, store = _push_env(settings_factory, monkeypatch)
    write_track(translated(s, A_ID))
    store.puts.clear()
    monkeypatch.setattr(voice, "synthesize", lambda *a, **k: pytest.fail("không được gọi dịch vụ đọc"))
    assert cli.main(["push", A_ID]) == 0
    assert store.keys == [f"videos/{A_ID}/{name}" for name in ("cues.json", "en.srt", "vi.srt", "vi.ogg")] + ["index.json"]


def test_push_untranslated_id_fails(
    settings_factory: Any, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    _, store = _push_env(settings_factory, monkeypatch)
    assert cli.main(["push", B_ID]) == 1
    err = capsys.readouterr().err
    assert B_ID in err and "cues.json" in err
    assert store.keys == ["index.json"]


def test_push_disabled_sends_nothing(
    settings: Settings, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    from vietsub import cloud

    monkeypatch.setattr(cloud, "cloud_store", lambda _: pytest.fail("không được tạo store"))
    assert cli.main(["push", "--all"]) == 1
    err = capsys.readouterr().err
    for name in ("VIETSUB_R2_ACCOUNT_ID", "VIETSUB_R2_ACCESS_KEY_ID", "VIETSUB_R2_SECRET_ACCESS_KEY",
                 "VIETSUB_R2_BUCKET"):
        assert name in err


def test_push_partial_config_names_missing(
    settings_factory: Any, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    s = settings_factory(r2_account_id="acc123", r2_access_key_id="AKID", r2_bucket="vietsub")
    assert cli.cmd_push(s, [], all_videos=True) == 1
    err = capsys.readouterr().err
    assert "VIETSUB_R2_SECRET_ACCESS_KEY" in err and "VIETSUB_R2_BUCKET" not in err


def test_push_store_error_on_one_video_continues(
    settings_factory: Any, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    from tests.test_cloud import translated

    s, store = _push_env(settings_factory, monkeypatch)
    translated(s, A_ID)
    translated(s, B_ID)
    store.puts.clear()
    real_put = store.put

    def flaky(key: str, data: bytes, **kw: Any) -> None:
        if key.startswith(f"videos/{A_ID}/"):
            raise RuntimeError("AccessDenied")
        real_put(key, data, **kw)

    store.put = flaky  # type: ignore[method-assign]
    assert cli.main(["push", "--all"]) == 1
    out = capsys.readouterr()
    assert A_ID in out.err and "AccessDenied" in out.err
    assert f"videos/{B_ID}/vi.srt" in store.keys and store.keys[-1] == "index.json"
    assert "Đã đồng bộ 1 video" in out.out


def test_push_requires_ids_or_all() -> None:
    with pytest.raises(SystemExit):
        cli.main(["push"])
    with pytest.raises(SystemExit):
        cli.main(["push", "--all", A_ID])


# --- remove-glossary-add-word-lookup 2.7: `vietsub cleanup-glossary` (D121) ---------------------

CLEAN_IDS = ["aaaaaaaaaaa", "bbbbbbbbbbb", "ccccccccccc"]


def _legacy_cache(settings: Settings, tmp_path: Any) -> tuple[Any, dict[str, bytes]]:
    """3 video có glossary_llm.json + file khác, 1 video không có, file ghi đè cũ."""
    for vid in [*CLEAN_IDS, "ddddddddddd"]:
        d = settings.cache_dir / vid
        d.mkdir(parents=True)
        for name in ("meta.json", "translation.json", "cues.json", "sentences.json"):
            (d / name).write_text(f'{{"{name}": "{vid}"}}', encoding="utf-8")
        if vid != "ddddddddddd":
            (d / "glossary_llm.json").write_text('{"summary": "s", "terms": []}', encoding="utf-8")
    overrides = tmp_path / "glossary_overrides.yaml"
    overrides.write_text("loss: hàm mất mát\n", encoding="utf-8")
    (settings.allowlist_path).write_text("- internet\n", encoding="utf-8")
    others = {str(p): p.read_bytes() for p in settings.cache_dir.rglob("*")
              if p.is_file() and p.name != "glossary_llm.json"}
    others[str(settings.allowlist_path)] = settings.allowlist_path.read_bytes()
    return overrides, others


def test_cleanup_dry_run_deletes_nothing(settings: Settings, tmp_path: Any,
                                         capsys: pytest.CaptureFixture[str]) -> None:
    """Scenario "Xem trước"."""
    overrides, _ = _legacy_cache(settings, tmp_path)
    assert cli.cmd_cleanup_glossary(settings, dry_run=True, overrides_path=overrides) == 0
    out = capsys.readouterr().out
    for vid in CLEAN_IDS:
        assert str(settings.cache_dir / vid / "glossary_llm.json") in out
    assert str(overrides) in out and "Sẽ xoá 4 file" in out
    assert overrides.exists() and len(list(settings.cache_dir.rglob("glossary_llm.json"))) == 3


def test_cleanup_deletes_only_glossary_files_and_is_idempotent(
    settings: Settings, tmp_path: Any, capsys: pytest.CaptureFixture[str]
) -> None:
    """Scenario "Xoá thật" + "Chạy lại"."""
    overrides, others = _legacy_cache(settings, tmp_path)
    assert cli.cmd_cleanup_glossary(settings, overrides_path=overrides) == 0
    assert "Đã xoá 4 file." in capsys.readouterr().out
    assert list(settings.cache_dir.rglob("glossary_llm.json")) == [] and not overrides.exists()
    assert {k: open(k, "rb").read() for k in others} == others  # mọi file khác còn nguyên

    assert cli.cmd_cleanup_glossary(settings, overrides_path=overrides) == 0
    assert "Đã xoá 0 file." in capsys.readouterr().out


def test_cleanup_keeps_old_subs_readable(settings: Settings, tmp_path: Any) -> None:
    """Sau khi dọn, phụ đề cũ vẫn lấy được với `stale_from` = translation."""
    from vietsub.cache import VideoCache

    cli.cmd_run(settings, VID, llm=FakeLLM(Responder()), source=CountingSource(5))
    cache = VideoCache(settings.cache_dir, VID)
    cache.step_path("summary").unlink()  # giả lập cache cũ: có glossary_llm.json, chưa có summary.json
    cache.path("glossary_llm.json").write_text('{"summary": "s", "terms": []}', encoding="utf-8")
    cues = cache.step_path("cues").read_bytes()
    assert cli.cmd_cleanup_glossary(settings, overrides_path=tmp_path / "none.yaml") == 0
    assert cache.step_path("cues").read_bytes() == cues
    assert cache.stale_from(settings) == "translation"


# --- remove-glossary-add-word-lookup 2.8: `vietsub refresh-stale` (D123) ------------------------

STALE_IDS = ["aaaaaaaaaaa", "bbbbbbbbbbb", "ccccccccccc"]


def _stale_videos(settings: Settings) -> None:
    """3 video đã dịch rồi bị coi là cũ từ `translation` (thiếu summary.json), 1 video còn mới."""
    from vietsub.cache import VideoCache

    for vid in [*STALE_IDS, "ddddddddddd"]:
        cli.run_pipeline(settings, vid, llm=FakeLLM(Responder()), source=CountingSource(5))
    for vid in STALE_IDS:
        VideoCache(settings.cache_dir, vid).step_path("summary").unlink()


class FakeRun:
    def __init__(self, fail: set[str] | None = None) -> None:
        self.calls: list[str] = []
        self.fail = fail or set()

    def __call__(self, settings: Settings, video_id: str) -> Any:
        self.calls.append(video_id)
        if video_id in self.fail:
            raise RuntimeError("hết quota")
        return cli.run_pipeline(settings, video_id, llm=FakeLLM(Responder()),
                                source=ExplodingClient("yt"))  # type: ignore[arg-type]


def test_refresh_dry_run_lists_costs_and_runs_nothing(settings: Settings,
                                                     capsys: pytest.CaptureFixture[str]) -> None:
    """Scenario "Xem trước chi phí": chi phí ước tính = chi phí mô hình trong meta.json."""
    from vietsub.cache import VideoCache
    from vietsub.cost import load_pricing, token_cost

    _stale_videos(settings)
    run = FakeRun()
    asked: list[str] = []
    assert cli.cmd_refresh_stale(settings, dry_run=True, run=run, ask=asked.append) == 0
    out = capsys.readouterr().out
    assert run.calls == [] and asked == []
    meta = VideoCache(settings.cache_dir, STALE_IDS[0]).load_meta()
    each = token_cost(cli.model_usage(meta), meta.model or "", load_pricing())
    assert each > 0
    for vid in STALE_IDS:
        assert vid in out and f"${each:>8.4f}" in out
    assert "ddddddddddd" not in out
    assert f"Tổng: 3 video, ước tính ≈ ${3 * each:.4f}" in out
    assert out.count("translation") == 3


def test_refresh_not_confirmed_runs_nothing(settings: Settings) -> None:
    """Scenario "Không xác nhận"."""
    _stale_videos(settings)
    for answer in ("n", "", "yes", "Y es"):
        run = FakeRun()
        assert cli.cmd_refresh_stale(settings, run=run, ask=lambda _q, a=answer: a) == 0
        assert run.calls == []


def test_refresh_one_failure_continues(settings: Settings, capsys: pytest.CaptureFixture[str]) -> None:
    """Scenario "Một video lỗi": video 1 và 3 làm mới, in 2 thành công 1 lỗi kèm lý do."""
    from vietsub.cache import VideoCache

    _stale_videos(settings)
    run = FakeRun(fail={STALE_IDS[1]})
    assert cli.cmd_refresh_stale(settings, run=run, ask=lambda _q: "y") == 1
    assert run.calls == STALE_IDS
    out = capsys.readouterr().out
    assert "2 thành công, 1 lỗi" in out and f"{STALE_IDS[1]}: hết quota" in out
    assert VideoCache(settings.cache_dir, STALE_IDS[0]).stale_from(settings) is None
    assert VideoCache(settings.cache_dir, STALE_IDS[1]).stale_from(settings) == "translation"
    assert VideoCache(settings.cache_dir, STALE_IDS[2]).stale_from(settings) is None


def test_refresh_yes_skips_question(settings: Settings) -> None:
    _stale_videos(settings)
    run = FakeRun()

    def never(_q: str) -> str:
        raise AssertionError("không được hỏi khi có --yes")

    assert cli.cmd_refresh_stale(settings, yes=True, run=run, ask=never) == 0
    assert run.calls == STALE_IDS


def test_refresh_estimate_adds_audio_for_source_and_zero_for_cues(settings: Settings) -> None:
    from vietsub.cost import load_pricing
    from vietsub.models import Meta, Usage

    pricing = load_pricing()
    meta = Meta(model="gpt-5.4-mini", audio_minutes=10.0, transcriber="deepgram/nova-3",
                step_usage={"summary": Usage(tokens_in=1_000_000), "review": Usage(tokens_in=9_000_000),
                            "translation_next": Usage(tokens_in=9_000_000)})
    model_only = cli.estimate_refresh(meta, "translation", settings, pricing)
    assert model_only == pytest.approx(pricing.models["gpt-5.4-mini"].input)  # không gồm "review"
    assert cli.estimate_refresh(meta, "source", settings, pricing) == pytest.approx(
        model_only + 10 * pricing.transcription["deepgram/nova-3"])
    assert cli.estimate_refresh(meta, "cues", settings, pricing) == 0.0


def test_refresh_nothing_stale(settings: Settings, capsys: pytest.CaptureFixture[str]) -> None:
    run = FakeRun()
    assert cli.cmd_refresh_stale(settings, run=run, ask=lambda _q: "y") == 0
    assert "Không có video nào có phụ đề cũ." in capsys.readouterr().out and run.calls == []


def test_cli_uses_keychain_before_env(settings_factory: Any, monkeypatch: pytest.MonkeyPatch) -> None:
    """Lệnh dòng lệnh dùng cùng thứ tự Keychain → `.env` (D117)."""
    from pydantic import SecretStr

    from vietsub import cli, key_store
    from vietsub.key_store import MemoryKeyStore

    store = MemoryKeyStore()
    store.set("deepgram", SecretStr("dg-chain"), "t")
    monkeypatch.setattr(key_store, "make_key_store", lambda s: store)
    s = cli.with_keys(settings_factory(deepgram_api_key=SecretStr("dg-env")))
    assert s.provider_key("deepgram") == "dg-chain"
    assert s.provider_key("whisper") is not None  # OPENAI_API_KEY giả của conftest vẫn dùng được


def test_cli_applies_chosen_transcriber(settings: Settings, monkeypatch: pytest.MonkeyPatch) -> None:
    """Scenario "Lệnh dòng lệnh" (add-transcriber-picker D211): `run` và `refresh-stale` dùng lựa chọn trong popup."""
    from vietsub.user_settings import save_transcriber

    default = ["deepgram", "revai", "assemblyai", "whisper"]
    assert cli.with_keys(settings).transcribe_providers == default
    save_transcriber(settings, "assemblyai")
    chosen = ["assemblyai", "deepgram", "revai", "whisper"]
    assert cli.with_keys(settings).transcribe_providers == chosen
    assert settings.transcribe_providers == default

    seen: list[list[str]] = []
    for name in ("cmd_run", "cmd_refresh_stale"):
        monkeypatch.setattr(cli, name, lambda s, *_, **__: (seen.append(s.transcribe_providers), 0)[1])
    assert cli.main(["run", VID]) == 0 and cli.main(["refresh-stale", "--dry-run"]) == 0
    assert seen == [chosen, chosen]


# --- output UTF-8 (add-cross-platform-key-store D144) ------------------------------------------


@pytest.mark.parametrize("argv", [["--help"], ["review", "https://example.com/không-phải-video"]],
                         ids=["stdout", "stderr"])
def test_cli_prints_vietnamese_when_default_encoding_is_not_utf8(argv: list[str]) -> None:
    """Scenario "Chuyển hướng output trên Windows"."""
    import os
    import subprocess
    import sys

    env = {**os.environ, "PYTHONUTF8": "0", "PYTHONIOENCODING": "cp1252"}
    done = subprocess.run([sys.executable, "-m", "vietsub.cli", *argv], env=env, capture_output=True, timeout=60)
    assert done.returncode == (0 if argv == ["--help"] else 2), done.stderr.decode("utf-8", "replace")
    out = (done.stdout if argv == ["--help"] else done.stderr).decode("utf-8")
    assert ("phụ đề tiếng Việt" in out) if argv == ["--help"] else ("Lỗi:" in out)
