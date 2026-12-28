"""Soát workflow GitHub Actions (spec platform-support "Kiểm tra tự động dùng quyền tối thiểu", D142)."""

from __future__ import annotations

import re
import tomllib
from pathlib import Path
from typing import Any

import pytest
import yaml

from vietsub.config import SERVER_DIR

WORKFLOWS = sorted(p for p in (SERVER_DIR.parent / ".github" / "workflows").glob("*.y*ml"))
CI = SERVER_DIR.parent / ".github" / "workflows" / "ci.yml"
PINNED = re.compile(r"^[^@\s]+@(?:[0-9a-f]{40}|sha256:[0-9a-f]{64})$")


def load(path: Path) -> dict[Any, Any]:
    data = yaml.safe_load(path.read_text(encoding="utf-8"))
    assert isinstance(data, dict)
    return data


def uses(workflow: dict[Any, Any]) -> list[str]:
    """Mọi `uses:` của job (workflow dùng lại) và của step."""
    found: list[str] = []
    for job in workflow["jobs"].values():
        found += [job["uses"]] if "uses" in job else []
        found += [step["uses"] for step in job.get("steps", []) if "uses" in step]
    return found


def unpinned(workflow: dict[Any, Any]) -> list[str]:
    return [u for u in uses(workflow) if not u.startswith("./") and not PINNED.match(u)]


def test_ci_workflow_exists() -> None:
    assert CI in WORKFLOWS


@pytest.mark.parametrize("path", WORKFLOWS, ids=lambda p: p.name)
def test_workflow_pins_actions_and_reads_only(path: Path) -> None:
    """Scenario "Soát workflow"."""
    workflow = load(path)
    assert unpinned(workflow) == []
    assert workflow.get("permissions") == {"contents": "read"}
    triggers = workflow[True]  # YAML 1.1 đọc khoá `on` thành True
    assert "pull_request_target" not in triggers and "workflow_run" not in triggers
    text = path.read_text(encoding="utf-8")
    assert re.search(r"\bsecrets\s*[.\[]|toJSON\(\s*secrets", text) is None and "github.token" not in text
    for job in workflow["jobs"].values():
        for step in job.get("steps", []):
            if step.get("uses", "").startswith("actions/checkout@"):
                assert step["with"]["persist-credentials"] is False


@pytest.mark.parametrize("ref", ["actions/checkout@v7", "actions/checkout@main", "actions/checkout",
                                 "actions/checkout@3d3c42e", "docker://alpine:3"])
def test_unpinned_reference_is_caught(ref: str) -> None:
    assert unpinned({"jobs": {"a": {"steps": [{"uses": ref}]}}}) == [ref]
    assert unpinned({"jobs": {"a": {"uses": ref}}}) == [ref]


def test_ci_has_no_extra_permissions() -> None:
    assert all("permissions" not in job for job in load(CI)["jobs"].values())


def test_gitleaks_scans_full_history_with_pinned_binary() -> None:
    """Spec security-assurance "Chặn lộ key": mọi PR và push `main`, log che giá trị, binary có SHA-256."""
    workflow = load(CI.with_name("gitleaks.yml"))
    assert set(workflow[True]) == {"pull_request", "push"} and workflow[True]["push"] == {"branches": ["main"]}
    (job,) = workflow["jobs"].values()
    assert "permissions" not in job and "continue-on-error" not in job
    checkout, download, scan = job["steps"]
    assert checkout["with"]["fetch-depth"] == 0
    assert re.fullmatch(r"[0-9a-f]{64}", download["env"]["GITLEAKS_SHA256"])
    assert "sha256sum --check --strict" in download["run"]
    assert " git --redact" in scan["run"]
    assert all("continue-on-error" not in s for s in job["steps"]) and "||" not in scan["run"]


def test_gitleaks_exceptions_are_exact_strings() -> None:
    """Ngoại lệ là đúng chuỗi giả, không bỏ qua đường dẫn, commit hay cả rule."""
    config = tomllib.loads((SERVER_DIR.parent / ".gitleaks.toml").read_text(encoding="utf-8"))
    assert config["extend"] == {"useDefault": True} and set(config) == {"extend", "allowlists"}
    for allow in config["allowlists"]:
        assert set(allow) == {"description", "regexTarget", "regexes"} and allow["regexTarget"] == "secret"
        assert all(re.fullmatch(r"\^[A-Za-z0-9-]{10,}\$", r) for r in allow["regexes"])


