"""API kiểm tra bản dịch (task 7.1, 7.2, design D31)."""

from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Any

import pytest

from tests.conftest import FAKE_KEY
from tests.fakes import FakeLLM, LLMCall
from tests.test_api import EXT, VID, ControlledRunner, make_client, wait_status  # noqa: F401
from tests.test_jobs import ControlledReviewRunner
from tests.test_pipeline import CountingSource, ParamsResponder, _items
from vietsub import review_actions
from vietsub.jobs import JobSpec, RunCallbacks
from vietsub.pipeline import run_pipeline

VID_B = "zyxwvutsrqp"


@pytest.fixture(autouse=True)
def no_real_llm(monkeypatch: pytest.MonkeyPatch) -> None:
    import vietsub.llm

    def deny(*a: Any, **k: Any) -> Any:
        raise AssertionError("không được tạo client OpenAI thật")

    monkeypatch.setattr(vietsub.llm, "OpenAILLM", deny)


def fake_review_runner(settings: Any, fake: FakeLLM):
    def run(spec: JobSpec, cb: RunCallbacks) -> tuple[float, dict | None]:
        if spec.kind == "retranslate":
            return review_actions.retranslate(settings, spec.video_id, list(spec.ids), cb, llm=fake), None
        return review_actions.suggest(settings, spec.video_id, list(spec.phrases), cb, llm=fake)
    return run


@pytest.fixture
def api(make_client: Any):  # noqa: F811
    """Client + settings + manager với video VID đã dịch (câu 5 giữ "parameters")."""
    def make(fake: FakeLLM | None = None, runner: ControlledRunner | None = None, videos=(VID,)):
        client, s, manager = make_client(runner or ControlledRunner())
        for vid in videos:
            run_pipeline(s, vid, llm=FakeLLM(ParamsResponder()), source=CountingSource(10))
        manager.review_runner = fake_review_runner(s, fake or FakeLLM(lambda c: {}))
        return client, s, manager
    return make


def issues_of(body: dict, sid: int) -> list[dict]:
    return next((r["issues"] for r in body["sentences"] if r["id"] == sid), [])


# --- 7.1 đọc --------------------------------------------------------------------------------


def snapshot(*dirs: Path) -> dict[Path, int]:
    return {p: p.stat().st_mtime_ns for d in dirs if d.exists() for p in d.rglob("*")}


def test_review_list_costs_nothing(api: Any) -> None:
    client, s, _ = api()
    before = snapshot(s.cache_dir, s.overrides_path.parent)
    r = client.get(f"/subs/{VID}/review")
    assert r.status_code == 200
    body = r.json()
    row = next(x for x in body["sentences"] if x["id"] == 5)
    assert row["start"] == 12.0 and row["en"].startswith("Line 4") and "parameters" in row["vi"]
    assert row["issues"][0] == {"key": "english_word:5:parameters", "type": "english_word",
                                "words": ["parameters"], "terms": None, "label": None, "ratio": None,
                                "actions": ["translate"], "reason": None, "ignored": False}
    assert body["counts"] == {"english_word": 1} and body["open"] == 1 and body["ignored"] == 0
    assert set(body["estimate"]) == {"retranslate_per_sentence_usd", "suggest_base_usd",
                                     "suggest_per_phrase_usd"}
    assert snapshot(s.cache_dir, s.overrides_path.parent) == before


def test_override_change_visible_immediately(api: Any) -> None:
    client, s, _ = api()
    cache_vi = s.cache_dir / VID / "translation.json"
    data = json.loads(cache_vi.read_text())
    data["3"] = "Ta thêm một linear layer vào cuối mạng."
    cache_vi.write_text(json.dumps(data, ensure_ascii=False))
    sent_path = s.cache_dir / VID / "sentences.json"
    sents = json.loads(sent_path.read_text())
    sents[2]["text"] = "We add a linear layer at the end of the network."
    sent_path.write_text(json.dumps(sents))
    def english(body: dict) -> list:
        return [i["words"] for i in issues_of(body, 3) if i["type"] == "english_word"]

    assert english(client.get(f"/subs/{VID}/review").json()) == [["linear layer"]]
    s.overrides_path.write_text("linear layer: lớp tuyến tính\n", encoding="utf-8")
    assert english(client.get(f"/subs/{VID}/review").json()) == []


