"""Mô hình dữ liệu cảnh báo và job (task 1.1, design D27, D32)."""

from __future__ import annotations

from pathlib import Path

from vietsub.models import GlossaryWarning, JobStatus, Meta, TranslationWarning, VideoResult

OLD_META = {
    "model": "gpt-5.4-mini", "source": "manual_subs", "tokens_in": 10, "cost_usd": 0.01,
    "warnings": [{"type": "missing_term", "id": 3, "terms": ["loss"], "ratio": None},
                 {"type": "length_ratio", "id": 4, "terms": None, "ratio": 0.4}],
    "pipeline_version": 2, "step_keys": {}, "step_usage": {},
}


def test_old_meta_still_valid() -> None:
    meta = Meta.model_validate(OLD_META)
    assert meta.glossary_warnings == []
    assert meta.review_open == 0
    assert meta.warnings[0].words is None and meta.warnings[0].label is None


def test_old_cues_json_still_valid() -> None:
    result = VideoResult.model_validate({"video_id": "abcdefghijk", "glossary": [], "cues": [],
                                         "meta": OLD_META})
    assert result.meta.warnings[1].ratio == 0.4


def test_new_fields_round_trip() -> None:
    meta = Meta(
        warnings=[
            TranslationWarning(type="english_word", id=152, words=["parameters", "linear layer"],
                               actions=["translate", "glossary"]),
            TranslationWarning(type="foreign_script", id=7, words=["منط"]),
            TranslationWarning(type="speaker_label", id=9, label="SARA BEERY:"),
        ],
        glossary_warnings=[GlossaryWarning(term="sigmoid", reasons=["self_term"], words=["sigmoid"])],
        review_open=4,
    )
    again = Meta.model_validate(meta.model_dump(mode="json"))
    assert again == meta


def test_job_status_defaults_and_result() -> None:
    old = JobStatus.model_validate({"job_id": "j", "video_id": "v", "status": "queued"})
    assert old.kind == "translate" and old.result is None
    job = JobStatus(job_id="j", video_id="v", status="done", kind="suggest",
                    result={"items": [{"en": "linear layer", "vi": "lớp tuyến tính"}]})
    assert JobStatus.model_validate(job.model_dump(mode="json")) == job


# --- align-cue-timing 2.1: Word, `words` tuỳ chọn (D67) ------------------------------------

from pathlib import Path as _Path  # noqa: E402

from vietsub.cache import atomic_write_json as _write  # noqa: E402
from vietsub.models import Segment as _Seg, Sentence as _Sent, Word  # noqa: E402

_FIX = _Path(__file__).parent / "fixtures"


def test_cache_without_words_is_byte_identical(tmp_path: _Path) -> None:
    """Đọc rồi ghi lại source.json/sentences.json của fixture thật → giống hệt từng byte."""
    import json

    for name, model in [("golden_6FkRvTtUc-o_source.json", _Seg),
                        ("golden_6FkRvTtUc-o_sentences.json", _Sent)]:
        original = (_FIX / name).read_bytes()
        items = [model.model_validate(x) for x in json.loads(original)]
        _write(tmp_path / name, items)
        assert (tmp_path / name).read_bytes() == original, name


def test_words_written_when_present() -> None:
    seg = _Seg(start=0.0, end=1.0, text="Hi.", words=[Word(text="Hi.", start=0.1, end=0.4)])
    assert seg.model_dump(mode="json") == {
        "start": 0.0, "end": 1.0, "text": "Hi.",
        "words": [{"text": "Hi.", "start": 0.1, "end": 0.4, "timed": True}],
    }
    assert _Seg.model_validate(seg.model_dump(mode="json")) == seg
    assert "words" not in _Sent(id=1, start=0, end=1, text="x").model_dump()


# --- add-transcribe-providers 1.2: dịch vụ transcription trong meta (D103) -------------------


def test_old_meta_without_transcriber_fields_is_valid() -> None:
    meta = Meta.model_validate({**OLD_META, "source": "transcribed", "audio_minutes": 15.0})
    assert meta.transcriber is None
    assert meta.transcriber_skipped == []


def test_transcriber_fields_round_trip(tmp_path: Path) -> None:
    import pytest
    from pydantic import ValidationError

    from vietsub.cache import VideoCache
    from vietsub.models import SkippedTranscriber

    meta = Meta(source="transcribed", transcriber="revai/machine", transcriber_skipped=[
        SkippedTranscriber(provider="deepgram", reason="no_credit"),
    ])
    cache = VideoCache(tmp_path, "abcdefghijk")
    cache.save_meta(meta)
    again = cache.load_meta()
    assert again == meta
    assert again.model_dump(mode="json")["transcriber_skipped"] == [
        {"provider": "deepgram", "reason": "no_credit"}]
    with pytest.raises(ValidationError):
        SkippedTranscriber(provider="deepgram", reason="timeout")  # type: ignore[arg-type]
