from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import pytest

from tests.conftest import SettingsFactory
from tests.fakes import ExplodingClient, FakeLLM, LLMCall
from vietsub import translate as translate_mod
from vietsub.config import Settings
from vietsub.fetch import VideoUnavailable
from vietsub.glossary import GlossaryOut
from vietsub.pipeline import PipelineError, load_translation, run_pipeline
from vietsub.transcribe import PUNCTUATION_PRIMER

VID = "abcdefghijk"


def json3(n: int) -> str:
    events = [{"tStartMs": i * 3000, "dDurationMs": 2500,
               "segs": [{"utf8": f"Line {i} uses the loss and gradient descent."}]}
              for i in range(n)]
    return json.dumps({"events": events})


class CountingSource:
    def __init__(self, n: int = 100) -> None:
        self.info_calls = 0
        self.text = json3(n)

    def extract_info(self, video_id: str) -> dict[str, Any]:
        self.info_calls += 1
        return {"title": "Optimization lecture", "duration": 300,
                "subtitles": {"en": [{"ext": "json3", "url": "u"}]}}

    def fetch_text(self, url: str) -> str:
        return self.text


def _items(call: LLMCall) -> list[dict]:
    text = call.messages[-1]["content"]
    block = text.split("## Câu cần dịch\n\n", 1)[1].split("\n\n## Ngữ cảnh sau", 1)[0]
    return json.loads(block)


class Responder:
    """Glossary + dịch; `fail_ids` → cụm chứa các id đó ném lỗi mạng (không retry)."""

    def __init__(self, fail_ids: set[int] | None = None) -> None:
        self.fail_ids = fail_ids or set()
        self.glossary_calls = 0
        self.translate_calls = 0

    def __call__(self, call: LLMCall) -> dict:
        if call.schema is GlossaryOut:
            self.glossary_calls += 1
            return {"summary": "Tối ưu hoá.", "terms": [
                {"en": "loss", "vi": "hàm mất mát", "aliases": []},
                {"en": "gradient descent", "vi": "phương pháp giảm dần độ dốc", "aliases": []},
            ]}
        self.translate_calls += 1
        items = _items(call)
        if any(i["id"] in self.fail_ids for i in items):
            raise ConnectionError("mạng chập chờn")
        return {"items": [{"id": i["id"], "vi": f"Dòng {i['id']} dùng loss và gradient descent."}
                          for i in items]}


def test_full_run_then_cached_run_makes_no_calls(settings: Settings) -> None:
    src, resp = CountingSource(), Responder()
    stages: list[str] = []
    result = run_pipeline(settings, VID, llm=FakeLLM(resp), source=src,
                          on_progress=lambda s, p: stages.append(s))
    meta = result.meta
    assert (meta.source, meta.source_lang, meta.title) == ("manual_subs", "en", "Optimization lecture")
    assert len(load_translation(result.cache)) == 100
    assert resp.glossary_calls == 1 and resp.translate_calls == 3
    assert meta.tokens_in == 4 * 100 and meta.cost_usd > 0
    assert meta.warnings == []
    assert stages[0] == "source" and stages[-1] == "done"
    assert set(meta.step_keys) == {"source", "sentences", "glossary_llm", "translation", "cues"}

    again = run_pipeline(settings, VID, llm=ExplodingClient("llm"), source=ExplodingClient("yt"))  # type: ignore[arg-type]
    assert again.meta.tokens_in == meta.tokens_in


def test_resume_after_error_in_translation(settings: Settings) -> None:
    src = CountingSource()
    first = Responder(fail_ids={50})
    with pytest.raises(PipelineError) as info:
        run_pipeline(settings, VID, llm=FakeLLM(first), source=src)
    assert info.value.stage == "translation"
    assert "translation" in str(info.value) and "mạng chập chờn" in str(info.value)
    from vietsub.cache import VideoCache
    cache = VideoCache(settings.cache_dir, VID)
    assert len(load_translation(cache)) == 40
    tokens_after_fail = cache.load_meta().tokens_in
    assert tokens_after_fail == 2 * 100  # glossary + cụm 1; lỗi mạng không có usage

    second = Responder()
    result = run_pipeline(settings, VID, llm=FakeLLM(second), source=src)
    assert src.info_calls == 1          # không fetch lại phụ đề
    assert second.glossary_calls == 0   # không tạo lại glossary
    assert second.translate_calls == 2  # chỉ cụm 2 và 3
    assert len(load_translation(result.cache)) == 100
    assert result.meta.tokens_in == tokens_after_fail + 2 * 100


def test_bad_overrides_stop_before_any_call(settings: Settings) -> None:
    settings.overrides_path.parent.mkdir(parents=True, exist_ok=True)
    settings.overrides_path.write_text("loss: hàm mất mát\nweight: [x\n", encoding="utf-8")
    llm, yt = ExplodingClient("llm"), ExplodingClient("yt")
    with pytest.raises(PipelineError) as info:
        run_pipeline(settings, VID, llm=llm, source=yt)  # type: ignore[arg-type]
    msg = str(info.value)
    assert info.value.stage == "overrides"
    assert str(settings.overrides_path) in msg and ":3:" in msg
    assert llm.calls == 0 and yt.calls == 0


