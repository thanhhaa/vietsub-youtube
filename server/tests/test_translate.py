from __future__ import annotations

import json
import re

import pytest

from tests.fakes import FakeLLM, LLMCall
from vietsub.llm import LLMError
from vietsub.models import GlossaryTerm, Sentence, Usage
from vietsub.translate import TranslateConfig, TranslationError, Translator, TranslationOut
from vietsub.validate import check_chunk, compute_warnings, length_ratio, missing_terms

GLOSSARY = [
    GlossaryTerm(en="gradient descent", vi="phương pháp giảm dần độ dốc"),
    GlossaryTerm(en="loss", vi="hàm mất mát"),
]


def sentences(n: int) -> list[Sentence]:
    return [
        Sentence(id=i, start=float(i * 10), end=float(i * 10 + 9),
                 text=f"Sentence {i} about the loss with gradient descent.")
        for i in range(1, n + 1)
    ]


def payload(call: LLMCall) -> list[dict]:
    text = call.messages[-1]["content"]
    block = text.split("## Câu cần dịch\n\n", 1)[1].split("\n\n## Ngữ cảnh sau", 1)[0]
    return json.loads(block)


def good(call: LLMCall) -> dict:
    return {"items": [{"id": p["id"], "vi": f"Câu {p['id']} về loss với gradient descent."}
                      for p in payload(call)]}


def make(fake: FakeLLM, sents: list[Sentence], **cfg: int) -> tuple[Translator, dict[int, str], list[Usage]]:
    saved: dict[int, str] = {}
    usages: list[Usage] = []
    config = TranslateConfig(model="gpt-5.4-mini", reasoning_effort="low",
                             **{"chunk_size": 40, **cfg})
    tr = Translator(client=fake, config=config, sentences=sents, glossary=GLOSSARY,
                    summary="Bài giảng tối ưu.", on_chunk=saved.update, on_usage=usages.append)
    return tr, saved, usages


# --- 4.2 prompt -------------------------------------------------------------


def test_prompt_prefix_identical_across_chunks() -> None:
    fake = FakeLLM(good)
    tr, saved, _ = make(fake, sentences(100))
    tr.run({})
    assert len(fake.calls) == 3
    prefixes = [c.messages[:2] for c in fake.calls]
    assert prefixes[0] == prefixes[1] == prefixes[2]
    assert fake.calls[0].messages[0]["role"] == "developer"
    assert "Đủ ý" in fake.calls[0].messages[0]["content"]
    fixed = fake.calls[0].messages[1]["content"]
    assert "Bài giảng tối ưu." in fixed and "gradient descent — phương pháp giảm dần độ dốc" in fixed
    # phần thay đổi nằm cuối và khác nhau giữa các cụm
    assert fake.calls[0].messages[2] != fake.calls[1].messages[2]
    assert all(c.schema is TranslationOut for c in fake.calls)


def test_payload_lists_required_terms() -> None:
    fake = FakeLLM(good)
    tr, _, _ = make(fake, sentences(3))
    tr.run({})
    assert payload(fake.calls[0])[0]["terms"] == ["loss", "gradient descent"]


# --- 4.3 chia cụm, ngữ cảnh, ghi dần ---------------------------------------


def test_context_is_read_only_and_not_in_items() -> None:
    fake = FakeLLM(good)
    sents = sentences(90)
    tr, saved, _ = make(fake, sents)
    tr.run({})
    second = fake.calls[1]
    ids = [p["id"] for p in payload(second)]
    assert ids == list(range(41, 81))
    text = second.messages[-1]["content"]
    before = text.split("## Câu cần dịch")[0]
    after = text.split("## Ngữ cảnh sau (chỉ đọc, không dịch)")[1]
    for i in range(36, 41):
        assert f"Sentence {i} about" in before
    assert "Sentence 35 about" not in before
    for i in range(81, 84):
        assert f"Sentence {i} about" in after
    assert "Sentence 84 about" not in after
    assert set(saved) == {s.id for s in sents}
    first_before = fake.calls[0].messages[-1]["content"].split("## Câu cần dịch")[0]
    assert "(không có)" in first_before


