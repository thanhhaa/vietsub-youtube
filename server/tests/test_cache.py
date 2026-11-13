from __future__ import annotations

from pathlib import Path

import pytest

from tests.conftest import SettingsFactory
from vietsub.cache import STEP_INPUTS, STEPS, StepKeys, VideoCache, atomic_write_json, read_json, step_key
from vietsub.config import Settings
from vietsub.models import PIPELINE_VERSION, Meta, Segment

PROMPTS = {"glossary_prompt": "G v1", "translate_prompt": "T v1"}


INPUTS = {"source": "h-source", "sentences": "h-sentences", "glossary_llm": "h-gloss", "translation": "h-tr"}


def keys(settings: Settings, inputs: dict[str, str] | None = None, **kw: object) -> dict[str, str]:
    args = {**PROMPTS, **kw}
    return {step: step_key(step, settings, inputs or INPUTS, **args) for step in STEPS}  # type: ignore[arg-type]


def changed(a: dict[str, str], b: dict[str, str]) -> list[str]:
    return [s for s in STEPS if a[s] != b[s]]


def test_write_and_read(tmp_path: Path) -> None:
    cache = VideoCache(tmp_path, "abcdefghijk")
    cache.write_step("source", [Segment(start=0, end=1, text="xin chào")])
    assert cache.read_step("source") == [{"start": 0.0, "end": 1.0, "text": "xin chào"}]
    meta = Meta(model="m", source="manual_subs", step_keys={"source": "k"})
    cache.save_meta(meta)
    assert cache.load_meta() == meta
    assert VideoCache(tmp_path, "zzzzzzzzzzz").load_meta() == Meta()


def test_atomic_write_leaves_no_temp_on_error(tmp_path: Path) -> None:
    target = tmp_path / "x.json"
    atomic_write_json(target, {"a": 1})
    with pytest.raises(TypeError):
        atomic_write_json(target, {"a": object()})
    assert read_json(target) == {"a": 1}
    assert [p.name for p in tmp_path.iterdir()] == ["x.json"]


def test_is_fresh_requires_file_and_matching_key(tmp_path: Path, settings: Settings) -> None:
    cache = VideoCache(tmp_path, "abcdefghijk")
    k = keys(settings)
    assert not cache.is_fresh("source", k)
    cache.write_step("source", [])
    assert not cache.is_fresh("source", k)
    cache.save_meta(Meta(step_keys={"source": k["source"]}))
    assert cache.is_fresh("source", k)
    cache.step_path("source").unlink()
    assert not cache.is_fresh("source", k)


def test_pipeline_version_changes_every_step(settings: Settings) -> None:
    assert changed(keys(settings), keys(settings, pipeline_version=PIPELINE_VERSION + 1)) == list(STEPS)


def test_translate_prompt_changes_only_translation(settings: Settings) -> None:
    # cues chỉ chạy lại nếu translation cho ra nội dung khác (hash đầu vào đổi)
    assert changed(keys(settings), keys(settings, translate_prompt="T v2")) == ["translation"]


def test_glossary_prompt_changes_only_glossary(settings: Settings) -> None:
    assert changed(keys(settings), keys(settings, glossary_prompt="G v2")) == ["glossary_llm"]


def test_cue_chars_changes_only_cues(settings_factory: SettingsFactory) -> None:
    assert changed(keys(settings_factory()), keys(settings_factory(cue_max_chars_per_line=38))) == ["cues"]


def test_model_change_affects_paid_steps_only(settings_factory: SettingsFactory) -> None:
    a = keys(settings_factory())
    b = keys(settings_factory(translate_model="gpt-5.4-nano"))
    assert changed(a, b) == ["glossary_llm", "translation"]


def test_source_config_change_does_not_cascade_when_output_same(settings_factory: SettingsFactory) -> None:
    # Đổi model transcription với video có phụ đề tác giả: source chạy lại nhưng source.json y hệt
    a = keys(settings_factory())
    b = keys(settings_factory(transcribe_model="gpt-transcribe"))
    assert changed(a, b) == ["source"]


