from __future__ import annotations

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


# --- 8.2 --force, reglossary, serve ---------------------------------------------


def test_help_lists_four_commands(capsys: pytest.CaptureFixture[str]) -> None:
    with pytest.raises(SystemExit):
        cli.main(["--help"])
    out = capsys.readouterr().out
    for name in ("run", "review", "reglossary", "serve"):
        assert name in out


@pytest.mark.parametrize(("argv", "expected"), [
    (["run", VID], None),
    (["run", VID, "--force"], "glossary"),
    (["run", "--force", "--", VID], "glossary"),
    (["run", VID, "--force=translation"], "translation"),
    (["run", VID, "--force", "cues"], "cues"),
])
def test_run_force_parsing(monkeypatch: pytest.MonkeyPatch, argv: list[str], expected: str | None) -> None:
    seen: dict[str, Any] = {}
    monkeypatch.setattr(cli, "cmd_run", lambda s, vid, **k: (seen.update(k), 0)[1])
    assert cli.main(argv) == 0
    assert seen["force"] == expected


def test_run_force_invalid(capsys: pytest.CaptureFixture[str]) -> None:
    with pytest.raises(SystemExit) as info:
        cli.main(["run", VID, "--force=abc"])
    assert info.value.code == 2
    assert "không hợp lệ" in capsys.readouterr().err


def test_reglossary_updates_terms_without_paid_calls(settings: Settings, capsys: pytest.CaptureFixture[str]) -> None:
    from vietsub.models import VideoResult

    cli.cmd_run(settings, VID, llm=FakeLLM(Responder()), source=CountingSource(10))
    path = settings.cache_dir / VID / "cues.json"
    before = VideoResult.model_validate_json(path.read_text(encoding="utf-8"))
    settings.overrides_path.write_text("loss: hàm đo mức sai lệch\ngradient descent: ~\n", encoding="utf-8")
    assert cli.main(["reglossary", VID]) == 0
    after = VideoResult.model_validate_json(path.read_text(encoding="utf-8"))
    assert {g.en: (g.vi, g.source) for g in after.glossary} == {"loss": ("hàm đo mức sai lệch", "override")}
    assert [(c.start, c.end, c.en, c.vi) for c in after.cues] == [(c.start, c.end, c.en, c.vi) for c in before.cues]
    assert all(c.terms in ([], ["loss"]) for c in after.cues) and any(c.terms == ["loss"] for c in after.cues)
    assert (after.meta.tokens_in, after.meta.cost_usd) == (before.meta.tokens_in, before.meta.cost_usd)
    assert "Đã áp lại glossary (1 mục)" in capsys.readouterr().out


def test_reglossary_without_cache(capsys: pytest.CaptureFixture[str]) -> None:
    assert cli.main(["reglossary", VID]) == 1
    assert "chưa có cues.json" in capsys.readouterr().err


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