def test_writes_incrementally_and_skips_existing() -> None:
    sents = sentences(100)
    snapshots: list[int] = []
    fake = FakeLLM(good)
    tr, saved, _ = make(fake, sents)
    tr.on_chunk = lambda d: (saved.update(d), snapshots.append(len(saved)))  # type: ignore[assignment]
    existing = {s.id: "đã có" for s in sents[:40]}
    tr.run(existing)
    assert len(fake.calls) == 2
    assert snapshots == [40, 60]
    assert min(saved) == 41


def test_progress_and_usage_reported() -> None:
    progress: list[float] = []
    fake = FakeLLM(good)
    tr, _, usages = make(fake, sentences(80))
    tr.on_progress = progress.append
    tr.run({})
    assert progress == [0.0, 0.5, 1.0]
    assert len(usages) == 2 and usages[0].tokens_in == 100


# --- 4.4 kiểm tra, retry, chia đôi -----------------------------------------


def test_missing_one_item_is_retried() -> None:
    attempts = {"n": 0}

    def respond(call: LLMCall) -> dict:
        attempts["n"] += 1
        out = good(call)
        if attempts["n"] == 1:
            out["items"] = out["items"][:-1]  # 39/40
        return out

    fake = FakeLLM(respond)
    tr, saved, usages = make(fake, sentences(40))
    tr.run({})
    assert len(fake.calls) == 2
    assert len(saved) == 40
    assert len(usages) == 2  # lần bị từ chối vẫn tính token


def test_empty_translation_is_retried() -> None:
    attempts = {"n": 0}

    def respond(call: LLMCall) -> dict:
        attempts["n"] += 1
        out = good(call)
        if attempts["n"] == 1:
            out["items"][3]["vi"] = "   "
        return out

    fake = FakeLLM(respond)
    tr, saved, _ = make(fake, sentences(10))
    tr.run({})
    assert len(fake.calls) == 2 and saved[4].startswith("Câu 4")


def test_unparseable_response_is_retried_and_usage_counted() -> None:
    attempts = {"n": 0}

    def respond(call: LLMCall) -> dict:
        attempts["n"] += 1
        if attempts["n"] == 1:
            raise LLMError("không parse được", Usage(tokens_in=7))
        return good(call)

    fake = FakeLLM(respond)
    tr, saved, usages = make(fake, sentences(5))
    tr.run({})
    assert usages[0].tokens_in == 7 and len(saved) == 5


def test_persistent_failure_splits_then_errors_with_time_range() -> None:
    def respond(call: LLMCall) -> dict:
        items = payload(call)
        out = good(call)
        if any(p["id"] == 17 for p in items):
            out["items"] = [i for i in out["items"] if i["id"] != 17]
        return out

    fake = FakeLLM(respond)
    sents = sentences(40)
    tr, saved, _ = make(fake, sents)
    with pytest.raises(TranslationError) as info:
        tr.run({})
    sizes = [len(payload(c)) for c in fake.calls]
    # 40 ×3 lần → 20 (1–20 lỗi ×3) → 10 (1–10 ok) → 10 (11–20 lỗi ×3) → 5 (11–15 ok) → 5 (16–20 ×3) → dừng
    assert sizes == [40, 40, 40, 20, 20, 20, 10, 10, 10, 10, 5, 5, 5, 5]
    err = info.value
    assert (err.first_id, err.last_id) == (16, 20)
    assert "02:40" in str(err) and "03:29" in str(err)
    assert set(saved) == set(range(1, 16))


def test_check_chunk() -> None:
    assert check_chunk([1, 2], [(1, "a"), (2, "b")]) == []
    assert check_chunk([1, 2], [(1, "a")]) == ["thiếu id [2]"]
    assert check_chunk([1, 2], [(1, "a"), (2, "b"), (3, "c")]) == ["id thừa 3"]
    assert check_chunk([1, 2], [(1, "a"), (1, "b"), (2, "c")]) == ["id trùng 1"]
    assert check_chunk([1], [(1, "")]) == ["bản dịch rỗng cho id 1"]