def test_review_404_and_missing_allowlist(api: Any) -> None:
    client, s, _ = api()
    assert client.get(f"/subs/{VID_B}/review").status_code == 404
    assert client.get("/subs/bad id/review").status_code == 422
    assert not s.allowlist_path.exists()
    assert client.get(f"/subs/{VID}/review").status_code == 200


def test_broken_user_files_500_with_position(api: Any) -> None:
    client, s, _ = api()
    s.allowlist_path.write_text("- ok\n- [oops\n", encoding="utf-8")
    r = client.get(f"/subs/{VID}/review")
    assert r.status_code == 500 and re.search(rf"{re.escape(str(s.allowlist_path))}:\d+:\d+", r.json()["detail"])
    s.allowlist_path.unlink()
    s.overrides_path.write_text("loss: [oops\n", encoding="utf-8")
    r = client.get(f"/subs/{VID}/review")
    assert r.status_code == 500 and str(s.overrides_path) in r.json()["detail"]


def test_suggest_job_done_via_api(api: Any) -> None:
    fake = FakeLLM(lambda c: {"items": [{"en": "linear layer", "vi": "lớp tuyến tính"}]})
    client, _, _ = api(fake)
    job = client.post(f"/subs/{VID}/review/suggest", json={"phrases": ["linear layer"]}).json()
    body = wait_status(client, job["job_id"], "done")
    assert body["kind"] == "suggest"
    assert body["result"]["items"][0]["en"] == "linear layer" and body["result"]["items"][0]["vi"]


# --- 7.2 ghi --------------------------------------------------------------------------------


def fixed(call: LLMCall) -> dict:
    return {"items": [{"id": i["id"], "vi": f"Dòng {i['id']} có các tham số, loss và gradient descent."}
                      for i in _items(call)]}


def test_retranslate_endpoint(api: Any) -> None:
    client, _, _ = api(FakeLLM(fixed))
    r = client.post(f"/subs/{VID}/review/retranslate", json={"ids": [5, 5]})
    assert r.status_code == 200
    done = wait_status(client, r.json()["job_id"], "done")
    assert done["kind"] == "retranslate" and done["cost_usd"] > 0
    assert issues_of(client.get(f"/subs/{VID}/review").json(), 5) == []
    cue = next(c for c in client.get(f"/subs/{VID}").json()["cues"] if c["id"] == 5)
    assert "tham số" in cue["vi"]


@pytest.mark.parametrize("body", [{"ids": []}, {"ids": [999]}, {"ids": ["x"]}, {}])
def test_retranslate_422(api: Any, body: dict) -> None:
    client, _, manager = api()
    n = len(manager.jobs)
    assert client.post(f"/subs/{VID}/review/retranslate", json=body).status_code == 422
    assert len(manager.jobs) == n


@pytest.mark.parametrize("body", [{"phrases": []}, {"phrases": ["  "]},
                                  {"phrases": [f"w{i}" for i in range(21)]}])
def test_suggest_422(api: Any, body: dict) -> None:
    client, _, _ = api()
    assert client.post(f"/subs/{VID}/review/suggest", json=body).status_code == 422


def test_glossary_endpoint_writes_and_reglossaries(api: Any) -> None:
    client, s, _ = api()
    sent_path = s.cache_dir / VID / "sentences.json"  # câu EN chứa cụm (mục ghi đè chỉ áp khi có trong EN)
    sents = json.loads(sent_path.read_text())
    sents[4]["text"] = "Line 4 has the parameters, the loss and gradient descent."
    sent_path.write_text(json.dumps(sents))
    s.overrides_path.write_text("# nhóm của tôi\nloss: hàm mất mát\n", encoding="utf-8")
    r = client.post(f"/subs/{VID}/review/glossary",
                    json={"terms": [{"en": "parameters", "vi": "tham số của mô hình"}], "exclude": ["jailbreak"]})
    assert r.status_code == 200 and issues_of(r.json(), 5) == []
    text = s.overrides_path.read_text(encoding="utf-8")
    assert text.startswith("# nhóm của tôi\nloss: hàm mất mát\n")
    assert "parameters: tham số của mô hình" in text and "jailbreak: ~" in text
    subs = client.get(f"/subs/{VID}").json()
    assert {g["en"]: g["source"] for g in subs["glossary"]}["parameters"] == "override"
    cue = next(c for c in subs["cues"] if "parameters" in c["vi"])
    assert "parameters" in cue["terms"]


