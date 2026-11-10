from __future__ import annotations

from typing import Any

import pytest

from tests.fakes import ExplodingClient, FakeLLM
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
