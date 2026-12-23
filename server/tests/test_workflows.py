"""Soát workflow GitHub Actions (spec platform-support "Kiểm tra tự động dùng quyền tối thiểu", D142)."""

from __future__ import annotations

import re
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
    for job in workflow["jobs"].values():
        for step in job.get("steps", []):
            if step.get("uses", "").startswith("actions/checkout@"):
                assert step["with"]["persist-credentials"] is False


@pytest.mark.parametrize("ref", ["actions/checkout@v7", "actions/checkout@main", "actions/checkout",
                                 "actions/checkout@3d3c42e", "docker://alpine:3"])
def test_unpinned_reference_is_caught(ref: str) -> None:
    assert unpinned({"jobs": {"a": {"steps": [{"uses": ref}]}}}) == [ref]
    assert unpinned({"jobs": {"a": {"uses": ref}}}) == [ref]


def test_ci_uses_no_secrets_and_no_extra_permissions() -> None:
    text = CI.read_text(encoding="utf-8")
    assert "secrets." not in text and "secrets[" not in text and "github.token" not in text
    assert all("permissions" not in job for job in load(CI)["jobs"].values())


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
