from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import pytest

from tests.conftest import SERVER_URL, SettingsFactory
from tests.fakes import ExplodingClient, FakeLLM, LLMCall
from vietsub import translate as translate_mod
from vietsub.config import Settings
from vietsub.fetch import VideoUnavailable
from vietsub.pipeline import PipelineError, load_translation, run_pipeline
from vietsub.summary import SummaryOut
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
    """Tóm tắt + dịch; `fail_ids` → cụm chứa các id đó ném lỗi mạng (không retry)."""

    def __init__(self, fail_ids: set[int] | None = None) -> None:
        self.fail_ids = fail_ids or set()
        self.summary_calls = 0
        self.translate_calls = 0

    def __call__(self, call: LLMCall) -> dict:
        if call.schema is SummaryOut:
            self.summary_calls += 1
            return {"summary": "Tối ưu hoá.", "keep_terms": [
                {"en": "loss", "aliases": [], "reading": "lɒs"},
                {"en": "gradient descent", "aliases": [], "reading": "ˈɡreɪ.di.ənt dɪˈsent"},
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
    assert resp.summary_calls == 1 and resp.translate_calls == 3
    assert meta.tokens_in == 4 * 100 and meta.cost_usd > 0
    assert meta.warnings == []
    assert stages[0] == "source" and stages[-1] == "done"
    assert set(meta.step_keys) == {"source", "sentences", "summary", "translation", "cues"}

    again = run_pipeline(settings, VID, llm=ExplodingClient("llm"), source=ExplodingClient("yt"))  # type: ignore[arg-type]
    assert again.meta.tokens_in == meta.tokens_in


def test_summary_is_its_own_progress_stage(settings: Settings) -> None:
    """D128: tóm tắt hiện thành bước riêng, trước bước dịch; lỗi ở tóm tắt báo đúng bước."""
    stages: list[str] = []
    run_pipeline(settings, VID, llm=FakeLLM(Responder()), source=CountingSource(),
                 on_progress=lambda s, p: stages.append(s))
    order = list(dict.fromkeys(stages))
    assert order == ["source", "sentences", "summary", "translation", "cues", "done"]

    class FailSummary(Responder):
        def __call__(self, call: LLMCall) -> dict:
            if call.schema is SummaryOut:
                raise ConnectionError("mạng chập chờn")
            return super().__call__(call)

    with pytest.raises(PipelineError) as info:
        run_pipeline(settings, "bbbbbbbbbbb", llm=FakeLLM(FailSummary()), source=CountingSource())
    assert info.value.stage == "summary"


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
    assert tokens_after_fail == 2 * 100  # tóm tắt + cụm 1; lỗi mạng không có usage

    second = Responder()
    result = run_pipeline(settings, VID, llm=FakeLLM(second), source=src)
    assert src.info_calls == 1          # không fetch lại phụ đề
    assert second.summary_calls == 0   # không tạo lại tóm tắt
    assert second.translate_calls == 2  # chỉ cụm 2 và 3
    assert len(load_translation(result.cache)) == 100
    assert result.meta.tokens_in == tokens_after_fail + 2 * 100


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
    assert resp.summary_calls == 0 and resp.translate_calls == 1
    assert "Thêm quy tắc." in fake.calls[0].messages[0]["content"]


def test_allowlist_change_does_not_rerun_paid_steps(settings: Settings) -> None:
    """Scenario "Thêm từ vào danh sách cho phép sau khi dịch": không làm cũ, không gọi mô hình."""
    src = CountingSource(10)
    result = run_pipeline(settings, VID, llm=FakeLLM(Responder()), source=src)
    settings.allowlist_path.write_text("- dropout\n", encoding="utf-8")
    assert result.cache.stale_from(settings) is None
    run_pipeline(settings, VID, llm=ExplodingClient("llm"), source=ExplodingClient("yt"))  # type: ignore[arg-type]


def test_summary_called_once_with_keep_terms(settings: Settings) -> None:
    """Scenario "Thuật ngữ tự động": một lần gọi cho tóm tắt + danh sách, không có nghĩa tiếng Việt."""
    resp = Responder()
    fake = FakeLLM(resp)
    result = run_pipeline(settings, VID, llm=fake, source=CountingSource(10))
    assert resp.summary_calls == 1
    saved = json.loads(result.cache.step_path("summary").read_text(encoding="utf-8"))
    assert saved["summary"] == "Tối ưu hoá."
    assert saved["keep_terms"][1] == {"en": "gradient descent", "aliases": [],
                                      "reading": "ˈɡreɪ.di.ənt dɪˈsent"}
    assert all(set(t) == {"en", "aliases", "reading"} for t in saved["keep_terms"])


def test_translation_request_marks_keep_terms_without_meanings(settings: Settings) -> None:
    """Scenario "Câu chứa hai thuật ngữ" + "Request dịch không có nghĩa thuật ngữ" + allowlist."""
    settings.allowlist_path.write_text("- uses\n", encoding="utf-8")
    fake = FakeLLM(Responder())
    run_pipeline(settings, VID, llm=fake, source=CountingSource(10))
    translate_calls = [c for c in fake.calls if c.schema is not SummaryOut]
    assert _items(translate_calls[0])[0]["terms"] == ["uses", "loss", "gradient descent"]
    fixed = translate_calls[0].messages[1]["content"]
    assert fixed == "## Tóm tắt video\nTối ưu hoá."
    assert all("lɒs" not in c.text and "Glossary" not in c.text for c in translate_calls)


def test_dropped_term_is_not_retranslated_or_warned(settings: Settings) -> None:
    """Scenario "Bản dịch bỏ mất thuật ngữ": dùng bản dịch, không dịch lại, không cảnh báo."""
    class Lossy(Responder):
        def __call__(self, call: LLMCall) -> dict:
            out = super().__call__(call)
            if call.schema is not SummaryOut:
                for item in out["items"]:
                    item["vi"] = f"Dòng {item['id']} dùng loss và phương pháp hạ dốc."
            return out

    resp = Lossy()
    result = run_pipeline(settings, VID, llm=FakeLLM(resp), source=CountingSource(10))
    assert resp.translate_calls == 1
    assert result.meta.warnings == []
    assert load_translation(result.cache)[1] == "Dòng 1 dùng loss và phương pháp hạ dốc."


def test_old_cache_with_glossary_regenerates_summary(settings: Settings) -> None:
    """Scenario "Làm mới video cũ": tạo tóm tắt mới, nội dung `glossary_llm.json` không lọt vào request."""
    from vietsub.cache import VideoCache

    src = CountingSource(10)
    run_pipeline(settings, VID, llm=FakeLLM(Responder()), source=src)
    cache = VideoCache(settings.cache_dir, VID)
    cache.step_path("summary").unlink()
    cache.path("glossary_llm.json").write_text(json.dumps({
        "summary": "TÓM TẮT CŨ", "terms": [{"en": "loss", "vi": "NGHĨA CŨ", "aliases": []}],
    }), encoding="utf-8")
    meta = cache.load_meta()
    meta.step_keys.pop("summary")
    meta.step_keys["glossary_llm"] = "khoa-cu"
    meta.step_keys["translation"] = meta.step_keys["cues"] = "khoa-cu"
    cache.save_meta(meta)
    assert cache.stale_from(settings) == "translation"

    resp = Responder()
    fake = FakeLLM(resp)
    run_pipeline(settings, VID, llm=fake, source=src)
    assert resp.summary_calls == 1 and resp.translate_calls == 1 and src.info_calls == 1
    assert all("TÓM TẮT CŨ" not in c.text and "NGHĨA CŨ" not in c.text for c in fake.calls)
    assert cache.stale_from(settings) is None


def test_refresh_drops_legacy_glossary_step_usage_and_key(settings: Settings) -> None:
    """Token và khoá của bước `glossary_llm` cũ không còn tính vào tổng chi phí sau khi làm mới."""
    from vietsub.cache import VideoCache
    from vietsub.models import Usage

    src = CountingSource(10)
    run_pipeline(settings, VID, llm=FakeLLM(Responder()), source=src)
    cache = VideoCache(settings.cache_dir, VID)
    cache.step_path("summary").unlink()
    meta = cache.load_meta()
    before = meta.tokens_in
    meta.step_keys.pop("summary")
    meta.step_keys["glossary_llm"] = "khoa-cu"
    meta.step_usage["glossary_llm"] = Usage(tokens_in=5_000, tokens_out=500)
    meta.tokens_in += 5_000
    meta.tokens_out += 500
    cache.save_meta(meta)

    result = run_pipeline(settings, VID, llm=FakeLLM(Responder()), source=src)
    assert "glossary_llm" not in result.meta.step_keys
    assert "glossary_llm" not in result.meta.step_usage
    assert result.meta.tokens_in == before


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


def test_model_change_reruns_summary_keeps_source(settings_factory: SettingsFactory) -> None:
    src = CountingSource(10)
    run_pipeline(settings_factory(), VID, llm=FakeLLM(Responder()), source=src)
    resp = Responder()
    run_pipeline(settings_factory(translate_model="gpt-5.4-nano"), VID, llm=FakeLLM(resp), source=src)
    assert src.info_calls == 1 and resp.summary_calls == 1 and resp.translate_calls == 1


def test_deleted_summary_same_output_keeps_translation(settings: Settings) -> None:
    src = CountingSource(10)
    result = run_pipeline(settings, VID, llm=FakeLLM(Responder()), source=src)
    result.cache.step_path("summary").unlink()
    resp = Responder()
    run_pipeline(settings, VID, llm=FakeLLM(resp), source=src)
    # tóm tắt tạo lại y hệt → hash đầu vào của translation không đổi → không dịch lại (D12)
    assert resp.summary_calls == 1 and resp.translate_calls == 0


def test_deleted_summary_different_output_reruns_translation(settings: Settings) -> None:
    class OtherSummary(Responder):
        def __call__(self, call: LLMCall) -> dict:
            out = super().__call__(call)
            if call.schema is SummaryOut:
                out["keep_terms"] = out["keep_terms"][:1]
            return out

    src = CountingSource(10)
    result = run_pipeline(settings, VID, llm=FakeLLM(Responder()), source=src)
    result.cache.step_path("summary").unlink()
    resp = OtherSummary()
    run_pipeline(settings, VID, llm=FakeLLM(resp), source=src)
    assert resp.summary_calls == 1 and resp.translate_calls == 1


def test_transcribe_model_change_does_not_retranslate_manual_subs(settings_factory: SettingsFactory) -> None:
    src = CountingSource(10)
    run_pipeline(settings_factory(), VID, llm=FakeLLM(Responder()), source=src)
    resp = Responder()
    run_pipeline(settings_factory(transcribe_model="gpt-transcribe"), VID, llm=FakeLLM(resp), source=src)
    assert src.info_calls == 2                      # source chạy lại (miễn phí)
    assert resp.summary_calls == 0 and resp.translate_calls == 0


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
    assert resp.summary_calls == 1 and resp.translate_calls == 1
    assert fake.calls[1].cache_key == f"vietsub-translate-{VID}"


def test_rerun_replaces_usage_of_rerun_steps(settings: Settings, monkeypatch: pytest.MonkeyPatch,
                                              tmp_path: Path) -> None:
    src = CountingSource(80)  # 1 tóm tắt + 2 cụm = 3 lần gọi × 100 token in
    first = run_pipeline(settings, VID, llm=FakeLLM(Responder()), source=src)
    assert first.meta.tokens_in == 300 and first.run_usage.tokens_in == 300
    assert first.meta.step_usage["summary"].tokens_in == 100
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


def test_legacy_meta_without_step_usage_is_reset_on_summary_rerun(settings: Settings) -> None:
    from vietsub.cache import VideoCache
    src = CountingSource(10)
    run_pipeline(settings, VID, llm=FakeLLM(Responder()), source=src)
    cache = VideoCache(settings.cache_dir, VID)
    meta = cache.load_meta()
    meta.step_usage = {}
    meta.tokens_in, meta.tokens_out = 99_999, 9_999
    cache.save_meta(meta)
    cache.step_path("summary").unlink()
    result = run_pipeline(settings, VID, llm=FakeLLM(Responder()), source=src)
    # meta cũ không tách được token theo bước → bỏ hết khi tạo lại tóm tắt; bản dịch giữ nguyên (cùng
    # hash đầu vào) nên chỉ còn token của tóm tắt mới. Chỉ ảnh hưởng cache tạo trước khi có step_usage.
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
    assert tr2.calls == [] and resp.summary_calls == 0


# --- 8.1 bước cues, SRT và force ------------------------------------------------

from vietsub.models import VideoResult  # noqa: E402
from vietsub.pipeline import parse_force  # noqa: E402


def test_outputs_written(settings: Settings) -> None:
    result = run_pipeline(settings, VID, llm=FakeLLM(Responder()), source=CountingSource(10))
    d = result.cache.dir
    vr = VideoResult.model_validate_json((d / "cues.json").read_text(encoding="utf-8"))
    assert vr.video_id == VID and len(vr.cues) >= 10
    raw = json.loads((d / "cues.json").read_text(encoding="utf-8"))
    assert set(raw) == {"video_id", "cues", "meta"}  # không có glossary/danh sách giữ nguyên
    assert all("terms" not in c for c in raw["cues"])
    assert vr.meta.source == "manual_subs" and vr.meta.tokens_in == result.meta.tokens_in
    assert (d / "vi.srt").read_text(encoding="utf-8").startswith("1\n00:00:00,000 --> ")
    assert (d / "en.srt").exists()


@pytest.mark.parametrize(("value", "expected"), [
    (None, None), (False, None), (True, "translation"), ("", "translation"),
    ("source", "source"), ("translation", "translation"), ("cues", "cues"),
])
def test_parse_force(value: Any, expected: str | None) -> None:
    assert parse_force(value) == expected


@pytest.mark.parametrize("value", ["abc", "glossary"])
def test_parse_force_invalid(value: str) -> None:
    with pytest.raises(ValueError, match="không hợp lệ"):
        parse_force(value)


def _transcribed_run(settings: Settings, **kw: Any) -> tuple[Any, Responder, Any]:
    tools, tr = _audio_fakes()
    resp = Responder()
    result = run_pipeline(settings, VID, llm=FakeLLM(resp), source=AutoOnlySource(5),
                          transcriber=tr, audio_tools=tools, **kw)
    return result, resp, tr


def test_force_default_redoes_translation_not_transcription(settings: Settings) -> None:
    _transcribed_run(settings)
    result, resp, tr = _transcribed_run(settings, force=parse_force(True))
    assert tr.calls == []
    assert resp.summary_calls == 1 and resp.translate_calls == 1
    assert result.meta.audio_minutes == pytest.approx(0.5)  # phí audio vẫn thuộc kết quả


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
    assert resp.summary_calls == 1 and resp.translate_calls == 1


def test_cached_run_refreshes_meta_in_cues_json(settings: Settings) -> None:
    run_pipeline(settings, VID, llm=FakeLLM(ParamsResponder()), source=CountingSource(10))
    settings.allowlist_path.write_text("- parameters\n", encoding="utf-8")
    run_pipeline(settings, VID, llm=ExplodingClient("llm"), source=ExplodingClient("yt"))  # type: ignore[arg-type]
    vr = VideoResult.model_validate_json((settings.cache_dir / VID / "cues.json").read_text(encoding="utf-8"))
    # cue không dựng lại khi không force, nhưng meta mới nhất: "parameters" giờ được cho phép
    assert vr.meta.warnings == [] and vr.meta.review_open == 0


# --- add-translation-review 2.5: lưu kết quả phát hiện vào meta (D20, D27) ---------------


class ParamsResponder(Responder):
    """Câu 5 giữ "parameters" ngoài danh sách giữ nguyên."""

    def __call__(self, call: LLMCall) -> dict:
        out = super().__call__(call)
        if call.schema is SummaryOut:
            return out
        for item in out["items"]:
            if item["id"] == 5:
                item["vi"] = "Dòng 5 có các parameters, loss và gradient descent."
        return out


def test_job_done_records_new_issue_types(settings: Settings) -> None:
    result = run_pipeline(settings, VID, llm=FakeLLM(ParamsResponder()), source=CountingSource(10))
    meta = result.meta
    found = [w for w in meta.warnings if w.type == "english_word"]
    assert [(w.id, w.words) for w in found] == [(5, ["parameters"])]
    assert meta.review_open == 1
    cues = VideoResult.model_validate_json(result.cache.step_path("cues").read_text(encoding="utf-8"))
    assert cues.meta.review_open == 1 and cues.meta.warnings == meta.warnings

    # bỏ qua một mục → lần ghi meta kế tiếp không tính mục đó
    result.cache.set_ignored("english_word:5:parameters", True)
    again = run_pipeline(settings, VID, llm=ExplodingClient("llm"), source=ExplodingClient("yt"))  # type: ignore[arg-type]
    assert again.meta.review_open == 0


def test_detected_issues_cause_no_extra_calls(settings: Settings) -> None:
    resp = ParamsResponder()
    fake = FakeLLM(resp)
    result = run_pipeline(settings, VID, llm=fake, source=CountingSource(100))
    # Không có bộ phát hiện: 1 lượt tóm tắt + 3 cụm dịch — số lần gọi giữ nguyên.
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
    return [s["text"] for s in json.loads((settings.cache_dir / VID / "sentences.json").read_text(encoding="utf-8"))]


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
    assert resp.summary_calls == 1 and resp.translate_calls == 1  # câu đổi → dịch lại (D25)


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
TRANSCRIBED_VID = "synthVlog01"


def _seed_transcribed_cache(settings: Settings, with_audio: bool) -> None:
    """Cache synthVlog01 (transcript tự dựng) như chép lời trước D69 (không có từ): source.json khớp khoá, chưa có bước sau."""
    from vietsub.cache import StepKeys, VideoCache
    from vietsub.models import Meta

    cache = VideoCache(settings.cache_dir, TRANSCRIBED_VID)
    cache.dir.mkdir(parents=True)
    cache.step_path("source").write_bytes((FIXTURES / "transcribed_synthVlog01_source.json").read_bytes())
    if with_audio:
        (cache.path("audio")).mkdir()
        (cache.path("audio") / "full.ogg").write_bytes(b"o")
    meta = Meta(source="transcribed", title="t", duration=900.0)
    meta.step_keys["source"] = StepKeys(settings, cache)["source"]
    cache.save_meta(meta)


def _fixture_silences() -> list[tuple[float, float]]:
    data = json.loads((FIXTURES / "silences_synthVlog01_370_400.json").read_text(encoding="utf-8"))
    return [(s, e) for s, e in data["silences"]]


def _fixture_run(settings: Settings, tools: Any) -> list[dict]:
    run_pipeline(settings, TRANSCRIBED_VID, llm=FakeLLM(Responder()), source=ExplodingClient("yt"),  # type: ignore[arg-type]
                 transcriber=ExplodingClient("transcriber"), audio_tools=tools)  # type: ignore[arg-type]
    return json.loads((settings.cache_dir / TRANSCRIBED_VID / "sentences.json").read_text(encoding="utf-8"))


def test_transcribed_fixture_sentences_snap_to_silence(settings: Settings) -> None:
    from tests.test_transcribe import FakeTools

    _seed_transcribed_cache(settings, with_audio=True)
    tools = FakeTools([900.0], silences=_fixture_silences())
    sents = _fixture_run(settings, tools)
    texts = [s["text"] for s in sents]
    assert "I didn't need tickets." in texts
    window = [s for s in sents if s["start"] >= 377 and s["end"] <= 398]
    assert window and all(s["text"].rstrip("\"'”’)]»").endswith((".", "?", "!", "…")) for s in window)
    i = next(k for k, s in enumerate(sents) if s["text"].startswith("And I thought") and s["start"] > 380)
    assert sents[i]["start"] == pytest.approx(384.843, abs=0.01)  # giữa khoảng lặng 384.60–385.08
    assert sents[i - 1]["end"] == sents[i]["start"]
    assert all("words" not in s for s in sents)  # không có từ thật → không ghi `words`
    assert tools.normalized == 0 and tools.splits == 0
    assert (settings.cache_dir / TRANSCRIBED_VID / "audio" / "silences.json").exists()


def test_transcribed_fixture_without_audio_keeps_estimate(settings: Settings) -> None:
    """Scenario "Audio không còn trong cache": ước lượng theo tỉ lệ ký tự, không tải lại audio."""
    from tests.test_transcribe import FakeTools

    _seed_transcribed_cache(settings, with_audio=False)
    tools = FakeTools([900.0], silences=_fixture_silences())
    sents = _fixture_run(settings, tools)
    s = next(x for x in sents if x["text"].startswith("And I thought") and x["start"] > 380)
    assert s["start"] == pytest.approx(384.1, abs=0.1)
    assert "I didn't need tickets." in [x["text"] for x in sents]
    assert not (settings.cache_dir / TRANSCRIBED_VID / "audio").exists()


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

    with caplog.at_level("WARNING"), TestClient(create_app(s, JobManager(s, runner=runner)), base_url=SERVER_URL) as client:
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

    return FakeHttp({DG: [ok(fixture("deepgram_synthVlog01_short.json"))]})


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
    cache = VideoCache(settings.cache_dir, TRANSCRIBED_VID)
    assert cache.stale_from(settings) == "sentences"  # chỉ thiếu các bước sau, `source` vẫn khớp
    exploding = {name: ExplodingClient(name) for name in ("deepgram", "revai", "assemblyai", "whisper")}
    result = run_pipeline(settings, TRANSCRIBED_VID, llm=FakeLLM(Responder()), source=ExplodingClient("yt"),  # type: ignore[arg-type]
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
    audio = VideoCache(settings.cache_dir, TRANSCRIBED_VID).path("audio")
    for name in ("part_00.ogg", "part_00.json", "manifest.json", "deepgram.json"):
        (audio / name).write_text("{}", encoding="utf-8")  # kết quả cũ phải bị bỏ
    http = _deepgram_http()
    tools = FakeTools([900.0], silences=[])
    result = run_pipeline(settings, TRANSCRIBED_VID, llm=FakeLLM(Responder()), source=AutoOnlySource(5),
                          audio_tools=tools, force="source",
                          transcribe_providers=_no_others(deepgram=_deepgram_provider(http)))
    assert result.meta.transcriber == "deepgram/nova-3" and len(http.calls) == 1
    assert tools.normalized == 0  # full.ogg đã có, không tải lại
    assert sorted(p.name for p in audio.iterdir()) == ["deepgram.json", "full.ogg"]


# --- add-voice-sub 2.3: thư mục `voice/` nằm ngoài pipeline (D155) -----------------------


@pytest.mark.parametrize("force", ["source", "translation", "cues"])
def test_force_keeps_voice_dir(settings: Settings, force: str) -> None:
    cache = run_pipeline(settings, VID, llm=FakeLLM(Responder()), source=CountingSource(5)).cache
    voice = cache.dir / "voice"
    voice.mkdir()
    (voice / "abc.ogg").write_bytes(b"giong")
    (voice / "usage.json").write_text('{"chars": 10}', encoding="utf-8")
    run_pipeline(settings, VID, llm=FakeLLM(Responder()), source=CountingSource(5), force=force)
    assert cache.stale_from(settings) is None
    assert sorted(p.name for p in voice.iterdir()) == ["abc.ogg", "usage.json"]


# --- fix-job-failure-handling D165: giữ bản dịch cũ khi dịch lại -------------------------------------


def _change_prompt(monkeypatch: pytest.MonkeyPatch, tmp_path: Path, text: str) -> None:
    prompt = tmp_path / "translate.md"
    prompt.write_text(text, encoding="utf-8")
    monkeypatch.setattr(translate_mod, "TRANSLATE_PROMPT", prompt)


class NewResponder(Responder):
    """Bản dịch khác bản đầu, để phân biệt cũ và mới."""

    def __call__(self, call: LLMCall) -> dict:
        out = super().__call__(call)
        for item in out.get("items", []):
            item["vi"] = "Mới: " + item["vi"]
        return out


def _files(cache: Any) -> dict[str, bytes]:
    return {n: cache.path(n).read_bytes() for n in ("translation.json", "cues.json", "vi.srt", "summary.json")}


def test_failed_redo_keeps_old_translation(settings: Settings, monkeypatch: pytest.MonkeyPatch,
                                           tmp_path: Path) -> None:
    src = CountingSource(100)
    first = run_pipeline(settings, VID, llm=FakeLLM(Responder()), source=src)
    before = _files(first.cache)
    _change_prompt(monkeypatch, tmp_path, "prompt khác")
    with pytest.raises(PipelineError):
        run_pipeline(settings, VID, llm=FakeLLM(Responder(fail_ids={1})), source=src)
    assert _files(first.cache) == before
    meta = first.cache.load_meta()
    assert (meta.tokens_in, meta.cost_usd) == (first.meta.tokens_in, first.meta.cost_usd)
    assert first.cache.stale_from(settings) == "translation"


def test_interrupted_redo_resumes_then_replaces(settings: Settings, monkeypatch: pytest.MonkeyPatch,
                                                tmp_path: Path) -> None:
    src = CountingSource(100)  # 3 cụm: 40 + 40 + 20 câu
    first = run_pipeline(settings, VID, llm=FakeLLM(Responder()), source=src)
    before = _files(first.cache)
    _change_prompt(monkeypatch, tmp_path, "prompt khác")
    with pytest.raises(PipelineError):
        run_pipeline(settings, VID, llm=FakeLLM(NewResponder(fail_ids={50})), source=src)
    assert _files(first.cache) == before
    assert first.cache.load_meta().tokens_in == 400 + 100  # bản cũ còn, cộng cụm 1 của bản mới

    resp = NewResponder()
    again = run_pipeline(settings, VID, llm=FakeLLM(resp), source=src)
    assert (resp.summary_calls, resp.translate_calls) == (0, 2)
    done = load_translation(again.cache)
    assert len(done) == 100 and all(v.startswith("Mới: ") for v in done.values())
    assert again.meta.tokens_in == 400 and "translation_next" not in again.meta.step_usage
    assert not again.cache.path("translation.next.json").exists()
    assert again.cache.stale_from(settings) is None
    assert "Mới: " in again.cache.path("vi.srt").read_text(encoding="utf-8")


def test_redo_drops_partial_of_other_prompt(settings: Settings, monkeypatch: pytest.MonkeyPatch,
                                            tmp_path: Path) -> None:
    src = CountingSource(100)
    run_pipeline(settings, VID, llm=FakeLLM(Responder()), source=src)
    _change_prompt(monkeypatch, tmp_path, "prompt 2")
    with pytest.raises(PipelineError):
        run_pipeline(settings, VID, llm=FakeLLM(Responder(fail_ids={50})), source=src)
    _change_prompt(monkeypatch, tmp_path, "prompt 3")
    resp = NewResponder()
    again = run_pipeline(settings, VID, llm=FakeLLM(resp), source=src)
    assert resp.translate_calls == 3 and again.meta.tokens_in == 400
    assert all(v.startswith("Mới: ") for v in load_translation(again.cache).values())


@pytest.mark.parametrize("fail", ["summary", "translation"])
def test_failed_force_keeps_everything_usable(settings: Settings, fail: str) -> None:
    class Failing(Responder):
        def __call__(self, call: LLMCall) -> dict:
            if (call.schema is SummaryOut) == (fail == "summary"):
                raise ConnectionError("mất mạng")
            return super().__call__(call)

    src = CountingSource(10)
    first = run_pipeline(settings, VID, llm=FakeLLM(Responder()), source=src)
    before = _files(first.cache)
    with pytest.raises(PipelineError):
        run_pipeline(settings, VID, llm=FakeLLM(Failing()), source=src, force="translation")
    assert _files(first.cache) == before
    assert first.cache.load_meta().tokens_in == first.meta.tokens_in


def test_changed_sentences_set_old_translation_aside(settings: Settings) -> None:
    first = run_pipeline(settings, VID, llm=FakeLLM(Responder()), source=CountingSource(10))
    before = _files(first.cache)
    with pytest.raises(PipelineError):  # nguồn mới có ít câu hơn
        run_pipeline(settings, VID, llm=FakeLLM(Responder(fail_ids={1})), source=CountingSource(8), force="source")
    assert first.cache.path("translation.old.json").read_bytes() == before["translation.json"]
    assert load_translation(first.cache) == {}
    assert first.cache.path("cues.json").read_bytes() == before["cues.json"]


def test_unreadable_old_translation_is_redone(settings: Settings, monkeypatch: pytest.MonkeyPatch,
                                              tmp_path: Path) -> None:
    src = CountingSource(10)
    first = run_pipeline(settings, VID, llm=FakeLLM(Responder()), source=src)
    first.cache.step_path("translation").write_text("{hỏng", encoding="utf-8")
    _change_prompt(monkeypatch, tmp_path, "prompt khác")
    again = run_pipeline(settings, VID, llm=FakeLLM(Responder()), source=src)
    assert len(load_translation(again.cache)) == 10


def test_openai_error_is_explained(settings: Settings, caplog: pytest.LogCaptureFixture) -> None:
    import openai

    from tests.test_lookup import KEY, _openai_status

    class Expired(Responder):
        def __call__(self, call: LLMCall) -> dict:
            raise _openai_status(openai.AuthenticationError, 401, {"message": f"Your API key has expired: {KEY}"})

    with caplog.at_level("INFO"), pytest.raises(PipelineError) as info:
        run_pipeline(settings, VID, llm=FakeLLM(Expired()), source=CountingSource(10))
    text = str(info.value)
    assert text.startswith("Bước summary thất bại: OpenAI từ chối key")
    assert all(s in text for s in ("hết hạn", 'tab "Dịch vụ AI"', "OPENAI_API_KEY"))
    assert KEY not in text and KEY not in caplog.text and "AuthenticationError" in caplog.text