def test_exclude_term_clears_its_missing_term_issues(api: Any) -> None:
    """D37: loại trừ thuật ngữ từ mục "thiếu thuật ngữ" → hết báo thiếu thuật ngữ đó ở mọi câu."""
    client, s, _ = api()
    sent_path = s.cache_dir / VID / "sentences.json"
    sents = json.loads(sent_path.read_text())
    # chỉ sửa câu EN (bản dịch giả không chứa "go"/"softmax") — cues vẫn khớp bản dịch để reglossary chạy được
    for idx, en in enumerate(["Line 0: let's go to the next part.", "Line 1: what goes on? We go on.",
                              "Line 2: the softmax output is ready."]):
        sents[idx]["text"] = en
    sent_path.write_text(json.dumps(sents))
    s.overrides_path.write_text("Go: cờ vây, trò chơi AlphaGo chơi\nsoftmax: hàm chuẩn hoá thành xác suất\n", encoding="utf-8")

    def missing(body: dict) -> dict[int, list]:
        return {r["id"]: [i["terms"][0] for i in r["issues"] if i["type"] == "missing_term"]
                for r in body["sentences"]}

    before = missing(client.get(f"/subs/{VID}/review").json())
    assert before[sents[0]["id"]] == ["Go"] and before[sents[1]["id"]] == ["Go"]
    assert before[sents[2]["id"]] == ["softmax"]
    r = client.post(f"/subs/{VID}/review/glossary", json={"terms": [], "exclude": ["Go"]})
    assert r.status_code == 200, r.text
    after = missing(r.json())
    assert all("Go" not in terms for terms in after.values())
    assert after[sents[2]["id"]] == ["softmax"]  # thuật ngữ khác giữ nguyên
    assert s.overrides_path.read_text(encoding="utf-8") == "Go: ~\nsoftmax: hàm chuẩn hoá thành xác suất\n"
    assert "Go" not in {g["en"] for g in client.get(f"/subs/{VID}").json()["glossary"]}


@pytest.mark.parametrize("body", [
    {"terms": [{"en": "a", "vi": " "}]}, {"terms": [], "exclude": []}, {"exclude": [""]},
    {"terms": [{"en": "a", "vi": "b"}], "exclude": ["A"]},
])
def test_glossary_422_file_untouched(api: Any, body: dict) -> None:
    client, s, _ = api()
    s.overrides_path.write_text("loss: hàm mất mát\n", encoding="utf-8")
    assert client.post(f"/subs/{VID}/review/glossary", json=body).status_code == 422
    assert s.overrides_path.read_text(encoding="utf-8") == "loss: hàm mất mát\n"


def test_ignore_endpoint(api: Any) -> None:
    client, _, _ = api(videos=(VID, VID_B))
    r = client.post(f"/subs/{VID}/review/ignore", json={"key": "english_word:5:parameters", "ignored": True})
    assert r.status_code == 200 and r.json()["open"] == 0 and r.json()["ignored"] == 1
    assert issues_of(r.json(), 5)[0]["ignored"] is True
    assert client.get(f"/subs/{VID_B}/review").json()["open"] == 1
    r = client.post(f"/subs/{VID}/review/ignore", json={"key": "english_word:5:parameters", "ignored": False})
    assert r.json()["open"] == 1
    assert client.post(f"/subs/{VID}/review/ignore", json={"key": " ", "ignored": True}).status_code == 422


def test_allowlist_on_two_videos(api: Any) -> None:
    client, s, _ = api(videos=(VID, VID_B))
    assert client.get(f"/subs/{VID}/review").json()["open"] == 1
    r = client.post("/review/allowlist", json={"word": "parameters"})
    assert r.json() == {"ok": True, "added": True, "unexcluded": []}
    assert client.post("/review/allowlist", json={"word": "Parameters"}).json()["added"] is False
    for vid in (VID, VID_B):
        assert client.get(f"/subs/{vid}/review").json()["open"] == 0
    assert client.post("/review/allowlist", json={"word": ""}).status_code == 422