# --- 4.4 cảnh báo thiếu thuật ngữ, không dịch lại ---------------------------


def test_missing_term_warning_without_retranslation() -> None:
    def respond(call: LLMCall) -> dict:
        return {"items": [{"id": p["id"], "vi": f"Câu {p['id']} tối thiểu hoá loss bằng phương pháp hạ dốc."}
                          for p in payload(call)]}

    fake = FakeLLM(respond)
    sents = sentences(40)
    tr, saved, _ = make(fake, sents)
    tr.run({})
    assert len(fake.calls) == 1  # không có request dịch lại
    warnings = compute_warnings(sents, saved, GLOSSARY, min_length_ratio=0.6)
    missing = [w for w in warnings if w.type == "missing_term"]
    assert len(missing) == 40
    assert missing[0].model_dump(exclude_none=True) == {
        "type": "missing_term", "id": 1, "terms": ["gradient descent"],
    }


def test_length_ratio_warning() -> None:
    sents = [Sentence(id=1, start=0, end=5, text="We minimize the loss with gradient descent today.")]
    warnings = compute_warnings(sents, {1: "loss gradient descent"}, GLOSSARY, 0.6)
    assert [w.type for w in warnings] == ["length_ratio"]
    assert warnings[0].ratio is not None and warnings[0].ratio < 0.6
    assert compute_warnings(sents, {}, GLOSSARY, 0.6) == []
    assert length_ratio("", "x") == 1.0


def test_missing_terms_helper() -> None:
    en = "We minimize the loss with gradient descent."
    assert missing_terms(en, "Chúng ta tối thiểu hoá loss bằng gradient descent.", GLOSSARY) == []
    assert missing_terms(en, "Chúng ta giảm mất mát.", GLOSSARY) == ["loss", "gradient descent"]


# --- vòng 2: dạng viết của thuật ngữ, câu ngắn, cache key ------------------


def test_payload_terms_keep_source_casing() -> None:
    from vietsub.translate import surface_terms

    glossary = [*GLOSSARY, GlossaryTerm(en="AI", vi="trí tuệ nhân tạo"),
                GlossaryTerm(en="neural network", vi="mạng nơ-ron")]
    assert surface_terms("Gradient Descent trains Neural Networks with ai and the loss.", glossary) == [
        "Gradient Descent", "Neural Networks", "ai", "loss",
    ]
    assert surface_terms("loss, then Loss again", glossary) == ["loss"]


def test_short_sentences_skip_length_ratio() -> None:
    sents = [Sentence(id=1, start=0, end=1, text="Yeah."),
             Sentence(id=2, start=1, end=2, text="It's slightly biased.")]
    assert compute_warnings(sents, {1: "Ừ.", 2: "Nó hơi lệch."}, GLOSSARY, 0.6) == []


def test_cache_key_passed_to_client() -> None:
    fake = FakeLLM(good)
    tr, _, _ = make(fake, sentences(3))
    tr.config = TranslateConfig(model="m", reasoning_effort="low", cache_key="vietsub-translate-x")
    tr.run({})
    assert fake.calls[0].cache_key == "vietsub-translate-x"


def test_rejected_chunk_is_logged(caplog: pytest.LogCaptureFixture) -> None:
    import logging

    attempts = {"n": 0}

    def respond(call: LLMCall) -> dict:
        attempts["n"] += 1
        out = good(call)
        if attempts["n"] == 1:
            out["items"] = out["items"][:-1]
        return out

    tr, _, _ = make(FakeLLM(respond), sentences(5))
    with caplog.at_level(logging.WARNING):
        tr.run({})
    assert "Cụm câu 1–5 bị từ chối (lần 1): thiếu id [5]" in caplog.text


# --- 7.2 dịch lại thuật ngữ override ---------------------------------------------

from vietsub.models import GlossaryEntry  # noqa: E402

GD_OVERRIDE = GlossaryEntry(en="gradient descent", vi="phương pháp giảm dần độ dốc", source="override")
LOSS_LLM = GlossaryEntry(en="loss", vi="hàm mất mát", source="llm")
FINAL_LLM = GlossaryEntry(en="final project", vi="đồ án cuối kỳ", source="llm")


