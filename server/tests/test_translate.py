from __future__ import annotations

import json
import re

import pytest

from tests.fakes import FakeLLM, LLMCall
from vietsub.llm import LLMError
from vietsub.models import KeepTerm, Sentence, Usage
from vietsub.terms import keep_list
from vietsub.translate import TranslateConfig, TranslationError, Translator, TranslationOut
from vietsub.validate import check_chunk, compute_warnings, length_ratio

KEEP = [
    KeepTerm(en="gradient descent", reading="ˈɡreɪ.di.ənt dɪˈsent"),
    KeepTerm(en="loss", reading="lɒs"),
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


def make(fake: FakeLLM, sents: list[Sentence], keep: list[KeepTerm] | None = None,
         **cfg: int) -> tuple[Translator, dict[int, str], list[Usage]]:
    saved: dict[int, str] = {}
    usages: list[Usage] = []
    config = TranslateConfig(model="gpt-5.4-mini", reasoning_effort="low",
                             **{"chunk_size": 40, **cfg})
    tr = Translator(client=fake, config=config, sentences=sents, keep_terms=KEEP if keep is None else keep,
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
    assert fixed == "## Tóm tắt video\nBài giảng tối ưu."  # không có khối glossary
    # phần thay đổi nằm cuối và khác nhau giữa các cụm
    assert fake.calls[0].messages[2] != fake.calls[1].messages[2]
    assert all(c.schema is TranslationOut for c in fake.calls)


def test_payload_lists_required_terms() -> None:
    """Scenario "Câu chứa hai thuật ngữ"."""
    fake = FakeLLM(good)
    sents = [Sentence(id=1, start=0, end=3, text="We minimize the loss with gradient descent.")]
    tr, _, _ = make(fake, sents)
    tr.run({})
    assert payload(fake.calls[0])[0]["terms"] == ["loss", "gradient descent"]


def test_allowlist_word_is_kept_in_request() -> None:
    """Scenario "Từ trong danh sách cho phép": từ của người dùng vào `terms` của câu."""
    fake = FakeLLM(lambda call: {"items": [{"id": 1, "vi": "Internet đã thay đổi mọi thứ."}]})
    sents = [Sentence(id=1, start=0, end=3, text="The internet changed everything.")]
    tr, saved, _ = make(fake, sents, keep=keep_list(KEEP, ["internet"]))
    tr.run({})
    assert payload(fake.calls[0])[0]["terms"] == ["internet"]
    assert "internet" in saved[1].lower()


def test_request_has_no_term_meanings() -> None:
    """Scenario "Request dịch không có nghĩa thuật ngữ"."""
    fake = FakeLLM(good)
    tr, _, _ = make(fake, sentences(3))
    tr.run({})
    text = fake.calls[0].text
    assert '"gradient descent"' in text
    for leaked in ("lɒs", "ˈɡreɪ", "phương pháp", "hàm mất mát", "## Glossary"):
        assert leaked not in text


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


# --- Bản dịch bỏ mất thuật ngữ: không dịch lại, không cảnh báo (D115) ------------------------


def test_dropped_term_no_retranslation_no_warning() -> None:
    def respond(call: LLMCall) -> dict:
        return {"items": [{"id": p["id"], "vi": f"Câu {p['id']} tối thiểu hoá loss bằng phương pháp hạ dốc."}
                          for p in payload(call)]}

    fake = FakeLLM(respond)
    sents = sentences(40)
    tr, saved, _ = make(fake, sents)
    tr.run({})
    assert len(fake.calls) == 1  # không có request dịch lại
    assert saved[1] == "Câu 1 tối thiểu hoá loss bằng phương pháp hạ dốc."
    assert compute_warnings(sents, saved, KEEP, min_length_ratio=0.6) == []


def test_length_ratio_warning() -> None:
    sents = [Sentence(id=1, start=0, end=5, text="We minimize the loss with gradient descent today.")]
    warnings = compute_warnings(sents, {1: "loss gradient descent"}, KEEP, 0.6)
    assert [w.type for w in warnings] == ["length_ratio"]
    assert warnings[0].ratio is not None and warnings[0].ratio < 0.6
    assert compute_warnings(sents, {}, KEEP, 0.6) == []
    assert length_ratio("", "x") == 1.0


# --- vòng 2: dạng viết của thuật ngữ, câu ngắn, cache key ------------------


def test_payload_terms_keep_source_casing() -> None:
    from vietsub.terms import surface_terms

    glossary = [*KEEP, KeepTerm(en="AI"), KeepTerm(en="neural network")]
    assert surface_terms("Gradient Descent trains Neural Networks with ai and the loss.", glossary) == [
        "Gradient Descent", "Neural Networks", "ai", "loss",
    ]
    assert surface_terms("loss, then Loss again", glossary) == ["loss"]


def test_short_sentences_skip_length_ratio() -> None:
    sents = [Sentence(id=1, start=0, end=1, text="Yeah."),
             Sentence(id=2, start=1, end=2, text="It's slightly biased.")]
    assert compute_warnings(sents, {1: "Ừ.", 2: "Nó hơi lệch."}, KEEP, 0.6) == []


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


# --- add-translation-review 4.1, 4.2: lời nhắc chung, tự dịch lại chữ lạ (D26) -------------

from vietsub.translate import build_chunk_message  # noqa: E402


def test_notes_block_replaces_term_reminder_block() -> None:
    s = sentences(2)
    msg = build_chunk_message(s, [], [], KEEP, {2: ["lưu ý A", "lưu ý B"]})["content"]
    assert "## Lưu ý khi dịch lại\n\n- id 2: lưu ý A\n- id 2: lưu ý B" in msg
    assert "Nhắc lại thuật ngữ bắt buộc" not in msg
    assert "Lưu ý khi dịch lại" not in build_chunk_message(s, [], [], KEEP)["content"]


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