def test_input_content_change_cascades(settings: Settings) -> None:
    a = keys(settings)
    b = keys(settings, inputs={**INPUTS, "source": "h-source-2"})
    assert changed(a, b) == ["sentences"]
    c = keys(settings, inputs={**INPUTS, "glossary_llm": "h-gloss-2"})
    assert changed(a, c) == ["translation", "cues"]


def test_overrides_file_not_in_any_key(settings_factory: SettingsFactory, tmp_path: Path) -> None:
    path = tmp_path / "o.yaml"
    path.write_text("loss: hàm mất mát\n", encoding="utf-8")
    a = keys(settings_factory(overrides_path=path))
    path.write_text("loss: hàm đo sai số\ngradient descent: giảm dần độ dốc\n", encoding="utf-8")
    b = keys(settings_factory(overrides_path=path))
    c = keys(settings_factory(overrides_path=tmp_path / "khac.yaml"))
    assert a == b == c


def test_unrelated_settings_not_in_keys(settings_factory: SettingsFactory) -> None:
    assert keys(settings_factory()) == keys(settings_factory(port=9999, cost_warn_usd=10.0, max_retries=5))


def test_missing_input_hash_is_error(settings: Settings) -> None:
    with pytest.raises(KeyError):
        step_key("translation", settings, {"sentences": "x"}, **PROMPTS)  # type: ignore[arg-type]


def test_step_keys_read_file_content_lazily(settings: Settings, tmp_path: Path) -> None:
    cache = VideoCache(tmp_path, "abcdefghijk")
    k = StepKeys(settings, cache, **PROMPTS)  # type: ignore[arg-type]
    first_source = k["source"]  # không cần file
    cache.write_step("source", [Segment(start=0, end=1, text="a")])
    s1 = k["sentences"]
    assert k["sentences"] == s1  # memo trong một lần chạy
    cache.write_step("source", [Segment(start=0, end=1, text="b")])
    k2 = StepKeys(settings, cache, **PROMPTS)  # type: ignore[arg-type]
    assert k2["source"] == first_source and k2["sentences"] != s1
    assert set(k2) == set(STEPS) and set(STEP_INPUTS) == set(STEPS)


def test_default_prompts_read_from_files(settings: Settings, tmp_path: Path) -> None:
    from vietsub.glossary import glossary_prompt_text
    from vietsub.translate import translate_prompt_text

    cache = VideoCache(tmp_path, "abcdefghijk")
    assert StepKeys(settings, cache)["source"] == StepKeys(
        settings, cache, glossary_prompt=glossary_prompt_text(), translate_prompt=translate_prompt_text()
    )["source"]


def test_translation_key_unchanged_by_translation_review(settings: Settings) -> None:
    """D26/D36: video đã cache không bị dịch lại sau add-translation-review. Khoá vàng tính bằng
    code trước thay đổi (commit 89e1884) với cấu hình mặc định; chỉ khoá `sentences` được phép đổi (D25)."""
    from vietsub.cache import step_key
    from vietsub.glossary import glossary_prompt_text
    from vietsub.translate import translate_prompt_text

    hashes = {"sentences": "a" * 64, "glossary_llm": "b" * 64, "source": "c" * 64,
              "translation": "d" * 64}
    prompts = {"glossary_prompt": glossary_prompt_text(), "translate_prompt": translate_prompt_text()}
    assert step_key("translation", settings, hashes, **prompts) == (
        "dec84863f18ac2c3708b68307a34c6bf0fda7ae13081d7574934c1b7fed219ad")
    assert step_key("glossary_llm", settings, hashes, **prompts) == (
        "eebcf9928aec021de85deeb3c556b727eb95e1df791233866084e21aa379ad4e")
    assert step_key("cues", settings, hashes, **prompts) == (
        "a7a101fcaca7e9404c8f6c9134257c0b44affa4fa4b79f4fe69b2b70cff27f34")
    assert step_key("sentences", settings, hashes, **prompts) != (
        "9e688ba46249815b3ab1f04125efcf28c20e6b2f3949f9dba7c6950c88a8f62c")