def make_g(fake: FakeLLM, sents: list[Sentence], glossary: list, term_retries: int = 1):
    saved: dict[int, str] = {}
    cfg = TranslateConfig(model="m", reasoning_effort="low", chunk_size=40, term_retries=term_retries)
    tr = Translator(client=fake, config=cfg, sentences=sents, glossary=glossary, summary="s",
                    on_chunk=saved.update, on_usage=lambda u: None)
    return tr, saved


def test_override_term_missing_is_retranslated() -> None:
    def respond(call: LLMCall) -> dict:
        retry = "## Lưu ý khi dịch lại" in call.messages[-1]["content"]
        return {"items": [{"id": p["id"], "vi": f"Câu {p['id']} giảm loss bằng "
                           + ("gradient descent." if retry or p["id"] % 2 else "phương pháp hạ dốc.")}
                          for p in payload(call)]}

    fake = FakeLLM(respond)
    sents = sentences(6)
    tr, saved = make_g(fake, sents, [GD_OVERRIDE, LOSS_LLM])
    tr.run({})
    assert len(fake.calls) == 2
    retry_call = fake.calls[1]
    assert [p["id"] for p in payload(retry_call)] == [2, 4, 6]  # chỉ câu thiếu
    assert 'id 2: bản dịch trước bị thiếu, lần này MUST giữ nguyên văn tiếng Anh "gradient descent"' in retry_call.messages[-1]["content"]
    assert retry_call.messages[:2] == fake.calls[0].messages[:2]  # giữ tiền tố cache
    assert all("gradient descent" in v for v in saved.values())
    assert compute_warnings(sents, saved, [GD_OVERRIDE, LOSS_LLM], 0.6) == []


def test_override_term_always_missing_warns_after_retries() -> None:
    def respond(call: LLMCall) -> dict:
        return {"items": [{"id": p["id"], "vi": f"Câu {p['id']} giảm loss bằng phương pháp hạ dốc."}
                          for p in payload(call)]}

    fake = FakeLLM(respond)
    sents = sentences(3)
    tr, saved = make_g(fake, sents, [GD_OVERRIDE, LOSS_LLM], term_retries=2)
    tr.run({})
    assert len(fake.calls) == 3  # 1 + term_retries
    w = compute_warnings(sents, saved, [GD_OVERRIDE, LOSS_LLM], 0.6)
    assert [(x.type, x.id, x.terms) for x in w] == [("missing_term", i, ["gradient descent"]) for i in (1, 2, 3)]


def test_llm_term_missing_is_not_retranslated() -> None:
    sents = [Sentence(id=1, start=0, end=5, text="35% of the grade will be a final project.")]
    fake = FakeLLM(lambda call: {"items": [{"id": 1, "vi": "35% điểm số sẽ là đồ án cuối kỳ."}]})
    tr, saved = make_g(fake, sents, [FINAL_LLM])
    tr.run({})
    assert len(fake.calls) == 1
    w = compute_warnings(sents, saved, [FINAL_LLM], 0.6)
    assert [(x.type, x.terms) for x in w] == [("missing_term", ["final project"])]


def test_keeps_version_with_fewer_missing_terms() -> None:
    two = GlossaryEntry(en="learning rate", vi="tốc độ học", source="override")
    sents = [Sentence(id=1, start=0, end=5, text="Gradient descent with a learning rate and a long tail.")]
    replies = iter([
        {"items": [{"id": 1, "vi": "Gradient descent với một tốc độ học và một đuôi dài."}]},  # thiếu 1
        {"items": [{"id": 1, "vi": "Phương pháp hạ dốc với tốc độ học và một đuôi dài."}]},  # thiếu 2
    ])
    fake = FakeLLM(lambda call: next(replies))
    tr, saved = make_g(fake, sents, [GD_OVERRIDE, two])
    tr.run({})
    assert saved[1].startswith("Gradient descent")