def test_write_endpoints_409_while_job_running(api: Any) -> None:
    runner = ControlledRunner()
    client, s, manager = api(runner=runner)
    job = client.post("/jobs", json={"video_id": VID, "force": "cues"}).json()
    assert runner.started.wait(5)
    n = len(manager.jobs)
    s.overrides_path.write_text("loss: hàm mất mát\n", encoding="utf-8")
    calls = [
        client.post(f"/subs/{VID}/review/retranslate", json={"ids": [5]}),
        client.post(f"/subs/{VID}/review/suggest", json={"phrases": ["linear layer"]}),
        client.post(f"/subs/{VID}/review/glossary", json={"terms": [{"en": "x y", "vi": "z"}]}),
        client.post(f"/subs/{VID}/review/ignore", json={"key": "english_word:5:parameters", "ignored": True}),
    ]
    assert [c.status_code for c in calls] == [409] * 4
    assert len(manager.jobs) == n and s.overrides_path.read_text(encoding="utf-8") == "loss: hàm mất mát\n"
    assert not (s.cache_dir / VID / "review_state.json").exists()
    assert client.get(f"/subs/{VID}/review").status_code == 200  # đọc vẫn được
    runner.release.set()
    wait_status(client, job["job_id"], "done")


def test_review_endpoints_cors_and_no_key(api: Any) -> None:
    client, s, _ = api()
    origin = {"Origin": f"chrome-extension://{EXT}"}
    ok = client.get(f"/subs/{VID}/review", headers=origin)
    assert ok.headers.get("access-control-allow-origin") == f"chrome-extension://{EXT}"
    bad = client.post("/review/allowlist", json={"word": "x"}, headers={"Origin": "https://www.youtube.com"})
    assert "access-control-allow-origin" not in bad.headers
    responses = [ok, bad,
                 client.get(f"/subs/{VID}/review"),
                 client.post(f"/subs/{VID}/review/retranslate", json={"ids": [999]}),
                 client.post(f"/subs/{VID}/review/ignore", json={"key": "k", "ignored": True}),
                 client.post(f"/subs/{VID}/review/glossary", json={"terms": [{"en": "x y", "vi": "z"}]})]
    for r in responses:
        text = r.text + json.dumps(dict(r.headers))
        assert FAKE_KEY not in text and not re.search(r"sk-[A-Za-z0-9_-]{16,}", text)


def test_review_runner_unused_in_get(api: Any) -> None:
    review = ControlledReviewRunner()
    client, _, manager = api()
    manager.review_runner = review
    client.get(f"/subs/{VID}/review")
    assert review.specs == []


# --- improve-extension-ux 1.4: giải quyết xung đột cho phép/luôn dịch (D45) -----------------

OVR_LAYER = "# nhóm luôn dịch\nmodel: ~   # mô hình\nlayer: ~   # lớp\nloss: hàm mất mát\n"


@pytest.fixture
def reglossary_calls(monkeypatch: pytest.MonkeyPatch) -> list[str]:
    import vietsub.api

    calls: list[str] = []
    real = vietsub.api.reglossary

    def spy(settings: Any, video_id: str) -> Any:
        calls.append(video_id)
        return real(settings, video_id)

    monkeypatch.setattr(vietsub.api, "reglossary", spy)
    return calls


def test_allow_with_resolve(api: Any, reglossary_calls: list[str]) -> None:
    """Scenario "Cho phép kèm giải quyết xung đột"."""
    client, s, _ = api()
    s.overrides_path.write_text(OVR_LAYER, encoding="utf-8")
    r = client.post("/review/allowlist", json={"word": "layer", "resolve": True, "video_id": VID})
    assert r.status_code == 200, r.text
    assert r.json() == {"ok": True, "added": True, "unexcluded": ["layer"]}
    assert "- layer\n" in s.allowlist_path.read_text(encoding="utf-8")
    assert s.overrides_path.read_text(encoding="utf-8") == (
        "# nhóm luôn dịch\nmodel: ~   # mô hình\nloss: hàm mất mát\n")
    assert (s.overrides_path.parent / (s.overrides_path.name + ".bak")).read_text(encoding="utf-8") == OVR_LAYER
    assert reglossary_calls == [VID]


