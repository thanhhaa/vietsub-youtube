"""Dịch lại câu đã chọn và báo cáo kiểm tra (task 6.2, design D33; D115, D116)."""

from __future__ import annotations

import hashlib
from pathlib import Path

import pytest

from tests.fakes import ExplodingClient, FakeLLM, LLMCall
from tests.test_pipeline import VID, CountingSource, ParamsResponder, _items
from vietsub.cache import VideoCache
from vietsub.config import Settings
from vietsub.cost import load_pricing, token_cost
from vietsub.models import Usage, VideoResult
from vietsub.pipeline import load_translation, run_pipeline
from vietsub.review_actions import build_report, retranslate
from vietsub.translate import TranslationError, TranslationOut


def sha(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


@pytest.fixture
def translated(settings: Settings) -> VideoCache:
    """Video 10 câu đã dịch; câu 5 giữ "parameters" ngoài danh sách giữ nguyên."""
    return run_pipeline(settings, VID, llm=FakeLLM(ParamsResponder()), source=CountingSource(10)).cache


def fixed(call: LLMCall) -> dict:
    return {"items": [{"id": i["id"], "vi": f"Dòng {i['id']} có các tham số, loss và gradient descent."}
                      for i in _items(call)]}


# --- 6.2 dịch lại -------------------------------------------------------------------------


def test_retranslate_sentence_with_english_word(settings: Settings, translated: VideoCache) -> None:
    before = load_translation(translated)
    meta0 = translated.load_meta()
    fake = FakeLLM(fixed)
    cost = retranslate(settings, VID, [5], llm=fake)

    assert len(fake.calls) == 1 and fake.calls[0].schema is TranslationOut
    content = fake.calls[0].messages[-1]["content"]
    assert [i["id"] for i in _items(fake.calls[0])] == [5]
    assert "## Lưu ý khi dịch lại" in content and "«parameters»" in content
    assert "## Ngữ cảnh trước" in content and "Line 3 uses" in content  # cùng ngữ cảnh như lần đầu
    assert fake.calls[0].cache_key == f"vietsub-translate-{VID}"

    after = load_translation(translated)
    assert after[5] == "Dòng 5 có các tham số, loss và gradient descent."
    assert {k: v for k, v in after.items() if k != 5} == {k: v for k, v in before.items() if k != 5}

    meta = translated.load_meta()
    expected = token_cost(fake.usage, settings.translate_model, load_pricing())
    assert cost == pytest.approx(expected, abs=1e-6)
    assert meta.cost_usd - meta0.cost_usd == pytest.approx(expected, abs=1e-5)
    assert meta.step_usage["translation"].tokens_in == meta0.step_usage["translation"].tokens_in + 100
    assert not [w for w in meta.warnings if w.type == "english_word"]

    cues = VideoResult.model_validate_json(translated.step_path("cues").read_text(encoding="utf-8"))
    assert any("tham số" in c.vi for c in cues.cues)
    assert "tham số" in translated.path("vi.srt").read_text(encoding="utf-8")


def test_pipeline_after_retranslate_reruns_nothing(settings: Settings, translated: VideoCache) -> None:
    retranslate(settings, VID, [5], llm=FakeLLM(fixed))
    cues_before = translated.step_path("cues").read_text(encoding="utf-8")
    result = run_pipeline(settings, VID, llm=ExplodingClient("llm"), source=ExplodingClient("yt"))  # type: ignore[arg-type]
    assert result.run_usage == Usage()
    after = VideoResult.model_validate_json(translated.step_path("cues").read_text(encoding="utf-8"))
    assert after.cues == VideoResult.model_validate_json(cues_before).cues
    assert load_translation(translated)[5].startswith("Dòng 5 có các tham số")


def test_retranslate_invalid_keeps_old_and_names_sentence(settings: Settings,
                                                           translated: VideoCache) -> None:
    before = load_translation(translated)
    fake = FakeLLM(lambda call: {"items": [{"id": i["id"], "vi": " "} for i in _items(call)]})
    with pytest.raises(TranslationError, match="câu 5–5"):
        retranslate(settings, VID, [5], llm=fake)
    assert len(fake.calls) == 1 + settings.max_retries
    assert load_translation(translated) == before
    # chi phí các lần thử vẫn được tính
    assert translated.load_meta().step_usage["translation"].tokens_in >= 100 * len(fake.calls)


def test_retranslate_partial_failure_keeps_successful_chunk(settings_factory, tmp_path) -> None:  # type: ignore[no-untyped-def]
    s = settings_factory(chunk_size=1)
    run_pipeline(s, VID, llm=FakeLLM(ParamsResponder()), source=CountingSource(10))

    def respond(call: LLMCall) -> dict:
        return {"items": [{"id": i["id"], "vi": "" if i["id"] == 7 else f"Mới {i['id']} loss gradient descent."}
                          for i in _items(call)]}

    with pytest.raises(TranslationError, match="câu 7"):
        retranslate(s, VID, [5, 7], llm=FakeLLM(respond))
    tr = load_translation(VideoCache(s.cache_dir, VID))
    assert tr[5] == "Mới 5 loss gradient descent." and tr[7].startswith("Dòng 7")
    cues = VideoResult.model_validate_json(VideoCache(s.cache_dir, VID).step_path("cues").read_text(encoding="utf-8"))
    assert any(c.vi.startswith("Mới 5") for c in cues.cues)


def test_retranslate_unknown_id(settings: Settings, translated: VideoCache) -> None:
    with pytest.raises(ValueError, match="999"):
        retranslate(settings, VID, [5, 999], llm=ExplodingClient("llm"))  # type: ignore[arg-type]
    with pytest.raises(ValueError):
        retranslate(settings, VID, [], llm=ExplodingClient("llm"))  # type: ignore[arg-type]


def test_report_and_estimate_read_only(settings: Settings, translated: VideoCache) -> None:
    files = sorted(translated.dir.iterdir())
    stamps = {p: p.stat().st_mtime_ns for p in files}
    report = build_report(settings, VID)
    assert sorted(translated.dir.iterdir()) == files
    assert all(p.stat().st_mtime_ns == stamps[p] for p in files)
    row = next(r for r in report.sentences if r.id == 5)
    assert row.issues[0].key == "english_word:5:parameters" and row.start == 12.0
    assert report.estimate is not None and report.estimate.retranslate_per_sentence_usd > 0
    dumped = report.model_dump()
    for gone in ("glossary", "excluded", "conflicts"):
        assert gone not in dumped
    assert all("terms" not in i for r in dumped["sentences"] for i in r["issues"])


def test_retranslate_keeps_allowlist_word(settings: Settings, translated: VideoCache) -> None:
    """Scenario "Thêm từ vào danh sách cho phép sau khi dịch": lần dịch lại sau đó đánh dấu từ mới phải giữ."""
    settings.allowlist_path.write_text("- uses\n", encoding="utf-8")
    assert translated.stale_from(settings) is None
    fake = FakeLLM(fixed)
    retranslate(settings, VID, [5], llm=fake)
    assert _items(fake.calls[0])[0]["terms"] == ["uses", "loss", "gradient descent"]


def test_report_uses_auto_terms_and_allowlist(settings: Settings, translated: VideoCache) -> None:
    """Scenario "Cho phép một từ thấy ngay trong danh sách"; danh sách tự động là ngoại lệ."""
    before = build_report(settings, VID)
    assert [i.words for r in before.sentences for i in r.issues] == [["parameters"]]
    settings.allowlist_path.write_text("- parameters\n", encoding="utf-8")
    after = build_report(settings, VID)
    assert after.sentences == [] and after.open == 0 and after.allowlist == ["parameters"]
    assert "video" in after.builtin_allow and after.builtin_allow == sorted(after.builtin_allow)


# --- add-cloud-dashboard 4.1: đồng bộ sau khi dịch lại (D88) ----------------------------


def test_retranslate_syncs_after_meta_saved(settings: Settings, translated: VideoCache,
                                            monkeypatch: pytest.MonkeyPatch) -> None:
    from tests.test_pipeline import record_sync

    before = translated.load_meta().review_open
    calls = record_sync(monkeypatch)
    retranslate(settings, VID, [5], llm=FakeLLM(fixed))
    after = translated.load_meta().review_open
    assert after != before
    assert len(calls) == 1 and calls[0]["review_open"] == after and calls[0]["stale_from"] is None


def test_retranslate_partial_failure_syncs_before_raising(settings_factory, monkeypatch) -> None:  # type: ignore[no-untyped-def]
    from tests.test_pipeline import record_sync

    s = settings_factory(chunk_size=1)
    run_pipeline(s, VID, llm=FakeLLM(ParamsResponder()), source=CountingSource(10))
    calls = record_sync(monkeypatch)

    def respond(call: LLMCall) -> dict:
        return {"items": [{"id": i["id"], "vi": "" if i["id"] == 7 else f"Mới {i['id']} loss gradient descent."}
                          for i in _items(call)]}

    with pytest.raises(TranslationError):
        retranslate(s, VID, [5, 7], llm=FakeLLM(respond))
    assert len(calls) == 1 and calls[0]["has_cues"]


@pytest.mark.parametrize("left", [{}, {"1": "Còn một câu."}])
def test_retranslate_refuses_incomplete_translation(settings: Settings, translated: VideoCache, left: dict) -> None:
    """fix-job-failure-handling D166: dựng lại cue từ bản dịch thiếu câu sẽ làm trống phụ đề."""
    translated.write_step("translation", left)
    before = sha(translated.step_path("cues"))
    with pytest.raises(ValueError, match="chưa đủ câu.*Làm mới"):
        retranslate(settings, VID, [5], llm=ExplodingClient("llm"))  # type: ignore[arg-type]
    assert sha(translated.step_path("cues")) == before