def test_invalid_retry_response_keeps_original() -> None:
    replies = iter([
        {"items": [{"id": 1, "vi": "Câu 1 giảm loss bằng phương pháp hạ dốc."},
                   {"id": 2, "vi": "Câu 2 giảm loss bằng phương pháp hạ dốc."}]},
        {"items": [{"id": 1, "vi": "Câu 1 giảm loss bằng gradient descent."}]},  # thiếu id 2 → từ chối
    ])
    fake = FakeLLM(lambda call: next(replies))
    tr, saved = make_g(fake, sentences(2), [GD_OVERRIDE])
    tr.run({})
    assert saved == {1: "Câu 1 giảm loss bằng phương pháp hạ dốc.", 2: "Câu 2 giảm loss bằng phương pháp hạ dốc."}


# --- add-translation-review 4.1, 4.2: lời nhắc chung, tự dịch lại chữ lạ (D26) -------------

from vietsub.translate import build_chunk_message  # noqa: E402


def test_notes_block_replaces_term_reminder_block() -> None:
    s = sentences(2)
    msg = build_chunk_message(s, [], [], GLOSSARY, {2: ["lưu ý A", "lưu ý B"]})["content"]
    assert "## Lưu ý khi dịch lại\n\n- id 2: lưu ý A\n- id 2: lưu ý B" in msg
    assert "Nhắc lại thuật ngữ bắt buộc" not in msg
    assert "Lưu ý khi dịch lại" not in build_chunk_message(s, [], [], GLOSSARY)["content"]


def _script_case(retry_vi: str | None) -> tuple[FakeLLM, dict[int, str], list[Usage]]:
    sents = [Sentence(id=1, start=0, end=2, text="Does that make sense?"),
             Sentence(id=2, start=2, end=4, text="Yes, it does make sense.")]

    def respond(call: LLMCall) -> dict:
        ids = [p["id"] for p in payload(call)]
        if "Lưu ý khi dịch lại" in call.messages[-1]["content"]:
            if retry_vi is None:
                raise LLMError("hỏng", Usage(tokens_in=7))
            return {"items": [{"id": 1, "vi": retry_vi}]}
        return {"items": [{"id": i, "vi": "Như vậy có منط?" if i == 1 else "Đúng, hợp lý."}
                          for i in ids]}

    fake = FakeLLM(respond)
    tr, saved, usages = make(fake, sents)
    tr.run({})
    return fake, saved, usages


def test_foreign_script_retried_once_and_fixed() -> None:
    fake, saved, usages = _script_case("Như vậy có hợp lý không?")
    assert len(fake.calls) == 2
    retry = fake.calls[1]
    assert [p["id"] for p in payload(retry)] == [1]
    assert "«منط»" in retry.messages[-1]["content"]
    assert retry.messages[:2] == fake.calls[0].messages[:2]
    assert saved[1] == "Như vậy có hợp lý không?" and saved[2] == "Đúng, hợp lý."
    assert len(usages) == 2  # token lần dịch lại cộng vào cùng bước
    sents = [Sentence(id=1, start=0, end=2, text="Does that make sense?")]
    assert not [w for w in compute_warnings(sents, saved, [], 0.6) if w.type == "foreign_script"]


def test_foreign_script_still_present_keeps_fewer_and_warns() -> None:
    fake, saved, _ = _script_case("Như vậy có смысл không?")  # nhiều chữ lạ hơn bản đầu
    assert len(fake.calls) == 2  # không có lần thứ hai
    assert saved[1] == "Như vậy có منط?"
    sents = [Sentence(id=1, start=0, end=2, text="Does that make sense?")]
    w = [x for x in compute_warnings(sents, saved, [], 0.6) if x.type == "foreign_script"]
    assert [(x.id, x.words) for x in w] == [(1, ["منط"])]


def test_foreign_script_retry_failure_is_ignored() -> None:
    fake, saved, usages = _script_case(None)
    assert len(fake.calls) == 2 and saved[1] == "Như vậy có منط?"
    assert usages[-1].tokens_in == 7


def test_no_foreign_script_no_retry() -> None:
    fake = FakeLLM(good)
    tr, saved, _ = make(fake, sentences(5))
    tr.run({})
    assert len(fake.calls) == 1
