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
    code trước thay đổi (commit 03c29e6) với cấu hình mặc định; chỉ khoá `sentences` được phép đổi (D25).
    align-cue-timing cố ý đổi khoá `cues` (phiên bản bước D68, cấu hình `cue_linger_seconds` D73)."""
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
    assert step_key("cues", settings, hashes, **prompts) != (
        "a7a101fcaca7e9404c8f6c9134257c0b44affa4fa4b79f4fe69b2b70cff27f34")
    assert step_key("sentences", settings, hashes, **prompts) != (
        "9e688ba46249815b3ab1f04125efcf28c20e6b2f3949f9dba7c6950c88a8f62c")


# --- D68: phiên bản theo bước ------------------------------------------------

# Khoá tính bằng công thức trước align-cue-timing (Settings mặc định, INPUTS/PROMPTS ở trên).
# Khoá `source` trùng `meta.json` thật của 29RNfxge9ws và 6FkRvTtUc-o.
OLD_KEYS = {
    "source": "11545394db4763b0d9428aea3c81cbc1ef6bf3a43e2a1340e8e7c0ea43b60354",
    "sentences": "0cd20a94a00593977e9abbbfba6ec2b5672eb1307e579a2de418b70202e75eb8",
    "glossary_llm": "623c70a6459ffd5b2330a19b44ca0bb0705fd4a2426aa607f169efeefbab05a9",
    "translation": "600e13a98fac1635b2bf6b47e5ebccac9fd90a799555bc25501c70c92b866db3",
    "cues": "f49a8f1b12333568112f1e552a6fafe84072a496726222be0f578e18d2869266",
}


def test_unversioned_steps_keep_old_keys(settings: Settings) -> None:
    k = keys(settings)
    for step in ("source", "glossary_llm", "translation"):
        assert k[step] == OLD_KEYS[step], step


def test_versioned_steps_get_new_keys(settings: Settings) -> None:
    k = keys(settings)
    assert k["sentences"] != OLD_KEYS["sentences"]
    assert k["cues"] != OLD_KEYS["cues"]


def test_step_version_bump_changes_only_that_step(settings: Settings) -> None:
    from vietsub.cache import STEP_VERSIONS

    bumped = {**STEP_VERSIONS, "sentences": STEP_VERSIONS["sentences"] + 1}
    assert changed(keys(settings), keys(settings, step_versions=bumped)) == ["sentences"]


# --- D75: stale_from ---------------------------------------------------------


def _fresh_cache(settings: Settings) -> VideoCache:
    """Cache đủ 5 bước với khoá khớp cấu hình hiện tại."""
    cache = VideoCache(settings.cache_dir, "abcdefghijk")
    contents = {
        "source": [{"start": 0.0, "end": 1.0, "text": "Hi."}],
        "sentences": [{"id": 1, "start": 0.0, "end": 1.0, "text": "Hi."}],
        "glossary_llm": {"summary": "s", "terms": []},
        "translation": {"1": "Chào."},
        "cues": {"video_id": "abcdefghijk", "glossary": [], "cues": [], "meta": {}},
    }
    meta = Meta()
    for step in STEPS:
        cache.write_step(step, contents[step])
        meta.step_keys[step] = StepKeys(settings, cache)[step]
    cache.save_meta(meta)
    return cache


def test_stale_from_null_when_all_fresh(settings: Settings) -> None:
    assert _fresh_cache(settings).stale_from(settings) is None


def test_stale_from_sentences_after_version_bump(
    settings: Settings, monkeypatch: pytest.MonkeyPatch
) -> None:
    from vietsub import cache as cache_mod

    cache = _fresh_cache(settings)
    monkeypatch.setitem(cache_mod.STEP_VERSIONS, "sentences", cache_mod.STEP_VERSIONS["sentences"] + 1)
    assert cache.stale_from(settings) == "sentences"


def test_stale_from_glossary_after_partial_run(settings: Settings) -> None:
    # Lần chạy lỗi: sentences.json đã ghi mới (khoá mới), glossary/translation/cues còn cũ.
    cache = _fresh_cache(settings)
    cache.write_step("sentences", [{"id": 1, "start": 0.0, "end": 1.2, "text": "Hi there."}])
    meta = cache.load_meta()
    meta.step_keys["sentences"] = StepKeys(settings, cache)["sentences"]
    cache.save_meta(meta)
    before = {p.name: p.read_bytes() for p in cache.dir.iterdir()}
    assert cache.stale_from(settings) == "glossary"
    assert {p.name: p.read_bytes() for p in cache.dir.iterdir()} == before  # chỉ đọc


def test_stale_from_null_on_broken_meta(settings: Settings) -> None:
    cache = _fresh_cache(settings)
    cache.meta_path.write_text("{hỏng", encoding="utf-8")
    assert cache.stale_from(settings) is None


def test_stale_from_missing_output(settings: Settings) -> None:
    cache = _fresh_cache(settings)
    cache.step_path("translation").unlink()
    assert cache.stale_from(settings) == "translation"


def test_stale_from_uses_given_prompts(settings: Settings) -> None:
    """D81: prompt truyền vào thay cho file prompt; mặc định vẫn đọc file như cũ."""
    from vietsub.glossary import glossary_prompt_text
    from vietsub.translate import translate_prompt_text

    cache = _fresh_cache(settings)
    assert cache.stale_from(settings) is None
    real = {"glossary_prompt": glossary_prompt_text(), "translate_prompt": translate_prompt_text()}
    assert cache.stale_from(settings, **real) is None
    assert cache.stale_from(settings, **{**real, "glossary_prompt": "prompt khác"}) == "glossary"
    assert cache.stale_from(settings, **{**real, "translate_prompt": "prompt khác"}) == "translation"


# --- add-transcribe-providers 1.4: khoá bước `source` giữ nguyên (D102) ------------------------


def test_source_key_unchanged_by_transcribe_providers(settings_factory: SettingsFactory) -> None:
    """Video đã chép lời bằng whisper không bị báo cũ: khoá `source` với cấu hình mặc định mới bằng
    đúng khoá tính theo code trước thay đổi (trùng `meta.json` thật của 29RNfxge9ws, 6FkRvTtUc-o)."""
    assert keys(settings_factory())["source"] == OLD_KEYS["source"]
    variants = [
        settings_factory(transcribe_providers=["whisper"]),
        settings_factory(transcribe_providers=["assemblyai", "deepgram"]),
        settings_factory(deepgram_api_key="dg-x", revai_access_token="rev-x",
                         assemblyai_api_key="aai-x"),
        settings_factory(transcribe_max_attempts=2, transcribe_timeout_seconds=30),
    ]
    for s in variants:
        assert keys(s) == keys(settings_factory())
    assert set(step_configs_source_keys()) == {
        "allow_auto_captions", "sub_lang_priority", "transcribe_model", "audio_chunk_seconds"}


def step_configs_source_keys() -> list[str]:
    from vietsub.cache import step_configs

    return list(step_configs(Settings(_env_file=None), **PROMPTS)["source"])
