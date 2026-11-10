from __future__ import annotations

from pathlib import Path

import pytest

from tests.conftest import SettingsFactory
from vietsub.cache import STEPS, VideoCache, atomic_write_json, compute_step_keys, read_json
from vietsub.config import Settings
from vietsub.models import PIPELINE_VERSION, Meta, Segment

PROMPTS = {"glossary_prompt": "G v1", "translate_prompt": "T v1"}


def keys(settings: Settings, **kw: object) -> dict[str, str]:
    args = {**PROMPTS, **kw}
    return compute_step_keys(settings, **args)  # type: ignore[arg-type]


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


def test_translate_prompt_changes_translation_and_later(settings: Settings) -> None:
    assert changed(keys(settings), keys(settings, translate_prompt="T v2")) == ["translation", "cues"]


def test_glossary_prompt_changes_glossary_and_later(settings: Settings) -> None:
    assert changed(keys(settings), keys(settings, glossary_prompt="G v2")) == [
        "glossary_llm", "translation", "cues",
    ]


def test_cue_chars_changes_only_cues(settings_factory: SettingsFactory) -> None:
    a = keys(settings_factory())
    b = keys(settings_factory(cue_max_chars_per_line=38))
    assert changed(a, b) == ["cues"]


def test_model_change_keeps_source_and_sentences(settings_factory: SettingsFactory) -> None:
    a = keys(settings_factory())
    b = keys(settings_factory(translate_model="gpt-5.4-nano"))
    assert changed(a, b) == ["glossary_llm", "translation", "cues"]


def test_sentence_config_changes_sentences_and_later(settings_factory: SettingsFactory) -> None:
    a = keys(settings_factory())
    b = keys(settings_factory(sentence_max_words=30))
    assert changed(a, b) == ["sentences", "glossary_llm", "translation", "cues"]


def test_source_config_changes_everything(settings_factory: SettingsFactory) -> None:
    a = keys(settings_factory())
    b = keys(settings_factory(sub_lang_priority=["en-GB", "en"]))
    assert changed(a, b) == list(STEPS)


def test_overrides_file_not_in_any_key(settings_factory: SettingsFactory, tmp_path: Path) -> None:
    path = tmp_path / "o.yaml"
    path.write_text("loss: hàm mất mát\n", encoding="utf-8")
    a = keys(settings_factory(overrides_path=path))
    path.write_text("loss: hàm đo sai số\ngradient descent: giảm dần độ dốc\n", encoding="utf-8")
    b = keys(settings_factory(overrides_path=path))
    c = keys(settings_factory(overrides_path=tmp_path / "khac.yaml"))
    assert a == b == c


def test_unrelated_settings_not_in_keys(settings_factory: SettingsFactory) -> None:
    a = keys(settings_factory())
    b = keys(settings_factory(port=9999, cost_warn_usd=10.0, max_retries=5))
    assert a == b


def test_default_prompts_read_from_files(settings: Settings) -> None:
    from vietsub.glossary import glossary_prompt_text
    from vietsub.translate import translate_prompt_text

    assert compute_step_keys(settings) == compute_step_keys(
        settings, glossary_prompt=glossary_prompt_text(), translate_prompt=translate_prompt_text()
    )