def test_codeql_covers_three_languages_with_least_permission() -> None:
    """Spec security-assurance "Phân tích mã bởi bên thứ ba" và "Quyền tối thiểu cho công cụ quét"."""
    workflow = load(CI.with_name("codeql.yml"))
    triggers = workflow[True]
    assert set(triggers) == {"pull_request", "push", "schedule"} and triggers["pull_request"] is None
    assert triggers["push"] == {"branches": ["main"]}
    (schedule,) = triggers["schedule"]
    assert re.fullmatch(r"\d+ \d+ \* \* [0-6]", schedule["cron"])  # hằng tuần
    (job,) = workflow["jobs"].values()
    assert job["permissions"] == {"contents": "read", "security-events": "write"}
    assert job["strategy"]["fail-fast"] is False
    assert job["strategy"]["matrix"] == {"language": ["python", "javascript-typescript", "actions"]}
    _, init, analyze = job["steps"]
    assert init["uses"].startswith("github/codeql-action/init@")
    assert analyze["uses"].startswith("github/codeql-action/analyze@")
    assert init["uses"].split("@")[1] == analyze["uses"].split("@")[1]
    assert "continue-on-error" not in job and all("continue-on-error" not in s for s in job["steps"])


def test_scorecard_publishes_within_api_restrictions() -> None:
    """Spec security-assurance "Điểm quy trình công khai"; API Scorecard từ chối workflow phạm các ràng buộc này."""
    workflow = load(CI.with_name("scorecard.yml"))
    triggers = workflow[True]
    assert set(triggers) == {"branch_protection_rule", "push", "schedule"}
    assert triggers["push"] == {"branches": ["main"]}
    (schedule,) = triggers["schedule"]
    assert re.fullmatch(r"\d+ \d+ \* \* [0-6]", schedule["cron"])  # hằng tuần
    assert not {"env", "defaults"} & set(workflow)
    (job,) = workflow["jobs"].values()
    assert not {"env", "defaults", "container", "services", "continue-on-error"} & set(job)
    assert job["runs-on"] == "ubuntu-latest"
    assert job["permissions"] == {"contents": "read", "security-events": "write", "id-token": "write"}
    assert all("run" not in s and "continue-on-error" not in s for s in job["steps"])
    assert [s["uses"].split("@")[0] for s in job["steps"]] == [
        "actions/checkout", "ossf/scorecard-action", "github/codeql-action/upload-sarif"]
    inputs = job["steps"][1]["with"]
    assert inputs["publish_results"] is True and inputs["fail_on_publish_error"] is True
    assert "repo_token" not in inputs


def test_ci_covers_three_systems_and_real_key_stores() -> None:
    """Scenario "Lỗi chỉ xảy ra trên Windows": mỗi hệ một job, một job đỏ không huỷ job khác."""
    workflow = load(CI)
    assert set(workflow[True]) == {"pull_request", "push"} and workflow[True]["push"] == {"branches": ["main"]}
    job = workflow["jobs"]["test"]
    assert job["strategy"]["fail-fast"] is False
    assert job["strategy"]["matrix"]["os"] == ["ubuntu-latest", "windows-latest", "macos-latest"]
    assert all(j["timeout-minutes"] <= 20 and "continue-on-error" not in j for j in workflow["jobs"].values())
    steps = [s for s in job["steps"] if "run" in s]
    assert all("continue-on-error" not in s for s in steps)
    assert {s["run"] for s in steps if "if" not in s} >= {"uv sync --locked", "uv run --locked pytest -q -rs",
                                                          "node --test"}
    real = [s for s in steps if "tests_real" in s["run"]]
    assert sorted(s["if"] for s in real) == ["runner.os == 'Linux'", "runner.os == 'Linux'",
                                             "runner.os == 'Windows'", "runner.os == 'macOS'"]
    assert all(s["env"]["VIETSUB_TEST_REAL_KEYRING"] == "1" for s in real)
    assert sum(s["env"].get("VIETSUB_TEST_NO_KEYRING") == "1" for s in real) == 1