def test_allow_without_resolve_keeps_overrides(api: Any, reglossary_calls: list[str]) -> None:
    """Scenario "Cho phép không kèm giải quyết xung đột" — cũng là request kiểu cũ."""
    client, s, _ = api()
    s.overrides_path.write_text(OVR_LAYER, encoding="utf-8")
    r = client.post("/review/allowlist", json={"word": "layer"})
    assert r.json() == {"ok": True, "added": True, "unexcluded": []}
    assert s.overrides_path.read_text(encoding="utf-8") == OVR_LAYER
    assert reglossary_calls == []
    report = client.get(f"/subs/{VID}/review").json()
    assert report["conflicts"] == [{"allow": "layer", "excluded": "layer"}]


def test_allow_resolve_plural_and_nothing_to_remove(api: Any, reglossary_calls: list[str]) -> None:
    client, s, _ = api()
    s.overrides_path.write_text("parameter: ~\n", encoding="utf-8")
    r = client.post("/review/allowlist", json={"word": "parameters", "resolve": True, "video_id": VID})
    assert r.json()["unexcluded"] == ["parameter"] and s.overrides_path.read_text(encoding="utf-8") == ""
    r = client.post("/review/allowlist", json={"word": "pixel", "resolve": True, "video_id": VID})
    assert r.json() == {"ok": True, "added": True, "unexcluded": []}
    assert reglossary_calls == [VID]  # lần 2 không gỡ gì → không áp lại glossary


def test_allow_resolve_broken_overrides_untouched(api: Any) -> None:
    client, s, _ = api()
    s.allowlist_path.write_text("- input\n", encoding="utf-8")
    s.overrides_path.write_text("layer: ~\nbad: [oops\n", encoding="utf-8")
    r = client.post("/review/allowlist", json={"word": "layer", "resolve": True, "video_id": VID})
    assert r.status_code == 500 and re.search(r":\d+:\d+", r.json()["detail"])
    assert s.allowlist_path.read_bytes() == b"- input\n"
    assert s.overrides_path.read_bytes() == b"layer: ~\nbad: [oops\n"


def test_allow_resolve_second_file_fails_restores_allowlist(api: Any, monkeypatch: pytest.MonkeyPatch) -> None:
    import vietsub.overrides_writer as ow
    from vietsub.glossary import OverridesError

    client, s, _ = api()
    s.allowlist_path.write_text("# đầu\n- input\n", encoding="utf-8")
    s.overrides_path.write_text(OVR_LAYER, encoding="utf-8")

    def boom(path: Path, words: Any) -> list[str]:
        raise OverridesError(path, "giả lập lỗi ghi", None, None)

    monkeypatch.setattr(ow, "remove_excluded", boom)
    r = client.post("/review/allowlist", json={"word": "layer", "resolve": True, "video_id": VID})
    assert r.status_code == 500
    assert s.allowlist_path.read_bytes() == "# đầu\n- input\n".encode()
    assert s.overrides_path.read_text(encoding="utf-8") == OVR_LAYER


def test_allow_unknown_video_and_bad_id(api: Any) -> None:
    client, s, _ = api()
    assert client.post("/review/allowlist", json={"word": "x", "resolve": True,
                                                  "video_id": VID_B}).status_code == 404
    assert client.post("/review/allowlist", json={"word": "x", "video_id": "bad"}).status_code == 422
    assert not s.allowlist_path.exists()


def test_exclude_with_unallow(api: Any) -> None:
    """Scenario "Luôn dịch kèm gỡ khỏi danh sách cho phép"."""
    client, s, _ = api()
    s.allowlist_path.write_text("# đầu\n- input\n- data set\n", encoding="utf-8")
    s.overrides_path.write_text("loss: hàm mất mát\n", encoding="utf-8")
    assert client.get(f"/subs/{VID}/review").json()["conflicts"] == []
    r = client.post(f"/subs/{VID}/review/glossary", json={"exclude": ["data set"], "unallow": ["data set"]})
    assert r.status_code == 200, r.text
    assert r.json()["conflicts"] == [] and r.json()["allowlist"] == ["input"]
    assert "data set: ~" in s.overrides_path.read_text(encoding="utf-8")
    assert s.allowlist_path.read_text(encoding="utf-8") == "# đầu\n- input\n"