def test_translate_prompt_change_reruns_translation_only(
    settings: Settings, monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    src = CountingSource(10)
    run_pipeline(settings, VID, llm=FakeLLM(Responder()), source=src)

    prompt = tmp_path / "translate.md"
    prompt.write_text(translate_mod.TRANSLATE_PROMPT.read_text(encoding="utf-8") + "\nThêm quy tắc.\n",
                      encoding="utf-8")
    monkeypatch.setattr(translate_mod, "TRANSLATE_PROMPT", prompt)
    resp = Responder()
    fake = FakeLLM(resp)
    run_pipeline(settings, VID, llm=fake, source=src)
    assert src.info_calls == 1
    assert resp.glossary_calls == 0 and resp.translate_calls == 1
    assert "Thêm quy tắc." in fake.calls[0].messages[0]["content"]


def test_overrides_change_does_not_rerun_paid_steps(settings: Settings) -> None:
    src = CountingSource(10)
    run_pipeline(settings, VID, llm=FakeLLM(Responder()), source=src)
    settings.overrides_path.write_text("loss: hàm đo sai số\n", encoding="utf-8")
    run_pipeline(settings, VID, llm=ExplodingClient("llm"), source=ExplodingClient("yt"))  # type: ignore[arg-type]


def test_overrides_in_glossary_prompt(settings: Settings) -> None:
    settings.overrides_path.parent.mkdir(parents=True, exist_ok=True)
    settings.overrides_path.write_text("loss: hàm đo sai số\n", encoding="utf-8")
    fake = FakeLLM(Responder())
    run_pipeline(settings, VID, llm=fake, source=CountingSource(10))
    assert "loss — hàm đo sai số" in fake.calls[0].text
    # glossary trong prompt dịch là bản đã trộn: ghi đè thắng
    assert "loss — hàm đo sai số" in fake.calls[1].messages[1]["content"]


def test_missing_terms_go_to_warnings(settings: Settings) -> None:
    class Lossy(Responder):
        def __call__(self, call: LLMCall) -> dict:
            out = super().__call__(call)
            if call.schema is not GlossaryOut:
                for item in out["items"]:
                    item["vi"] = f"Dòng {item['id']} dùng loss và phương pháp hạ dốc."
            return out

    resp = Lossy()
    result = run_pipeline(settings, VID, llm=FakeLLM(resp), source=CountingSource(10))
    assert resp.translate_calls == 1
    assert {(w.type, tuple(w.terms or [])) for w in result.meta.warnings} == {
        ("missing_term", ("gradient descent",))
    }
    assert len(result.meta.warnings) == 10


def test_unavailable_video_no_paid_calls(settings: Settings) -> None:
    class Private:
        def extract_info(self, video_id: str) -> dict[str, Any]:
            raise VideoUnavailable(f"Không truy cập được video {video_id}")

        def fetch_text(self, url: str) -> str:  # pragma: no cover
            raise AssertionError

    llm = ExplodingClient("llm")
    with pytest.raises(PipelineError, match="Không truy cập được video") as info:
        run_pipeline(settings, VID, llm=llm, source=Private())  # type: ignore[arg-type]
    assert info.value.stage == "source" and llm.calls == 0


def test_model_change_reruns_glossary_keeps_source(settings_factory: SettingsFactory) -> None:
    src = CountingSource(10)
    run_pipeline(settings_factory(), VID, llm=FakeLLM(Responder()), source=src)
    resp = Responder()
    run_pipeline(settings_factory(translate_model="gpt-5.4-nano"), VID, llm=FakeLLM(resp), source=src)
    assert src.info_calls == 1 and resp.glossary_calls == 1 and resp.translate_calls == 1


def test_deleted_glossary_same_output_keeps_translation(settings: Settings) -> None:
    src = CountingSource(10)
    result = run_pipeline(settings, VID, llm=FakeLLM(Responder()), source=src)
    result.cache.step_path("glossary_llm").unlink()
    resp = Responder()
    run_pipeline(settings, VID, llm=FakeLLM(resp), source=src)
    # glossary tạo lại y hệt → hash đầu vào của translation không đổi → không dịch lại (D12)
    assert resp.glossary_calls == 1 and resp.translate_calls == 0


def test_deleted_glossary_different_output_reruns_translation(settings: Settings) -> None:
    class OtherGlossary(Responder):
        def __call__(self, call: LLMCall) -> dict:
            out = super().__call__(call)
            if call.schema is GlossaryOut:
                out["terms"] = out["terms"][:1]
            return out

    src = CountingSource(10)
    result = run_pipeline(settings, VID, llm=FakeLLM(Responder()), source=src)
    result.cache.step_path("glossary_llm").unlink()
    resp = OtherGlossary()
    run_pipeline(settings, VID, llm=FakeLLM(resp), source=src)
    assert resp.glossary_calls == 1 and resp.translate_calls == 1


def test_transcribe_model_change_does_not_retranslate_manual_subs(settings_factory: SettingsFactory) -> None:
    src = CountingSource(10)
    run_pipeline(settings_factory(), VID, llm=FakeLLM(Responder()), source=src)
    resp = Responder()
    run_pipeline(settings_factory(transcribe_model="gpt-transcribe"), VID, llm=FakeLLM(resp), source=src)
    assert src.info_calls == 2                      # source chạy lại (miễn phí)
    assert resp.glossary_calls == 0 and resp.translate_calls == 0


def test_pipeline_version_bump_reruns_and_is_recorded(settings: Settings) -> None:
    from vietsub.cache import VideoCache
    from vietsub.models import PIPELINE_VERSION

    src = CountingSource(10)
    result = run_pipeline(settings, VID, llm=FakeLLM(Responder()), source=src)
    assert result.meta.pipeline_version == PIPELINE_VERSION
    cache = VideoCache(settings.cache_dir, VID)
    old = cache.load_meta()
    old.pipeline_version = PIPELINE_VERSION - 1
    old.step_keys = {k: "khoa-cu" for k in old.step_keys}
    cache.save_meta(old)
    resp = Responder()
    fake = FakeLLM(resp)
    again = run_pipeline(settings, VID, llm=fake, source=src)
    assert again.meta.pipeline_version == PIPELINE_VERSION
    assert resp.glossary_calls == 1 and resp.translate_calls == 1
    assert fake.calls[1].cache_key == f"vietsub-translate-{VID}"


def test_excluded_term_removed_from_translation_glossary(settings: Settings) -> None:
    settings.overrides_path.parent.mkdir(parents=True, exist_ok=True)
    settings.overrides_path.write_text("loss: ~\n", encoding="utf-8")
    fake = FakeLLM(Responder())
    result = run_pipeline(settings, VID, llm=fake, source=CountingSource(10))
    assert "loss\n" in fake.calls[0].text.split("KHÔNG đưa vào terms)")[1][:10]
    assert "loss —" not in fake.calls[1].messages[1]["content"]
    assert all('"loss"' not in json.dumps(_items(c)) for c in fake.calls[1:])
    # không còn cảnh báo thiếu thuật ngữ; "loss" giữ lại trong VI giờ bị báo là từ tiếng Anh (D21)
    assert {w.type for w in result.meta.warnings} == {"english_word"}
    assert all(w.words == ["loss"] and w.actions == ["translate"] for w in result.meta.warnings)


def test_rerun_replaces_usage_of_rerun_steps(settings: Settings, monkeypatch: pytest.MonkeyPatch,
                                              tmp_path: Path) -> None:
    src = CountingSource(80)  # 1 glossary + 2 cụm = 3 lần gọi × 100 token in
    first = run_pipeline(settings, VID, llm=FakeLLM(Responder()), source=src)
    assert first.meta.tokens_in == 300 and first.run_usage.tokens_in == 300
    assert first.meta.step_usage["glossary_llm"].tokens_in == 100
    assert first.meta.step_usage["translation"].tokens_in == 200

    prompt = tmp_path / "translate.md"
    prompt.write_text("prompt khác", encoding="utf-8")
    monkeypatch.setattr(translate_mod, "TRANSLATE_PROMPT", prompt)
    second = run_pipeline(settings, VID, llm=FakeLLM(Responder()), source=src)
    assert second.run_usage.tokens_in == 200          # chỉ dịch lại
    assert second.meta.tokens_in == 300               # không cộng dồn bản dịch cũ
    assert second.meta.cost_usd == pytest.approx(first.meta.cost_usd)

    cached = run_pipeline(settings, VID, llm=ExplodingClient("llm"), source=src)  # type: ignore[arg-type]
    assert cached.run_usage.tokens_in == 0 and cached.run_cost_usd == 0
    assert cached.meta.tokens_in == 300


def test_legacy_meta_without_step_usage_is_reset_on_glossary_rerun(settings: Settings) -> None:
    from vietsub.cache import VideoCache
    src = CountingSource(10)
    run_pipeline(settings, VID, llm=FakeLLM(Responder()), source=src)
    cache = VideoCache(settings.cache_dir, VID)
    meta = cache.load_meta()
    meta.step_usage = {}
    meta.tokens_in, meta.tokens_out = 99_999, 9_999
    cache.save_meta(meta)
    cache.step_path("glossary_llm").unlink()
    result = run_pipeline(settings, VID, llm=FakeLLM(Responder()), source=src)
    # meta cũ không tách được token theo bước → bỏ hết khi làm lại glossary; bản dịch giữ nguyên (cùng
    # hash đầu vào) nên chỉ còn token của glossary mới. Chỉ ảnh hưởng cache tạo trước khi có step_usage.
    assert result.meta.tokens_in == 100


# --- 6.3 chọn nguồn qua pipeline ---------------------------------------------


class AutoOnlySource(CountingSource):
    def extract_info(self, video_id: str) -> dict[str, Any]:
        self.info_calls += 1
        return {"title": "Intro to LLMs", "duration": 30, "subtitles": {},
                "automatic_captions": {"en-orig": [{"ext": "json3", "url": "auto"}]}}

    def download_audio(self, video_id: str, dest_dir: Path) -> Path:
        dest_dir.mkdir(parents=True, exist_ok=True)
        p = dest_dir / "source.webm"
        p.write_bytes(b"x")
        return p


def _audio_fakes() -> tuple[Any, Any]:
    from tests.test_transcribe import FakeTools, FakeTranscriber
    return FakeTools([30.0]), FakeTranscriber([30.0])


@pytest.mark.parametrize(
    ("allow_auto", "expected_source", "expected_lang"),
    [(False, "transcribed", None), (True, "auto_captions", "en-orig")],
)
def test_source_selection_recorded_in_meta(settings_factory: SettingsFactory, allow_auto: bool,
                                           expected_source: str, expected_lang: str | None) -> None:
    settings = settings_factory(allow_auto_captions=allow_auto)
    tools, tr = _audio_fakes()
    result = run_pipeline(settings, VID, llm=FakeLLM(Responder()), source=AutoOnlySource(5),
                          transcriber=tr, audio_tools=tools)
    assert (result.meta.source, result.meta.source_lang) == (expected_source, expected_lang)
    if expected_source == "transcribed":
        assert tr.calls == [(0, f"{PUNCTUATION_PRIMER}\nIntro to LLMs")]
        assert result.meta.audio_minutes == pytest.approx(0.5)
        assert result.meta.cost_usd > 0.003  # có phí audio
    else:
        assert tr.calls == [] and result.meta.audio_minutes == 0


def test_manual_subs_never_transcribe(settings: Settings) -> None:
    tools, tr = _audio_fakes()
    result = run_pipeline(settings, VID, llm=FakeLLM(Responder()), source=CountingSource(5),
                          transcriber=tr, audio_tools=tools)
    assert result.meta.source == "manual_subs" and tr.calls == []


def test_rerun_after_translation_error_does_not_transcribe_again(settings: Settings) -> None:
    tools, tr = _audio_fakes()
    with pytest.raises(PipelineError):
        run_pipeline(settings, VID, llm=FakeLLM(Responder(fail_ids={1})), source=AutoOnlySource(5),
                     transcriber=tr, audio_tools=tools)
    tools2, tr2 = _audio_fakes()
    resp = Responder()
    run_pipeline(settings, VID, llm=FakeLLM(resp), source=AutoOnlySource(5),
                 transcriber=tr2, audio_tools=tools2)
    assert tr2.calls == [] and resp.glossary_calls == 0


# --- 8.1 bước cues, SRT và force ------------------------------------------------

from vietsub.models import VideoResult  # noqa: E402
from vietsub.pipeline import parse_force  # noqa: E402


def test_outputs_written(settings: Settings) -> None:
    result = run_pipeline(settings, VID, llm=FakeLLM(Responder()), source=CountingSource(10))
    d = result.cache.dir
    vr = VideoResult.model_validate_json((d / "cues.json").read_text(encoding="utf-8"))
    assert vr.video_id == VID and len(vr.cues) >= 10
    assert {g.en: g.source for g in vr.glossary} == {"loss": "llm", "gradient descent": "llm"}
    assert vr.cues[0].terms == ["loss", "gradient descent"]
    assert vr.meta.source == "manual_subs" and vr.meta.tokens_in == result.meta.tokens_in
    assert (d / "vi.srt").read_text(encoding="utf-8").startswith("1\n00:00:00,000 --> ")
    assert (d / "en.srt").exists()


@pytest.mark.parametrize(("value", "expected"), [
    (None, None), (False, None), (True, "glossary"), ("", "glossary"),
    ("source", "source"), ("glossary", "glossary"), ("translation", "translation"), ("cues", "cues"),
])
def test_parse_force(value: Any, expected: str | None) -> None:
    assert parse_force(value) == expected


def test_parse_force_invalid() -> None:
    with pytest.raises(ValueError, match="không hợp lệ"):
        parse_force("abc")


def _transcribed_run(settings: Settings, **kw: Any) -> tuple[Any, Responder, Any]:
    tools, tr = _audio_fakes()
    resp = Responder()
    result = run_pipeline(settings, VID, llm=FakeLLM(resp), source=AutoOnlySource(5),
                          transcriber=tr, audio_tools=tools, **kw)
    return result, resp, tr


def test_force_default_redoes_glossary_and_translation_not_transcription(settings: Settings) -> None:
    _transcribed_run(settings)
    result, resp, tr = _transcribed_run(settings, force=parse_force(True))
    assert tr.calls == []
    assert resp.glossary_calls == 1 and resp.translate_calls == 1
    assert result.meta.audio_minutes == pytest.approx(0.5)  # phí audio vẫn thuộc kết quả


def test_force_translation_keeps_glossary(settings: Settings) -> None:
    _transcribed_run(settings)
    _, resp, tr = _transcribed_run(settings, force="translation")
    assert tr.calls == [] and resp.glossary_calls == 0 and resp.translate_calls == 1


def test_force_cues_makes_no_paid_calls(settings: Settings) -> None:
    run_pipeline(settings, VID, llm=FakeLLM(Responder()), source=CountingSource(10))
    cues_path = settings.cache_dir / VID / "cues.json"
    cues_path.write_text(cues_path.read_text(encoding="utf-8").replace('"vi": "Dòng 1', '"vi": "SỬA TAY 1'),
                         encoding="utf-8")
    result = run_pipeline(settings, VID, llm=ExplodingClient("llm"), source=ExplodingClient("yt"),  # type: ignore[arg-type]
                          force="cues")
    assert result.run_usage.tokens_in == 0
    assert "SỬA TAY" not in cues_path.read_text(encoding="utf-8")  # cue được dựng lại


def test_force_source_retranscribes(settings: Settings) -> None:
    _transcribed_run(settings)
    _, resp, tr = _transcribed_run(settings, force="source")
    assert tr.calls == [(0, f"{PUNCTUATION_PRIMER}\nIntro to LLMs")]
    assert resp.glossary_calls == 1 and resp.translate_calls == 1


def test_cached_run_refreshes_meta_in_cues_json(settings: Settings) -> None:
    run_pipeline(settings, VID, llm=FakeLLM(Responder()), source=CountingSource(10))
    settings.overrides_path.write_text("gradient descent: ~\n", encoding="utf-8")
    run_pipeline(settings, VID, llm=ExplodingClient("llm"), source=ExplodingClient("yt"))  # type: ignore[arg-type]
    vr = VideoResult.model_validate_json((settings.cache_dir / VID / "cues.json").read_text(encoding="utf-8"))
    # cue không dựng lại khi không force (ghi đè chỉ áp qua reglossary — task 8.2), nhưng meta mới nhất:
    # hết cảnh báo thiếu thuật ngữ, "gradient descent" còn trong VI bị báo là từ tiếng Anh (D21)
    assert {w.type for w in vr.meta.warnings} == {"english_word"}
    assert vr.meta.warnings[0].words == ["gradient descent"]


# --- add-translation-review 2.5: lưu kết quả phát hiện vào meta (D20, D27) ---------------


class ParamsResponder(Responder):
    """Câu 5 giữ "parameters" ngoài glossary."""

    def __call__(self, call: LLMCall) -> dict:
        out = super().__call__(call)
        if call.schema is GlossaryOut:
            return out
        for item in out["items"]:
            if item["id"] == 5:
                item["vi"] = "Dòng 5 có các parameters, loss và gradient descent."
        return out


def test_job_done_records_new_issue_types(settings: Settings) -> None:
    settings.overrides_path.write_text("loss: hàm sigmoid đo loss\n", encoding="utf-8")
    result = run_pipeline(settings, VID, llm=FakeLLM(ParamsResponder()), source=CountingSource(10))
    meta = result.meta
    found = [w for w in meta.warnings if w.type == "english_word"]
    assert [(w.id, w.words) for w in found] == [(5, ["parameters"])]
    assert [(g.term, g.reasons) for g in meta.glossary_warnings] == [
        ("loss", ["english_word", "self_term"])]
    assert meta.review_open == 2  # đếm theo mục: câu 5 + thuật ngữ "loss" (2 lý do tính 1)
    cues = VideoResult.model_validate_json(result.cache.step_path("cues").read_text(encoding="utf-8"))
    assert cues.meta.review_open == 2 and cues.meta.warnings == meta.warnings

    # bỏ qua một mục → lần ghi meta kế tiếp (reglossary) không tính mục đó
    from vietsub.pipeline import reglossary

    result.cache.set_ignored("english_word:5:parameters", True)
    assert reglossary(settings, VID).meta.review_open == 1


def test_detected_issues_cause_no_extra_calls(settings: Settings) -> None:
    resp = ParamsResponder()
    fake = FakeLLM(resp)
    result = run_pipeline(settings, VID, llm=fake, source=CountingSource(100))
    # Không có bộ phát hiện: 1 lượt glossary + 3 cụm dịch — số lần gọi giữ nguyên.
    assert len(fake.calls) == 4 and resp.translate_calls == 3
    assert any(w.type == "english_word" for w in result.meta.warnings)
    assert load_translation(result.cache)[5] == "Dòng 5 có các parameters, loss và gradient descent."


def test_broken_allowlist_stops_before_any_call(settings: Settings) -> None:
    settings.allowlist_path.write_text("- [oops\n", encoding="utf-8")
    with pytest.raises(PipelineError, match="danh sách cho phép"):
        run_pipeline(settings, VID, llm=ExplodingClient("llm"), source=ExplodingClient("yt"))  # type: ignore[arg-type]


# --- add-translation-review 3.2: tách mảnh transcription trong pipeline (D25) -----------


class InnerBoundaryTranscriber:
    """Mảnh whisper dài chứa ranh giới câu ở giữa."""

    def __init__(self) -> None:
        self.calls: list[tuple[int, str | None]] = []

    def transcribe(self, path: Path, prompt: str | None) -> Any:
        from vietsub.models import Segment
        from vietsub.transcribe import PartTranscript

        self.calls.append((int(path.stem.split("_")[1]), prompt))
        return PartTranscript(segments=[
            Segment(start=0.0, end=4.0, text="a conventional warehouse. So on wet days, we"),
            Segment(start=4.0, end=6.0, text="store the bikes there."),
        ], billed_seconds=30)


def _sentences(settings: Settings) -> list[str]:
    return [s["text"] for s in json.loads((settings.cache_dir / VID / "sentences.json").read_text())]


def test_transcribed_cache_rerun_regroups_without_transcription(
    settings_factory: SettingsFactory,
) -> None:
    from tests.test_transcribe import FakeTools

    old = settings_factory(split_transcribed_segments=False)  # hành vi trước thay đổi
    tr = InnerBoundaryTranscriber()
    run_pipeline(old, VID, llm=FakeLLM(Responder()), source=AutoOnlySource(5), transcriber=tr,
                 audio_tools=FakeTools([30.0]))
    assert _sentences(old) == ["a conventional warehouse. So on wet days, we store the bikes there."]

    new = settings_factory()
    resp = Responder()
    tools = FakeTools([30.0], silences=[])  # chỉ được đo khoảng lặng (D70), không tải/cắt audio
    result = run_pipeline(new, VID, llm=FakeLLM(resp), source=NoDownloadSource(5),
                          transcriber=ExplodingClient("transcriber"),  # type: ignore[arg-type]
                          audio_tools=tools)
    assert tools.normalized == 0 and tools.splits == 0
    assert _sentences(new) == ["a conventional warehouse.", "So on wet days, we store the bikes there."]
    assert result.meta.source == "transcribed"
    assert resp.glossary_calls == 1 and resp.translate_calls == 1  # câu đổi → dịch lại (D25)


def test_manual_subs_not_split_and_upgrade_costs_nothing(settings: Settings) -> None:
    src = CountingSource(4)
    src.text = json.dumps({"events": [
        {"tStartMs": 5000, "dDurationMs": 2000, "segs": [{"utf8": "Right. So let's begin"}]},
        {"tStartMs": 7000, "dDurationMs": 2000, "segs": [{"utf8": "with the loss."}]},
    ]})
    run_pipeline(settings, VID, llm=FakeLLM(Responder()), source=src)
    path = settings.cache_dir / VID / "sentences.json"
    before = path.read_bytes()
    assert _sentences(settings) == ["Right. So let's begin with the loss."]

    # Giả lập cache tạo trước thay đổi: khoá bước `sentences` cũ khác khoá mới.
    from vietsub.cache import VideoCache

    cache = VideoCache(settings.cache_dir, VID)
    meta = cache.load_meta()
    meta.step_keys["sentences"] = "khoa-cu"
    cache.save_meta(meta)
    run_pipeline(settings, VID, llm=ExplodingClient("llm"), source=ExplodingClient("yt"))  # type: ignore[arg-type]
    assert path.read_bytes() == before
    assert cache.load_meta().step_keys["sentences"] != "khoa-cu"


# --- align-cue-timing 1.4: đổi phiên bản bước ghép câu (D68) ---------------------


class NoDownloadSource(AutoOnlySource):
    def download_audio(self, video_id: str, dest_dir: Path) -> Path:
        raise AssertionError("không được tải lại audio")


def test_sentences_version_bump_reruns_from_sentences_without_transcription(
    settings: Settings, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Scenario "Đổi thuật toán ghép câu": không chép lời lại, không tải audio; bước ghép câu chạy lại."""
    from tests.test_transcribe import FakeTools
    from vietsub import cache as cache_mod
    from vietsub.cache import VideoCache

    _transcribed_run(settings)
    cache = VideoCache(settings.cache_dir, VID)
    old_key = cache.load_meta().step_keys["sentences"]
    monkeypatch.setitem(cache_mod.STEP_VERSIONS, "sentences", cache_mod.STEP_VERSIONS["sentences"] + 1)
    assert cache.stale_from(settings) == "sentences"

    tools = FakeTools([30.0])
    tr = ExplodingClient("transcriber")
    run_pipeline(settings, VID, llm=FakeLLM(Responder()), source=NoDownloadSource(5),
                 transcriber=tr, audio_tools=tools)  # type: ignore[arg-type]
    assert tr.calls == 0 and tools.normalized == 0 and tools.splits == 0
    assert cache.load_meta().step_keys["sentences"] not in (old_key, None)
    assert cache.stale_from(settings) is None


# --- align-cue-timing 4.2: lớp căn thời gian trong bước sentences --------------------------

FIXTURES = Path(__file__).parent / "fixtures"
REAL_VID = "29RNfxge9ws"


def _seed_transcribed_cache(settings: Settings, with_audio: bool) -> None:
    """Cache 29RNfxge9ws chép lời trước D69 (không có từ): source.json khớp khoá, chưa có bước sau."""
    from vietsub.cache import StepKeys, VideoCache
    from vietsub.models import Meta

    cache = VideoCache(settings.cache_dir, REAL_VID)
    cache.dir.mkdir(parents=True)
    cache.step_path("source").write_bytes((FIXTURES / "transcribed_29RNfxge9ws_source.json").read_bytes())
    if with_audio:
        (cache.path("audio")).mkdir()
        (cache.path("audio") / "full.ogg").write_bytes(b"o")
    meta = Meta(source="transcribed", title="t", duration=900.0)
    meta.step_keys["source"] = StepKeys(settings, cache)["source"]
    cache.save_meta(meta)


def _real_silences() -> list[tuple[float, float]]:
    data = json.loads((FIXTURES / "silences_29RNfxge9ws_370_400.json").read_text(encoding="utf-8"))
    return [(s, e) for s, e in data["silences"]]


def _real_run(settings: Settings, tools: Any) -> list[dict]:
    run_pipeline(settings, REAL_VID, llm=FakeLLM(Responder()), source=ExplodingClient("yt"),  # type: ignore[arg-type]
                 transcriber=ExplodingClient("transcriber"), audio_tools=tools)  # type: ignore[arg-type]
    return json.loads((settings.cache_dir / REAL_VID / "sentences.json").read_text(encoding="utf-8"))


def test_real_29RNfxge9ws_sentences_snap_to_silence(settings: Settings) -> None:
    from tests.test_transcribe import FakeTools

    _seed_transcribed_cache(settings, with_audio=True)
    tools = FakeTools([900.0], silences=_real_silences())
    sents = _real_run(settings, tools)
    texts = [s["text"] for s in sents]
    assert "I didn't need tickets." in texts
    window = [s for s in sents if s["start"] >= 377 and s["end"] <= 398]
    assert window and all(s["text"].rstrip("\"'”’)]»").endswith((".", "?", "!", "…")) for s in window)
    i = next(k for k, s in enumerate(sents) if s["text"].startswith("And I thought") and s["start"] > 380)
    assert sents[i]["start"] == pytest.approx(384.843, abs=0.01)  # giữa khoảng lặng 384.60–385.08
    assert sents[i - 1]["end"] == sents[i]["start"]
    assert all("words" not in s for s in sents)  # không có từ thật → không ghi `words`
    assert tools.normalized == 0 and tools.splits == 0
    assert (settings.cache_dir / REAL_VID / "audio" / "silences.json").exists()


def test_real_29RNfxge9ws_without_audio_keeps_estimate(settings: Settings) -> None:
    """Scenario "Audio không còn trong cache": ước lượng theo tỉ lệ ký tự, không tải lại audio."""
    from tests.test_transcribe import FakeTools

    _seed_transcribed_cache(settings, with_audio=False)
    tools = FakeTools([900.0], silences=_real_silences())
    sents = _real_run(settings, tools)
    s = next(x for x in sents if x["text"].startswith("And I thought") and x["start"] > 380)
    assert s["start"] == pytest.approx(384.1, abs=0.1)
    assert "I didn't need tickets." in [x["text"] for x in sents]
    assert not (settings.cache_dir / REAL_VID / "audio").exists()


# --- add-cloud-dashboard 4.1: đồng bộ sau lần lưu meta cuối (D88) -----------------------


def record_sync(monkeypatch: pytest.MonkeyPatch) -> list[dict[str, Any]]:
    """Thay `cloud.sync_after_write`: ghi lại trạng thái meta.json trên đĩa tại lúc gọi."""
    from vietsub import cloud
    from vietsub.cache import VideoCache

    calls: list[dict[str, Any]] = []

    def rec(s: Settings, video_id: str) -> None:
        cache = VideoCache(s.cache_dir, video_id)
        meta = cache.load_meta()
        calls.append({"video_id": video_id, "cues_key": meta.step_keys.get("cues"),
                      "stale_from": cache.stale_from(s), "review_open": meta.review_open,
                      "has_cues": cache.step_path("cues").is_file()})

    monkeypatch.setattr(cloud, "sync_after_write", rec)
    return calls


def test_pipeline_syncs_once_after_meta_saved(settings: Settings, monkeypatch: pytest.MonkeyPatch) -> None:
    calls = record_sync(monkeypatch)
    run_pipeline(settings, VID, llm=FakeLLM(Responder()), source=CountingSource(5))
    assert len(calls) == 1
    assert calls[0]["video_id"] == VID and calls[0]["has_cues"]
    assert calls[0]["cues_key"] is not None and calls[0]["stale_from"] is None


def test_pipeline_failure_does_not_sync(settings: Settings, monkeypatch: pytest.MonkeyPatch) -> None:
    calls = record_sync(monkeypatch)
    with pytest.raises(PipelineError):
        run_pipeline(settings, VID, llm=FakeLLM(Responder(fail_ids={45})), source=CountingSource(60))
    assert calls == []


def test_reglossary_syncs_once(settings: Settings, monkeypatch: pytest.MonkeyPatch) -> None:
    from vietsub.pipeline import reglossary

    run_pipeline(settings, VID, llm=FakeLLM(Responder()), source=CountingSource(5))
    calls = record_sync(monkeypatch)
    reglossary(settings, VID)
    assert len(calls) == 1 and calls[0]["stale_from"] is None


def test_job_done_when_r2_store_fails(settings_factory: SettingsFactory, monkeypatch: pytest.MonkeyPatch,
                                      caplog: pytest.LogCaptureFixture) -> None:
    import time

    from fastapi.testclient import TestClient

    from tests.test_cloud import R2, SECRET, FakeStore
    from vietsub import cloud
    from vietsub.api import create_app
    from vietsub.cache import VideoCache
    from vietsub.jobs import JobManager, RunCallbacks

    s = settings_factory(**R2)
    store = FakeStore(fail=ConnectionError("R2 không kết nối được"))
    monkeypatch.setattr(cloud, "cloud_store", lambda _: store)

    def runner(video_id: str, force: str | None, cb: RunCallbacks) -> float:
        return run_pipeline(s, video_id, llm=FakeLLM(Responder()), source=CountingSource(5)).run_cost_usd

    with caplog.at_level("WARNING"), TestClient(create_app(s, JobManager(s, runner=runner))) as client:
        job_id = client.post("/jobs", json={"video_id": VID}).json()["job_id"]
        deadline = time.monotonic() + 5
        while (status := client.get(f"/jobs/{job_id}").json()["status"]) not in ("done", "error"):
            assert time.monotonic() < deadline
            time.sleep(0.02)
    assert status == "done"
    assert VideoCache(s.cache_dir, VID).step_path("cues").is_file()
    assert VID in caplog.text and "R2 không kết nối được" in caplog.text
    assert SECRET not in caplog.text


# --- add-transcribe-providers 5.3: bộ chọn dịch vụ trong pipeline (D96, D102, D103) -------------


def _deepgram_provider(http: Any) -> Any:
    from vietsub.asr_providers import DeepgramProvider

    return DeepgramProvider("dg-test", max_words=40, http=http, sleep=lambda _: None)


def _deepgram_http() -> Any:
    from tests.test_asr_providers import DG, FakeHttp, fixture, ok

    return FakeHttp({DG: [ok(fixture("deepgram_29RNfxge9ws_short.json"))]})


def _no_others(**providers: Any) -> dict[str, Any]:
    return {"deepgram": None, "revai": None, "assemblyai": None, "whisper": None, **providers}


def test_new_video_transcribed_by_deepgram(settings: Settings) -> None:
    from tests.test_transcribe import FakeTools
    from vietsub.cost import load_pricing

    http = _deepgram_http()
    tools = FakeTools([30.0])
    result = run_pipeline(settings, VID, llm=FakeLLM(Responder()), source=AutoOnlySource(5),
                          audio_tools=tools,
                          transcribe_providers=_no_others(deepgram=_deepgram_provider(http)))
    meta = result.meta
    assert meta.source == "transcribed" and meta.transcriber == "deepgram/nova-3"
    assert meta.transcriber_skipped == []
    assert meta.audio_minutes == pytest.approx(590.2745 / 60, abs=1e-4)
    audio_part = meta.audio_minutes * load_pricing().transcription["deepgram/nova-3"]
    assert meta.cost_usd >= audio_part - 1e-6  # chi phí audio theo giá Deepgram (+ token giả)
    assert len(http.calls) == 1 and tools.normalized == 1 and tools.splits == 0  # không cắt mảnh
    sentences = json.loads(result.cache.step_path("sentences").read_text(encoding="utf-8"))
    text = " ".join(s["text"] for s in sentences)
    assert "wanna" in text and "kinda" in text
    assert all(s.get("words") and all(w.get("timed", True) for w in s["words"]) for s in sentences)
    saved = json.loads(result.cache.meta_path.read_text(encoding="utf-8"))
    assert saved["transcriber"] == "deepgram/nova-3"


def test_switch_recorded_in_meta(settings: Settings) -> None:
    from tests.test_asr_select import FakeProvider
    from tests.test_transcribe import FakeTools
    from vietsub.asr_base import ProviderUnavailable

    providers = _no_others(
        deepgram=FakeProvider("deepgram", ProviderUnavailable("deepgram", "no_credit")),
        revai=FakeProvider("revai"),
    )
    result = run_pipeline(settings, VID, llm=FakeLLM(Responder()), source=AutoOnlySource(5),
                          audio_tools=FakeTools([30.0]), transcribe_providers=providers)
    assert result.meta.transcriber == "revai/m"
    assert [s.model_dump() for s in result.meta.transcriber_skipped] == [
        {"provider": "deepgram", "reason": "no_credit"}]


def test_all_providers_unavailable_writes_no_source(settings: Settings) -> None:
    from tests.test_asr_select import FakeProvider
    from tests.test_transcribe import FakeTools
    from vietsub.asr_base import ProviderUnavailable
    from vietsub.cache import VideoCache

    providers = _no_others(deepgram=FakeProvider("deepgram", ProviderUnavailable("deepgram", "auth")))
    with pytest.raises(PipelineError) as info:
        run_pipeline(settings, VID, llm=ExplodingClient("llm"), source=AutoOnlySource(5),  # type: ignore[arg-type]
                     audio_tools=FakeTools([30.0]), transcribe_providers=providers)
    assert info.value.stage == "source" and "deepgram: key sai" in str(info.value)
    assert not VideoCache(settings.cache_dir, VID).step_path("source").exists()


def test_old_whisper_video_not_retranscribed(settings_factory: SettingsFactory) -> None:
    """Scenario "Video chép bằng whisper trước thay đổi này": không cũ, không gọi dịch vụ nào."""
    from tests.test_transcribe import FakeTools
    from vietsub.cache import VideoCache

    settings = settings_factory(deepgram_api_key="dg", revai_access_token="rev",
                                assemblyai_api_key="aai")
    _seed_transcribed_cache(settings, with_audio=True)
    cache = VideoCache(settings.cache_dir, REAL_VID)
    assert cache.stale_from(settings) == "sentences"  # chỉ thiếu các bước sau, `source` vẫn khớp
    exploding = {name: ExplodingClient(name) for name in ("deepgram", "revai", "assemblyai", "whisper")}
    result = run_pipeline(settings, REAL_VID, llm=FakeLLM(Responder()), source=ExplodingClient("yt"),  # type: ignore[arg-type]
                          audio_tools=FakeTools([900.0], silences=[]),
                          transcribe_providers=exploding)  # type: ignore[arg-type]
    assert all(c.calls == 0 for c in exploding.values())
    assert result.meta.transcriber is None and result.meta.source == "transcribed"
    assert cache.stale_from(settings) is None


def test_force_source_retranscribes_old_video_with_deepgram(settings: Settings) -> None:
    """Scenario "Làm lại từ source": video chép bằng whisper được chép lại bằng Deepgram."""
    from tests.test_transcribe import FakeTools
    from vietsub.cache import VideoCache

    _seed_transcribed_cache(settings, with_audio=True)
    audio = VideoCache(settings.cache_dir, REAL_VID).path("audio")
    for name in ("part_00.ogg", "part_00.json", "manifest.json", "deepgram.json"):
        (audio / name).write_text("{}", encoding="utf-8")  # kết quả cũ phải bị bỏ
    http = _deepgram_http()
    tools = FakeTools([900.0], silences=[])
    result = run_pipeline(settings, REAL_VID, llm=FakeLLM(Responder()), source=AutoOnlySource(5),
                          audio_tools=tools, force="source",
                          transcribe_providers=_no_others(deepgram=_deepgram_provider(http)))
    assert result.meta.transcriber == "deepgram/nova-3" and len(http.calls) == 1
    assert tools.normalized == 0  # full.ogg đã có, không tải lại
    assert sorted(p.name for p in audio.iterdir()) == ["deepgram.json", "full.ogg"]
