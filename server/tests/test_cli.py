from __future__ import annotations

from typing import Any

import pytest

from tests.fakes import ExplodingClient, FakeLLM  # noqa: F401
from tests.test_pipeline import CountingSource, Responder
from vietsub import cli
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