def test_keep_excluded_for_existing_conflict(api: Any) -> None:
    """"Giữ luôn dịch": `exclude` đã có là no-op, chỉ gỡ khỏi danh sách cho phép."""
    client, s, _ = api()
    s.allowlist_path.write_text("- data set\n", encoding="utf-8")
    s.overrides_path.write_text("data set: ~\n", encoding="utf-8")
    assert client.get(f"/subs/{VID}/review").json()["conflicts"] == [
        {"allow": "data set", "excluded": "data set"}]
    r = client.post(f"/subs/{VID}/review/glossary", json={"exclude": ["data set"], "unallow": ["data set"]})
    assert r.status_code == 200 and r.json()["conflicts"] == []
    assert s.overrides_path.read_text(encoding="utf-8") == "data set: ~\n"


def test_unallow_broken_overrides_both_untouched(api: Any) -> None:
    """Scenario "File ghi đè hỏng khi có yêu cầu gỡ"."""
    client, s, _ = api()
    s.allowlist_path.write_text("- data set\n", encoding="utf-8")
    s.overrides_path.write_text("loss: [oops\n", encoding="utf-8")
    r = client.post(f"/subs/{VID}/review/glossary", json={"exclude": ["data set"], "unallow": ["data set"]})
    assert r.status_code == 500 and re.search(r":\d+:\d+", r.json()["detail"])
    assert s.allowlist_path.read_bytes() == b"- data set\n"
    assert s.overrides_path.read_bytes() == b"loss: [oops\n"
    assert not (s.allowlist_path.parent / (s.allowlist_path.name + ".bak")).exists()


def test_unallow_second_file_fails_restores_allowlist(api: Any, monkeypatch: pytest.MonkeyPatch) -> None:
    import vietsub.overrides_writer as ow
    from vietsub.glossary import OverridesError

    client, s, _ = api()
    s.allowlist_path.write_text("- data set\n", encoding="utf-8")

    def boom(path: Path, *a: Any, **k: Any) -> None:
        raise OverridesError(path, "giả lập lỗi ghi", None, None)

    monkeypatch.setattr(ow, "apply_override_edits", boom)
    r = client.post(f"/subs/{VID}/review/glossary", json={"exclude": ["data set"], "unallow": ["data set"]})
    assert r.status_code == 500
    assert s.allowlist_path.read_bytes() == b"- data set\n"


@pytest.mark.parametrize("unallow", [[""], ["  "], [f"w{i}" for i in range(21)]])
def test_unallow_422(api: Any, unallow: list[str]) -> None:
    client, s, _ = api()
    s.allowlist_path.write_text("- data set\n", encoding="utf-8")
    r = client.post(f"/subs/{VID}/review/glossary", json={"exclude": ["data set"], "unallow": unallow})
    assert r.status_code == 422
    assert s.allowlist_path.read_bytes() == b"- data set\n"


def test_resolve_endpoints_409_while_job_running(api: Any) -> None:
    runner = ControlledRunner()
    client, s, _ = api(runner=runner)
    job = client.post("/jobs", json={"video_id": VID, "force": "cues"}).json()
    assert runner.started.wait(5)
    s.allowlist_path.write_text("- data set\n", encoding="utf-8")
    s.overrides_path.write_text("layer: ~\n", encoding="utf-8")
    calls = [
        client.post("/review/allowlist", json={"word": "layer", "resolve": True, "video_id": VID}),
        client.post(f"/subs/{VID}/review/glossary", json={"exclude": ["data set"], "unallow": ["data set"]}),
    ]
    assert [c.status_code for c in calls] == [409, 409]
    assert s.allowlist_path.read_bytes() == b"- data set\n"
    assert s.overrides_path.read_bytes() == b"layer: ~\n"
    runner.release.set()
    wait_status(client, job["job_id"], "done")
