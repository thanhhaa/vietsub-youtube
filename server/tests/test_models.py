"""Mô hình dữ liệu cảnh báo và job (task 1.1, design D27, D32)."""

from __future__ import annotations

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
