"""Deterministic positive and fail-closed negative proofs for scripts/verify_gate.py."""

from __future__ import annotations

import json
import os
import shutil
import stat
import subprocess
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
GATE = REPO / "scripts" / "verify_gate.py"
HOOK = REPO / ".githooks" / "pre-push"


def _run_gate(
    repo: Path,
    *extra: str,
    env: dict[str, str] | None = None,
    timeout: float = 700,
) -> subprocess.CompletedProcess[str]:
    cmd = [sys.executable, str(GATE), "--repo", str(repo), *extra]
    merged = os.environ.copy()
    if env:
        merged.update(env)
    return subprocess.run(
        cmd,
        cwd=str(repo),
        env=merged,
        stdin=subprocess.DEVNULL,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
        timeout=timeout,
    )


def _payload(completed: subprocess.CompletedProcess[str]) -> dict:
    text = completed.stdout.strip()
    assert text, f"gate produced empty stdout; stderr={completed.stderr!r}"
    data = json.loads(text)
    assert isinstance(data, dict)
    return data


def _copy_repo(dest: Path) -> Path:
    shutil.copytree(
        REPO,
        dest,
        ignore=shutil.ignore_patterns(
            ".git",
            "scratch",
            ".venv",
            "__pycache__",
            "*.egg-info",
            ".pytest_cache",
        ),
    )
    _git(dest, "init")
    _ensure_commit_identity(dest)
    _git(dest, "add", "-A")
    _git(dest, "commit", "-m", "independent test snapshot")
    return dest


def _git(repo: Path, *args: str) -> subprocess.CompletedProcess[str]:
    env = os.environ.copy()
    env.pop("GIT_DIR", None)
    env.pop("GIT_WORK_TREE", None)
    env.pop("GIT_INDEX_FILE", None)
    return subprocess.run(
        ["git", *args],
        cwd=str(repo),
        env=env,
        check=True,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
    )


def _ensure_commit_identity(repo: Path) -> None:
    _git(repo, "config", "user.email", "gate-test@example.com")
    _git(repo, "config", "user.name", "gate-test")


def test_positive_pass_is_deterministic_and_live_stays_unknown():
    first = _run_gate(REPO)
    second = _run_gate(REPO)
    assert first.returncode == 0, first.stderr + first.stdout
    assert second.returncode == 0, second.stderr + second.stdout
    a = _payload(first)
    b = _payload(second)
    assert a["overall_verdict"] == "PASS"
    assert b["overall_verdict"] == "PASS"
    assert a["target_path_matches_repo"] is True
    assert a["bypass_detected"] is False
    assert a["unverified_layers"]["live_heizoel24_api"]["verdict"] == "UNKNOWN"
    assert (
        a["unverified_layers"]["live_heizoel24_api"]["reason"]
        == "offline mode: live HTTP requests to heizoel24.de not executed"
    )
    assert a["result_sha256"] == b["result_sha256"]
    assert a["checks"]["code_identity"]["verdict"] == "PASS"
    assert a["checks"]["pii_guard"]["verdict"] == "PASS"
    assert a["checks"]["pytest_suite"]["verdict"] == "PASS"
    assert a["checks"]["ux_gate"]["verdict"] == "PASS"
    assert a["checks"]["pytest_suite"]["passed"] > 0
    assert a["checks"]["pytest_suite"]["failed"] == 0
    assert a["checks"]["pytest_suite"]["errors"] == 0


def test_dirty_tree_require_clean_git_fails(tmp_path):
    clone = _copy_repo(tmp_path / "dirty")
    marker = clone / "DIRTY_GATE_PROOF.txt"
    marker.write_text("uncommitted dirty tree proof\n", encoding="utf-8")
    completed = _run_gate(clone, "--require-clean-git")
    data = _payload(completed)
    assert completed.returncode == 1
    assert data["overall_verdict"] == "FAIL"
    assert data["git_dirty_runtime"] is True
    assert data["checks"]["code_identity"]["verdict"] == "FAIL"


def test_tracked_pyc_fails(tmp_path):
    clone = _copy_repo(tmp_path / "pyc")
    _ensure_commit_identity(clone)
    pyc = clone / "__pycache__" / "foo.pyc"
    pyc.parent.mkdir(parents=True, exist_ok=True)
    pyc.write_bytes(b"\0injected-bytecode")
    _git(clone, "add", "-f", "__pycache__/foo.pyc")
    _git(clone, "commit", "-m", "inject tracked bytecode")
    completed = _run_gate(clone, "--require-clean-git")
    data = _payload(completed)
    assert completed.returncode == 1
    assert data["overall_verdict"] == "FAIL"
    assert data["checks"]["code_identity"]["verdict"] == "FAIL"
    assert data["checks"]["code_identity"]["tracked_bytecode"]


def test_injected_pii_fails(tmp_path):
    clone = _copy_repo(tmp_path / "pii")
    _ensure_commit_identity(clone)
    leak = clone / "docs" / "pii_inject.md"
    injected = "injected.person" + "@" + "nicht-erlaubt.examplecorp.de"
    leak.write_text("Kontakt: " + injected + "\n", encoding="utf-8")
    _git(clone, "add", "docs/pii_inject.md")
    _git(clone, "commit", "-m", "inject synthetic pii")
    completed = _run_gate(clone, "--require-clean-git")
    data = _payload(completed)
    assert completed.returncode == 1
    assert data["overall_verdict"] == "FAIL"
    assert data["checks"]["pii_guard"]["verdict"] == "FAIL"


def test_require_live_offline_is_unknown_not_pass():
    completed = _run_gate(REPO, "--require-live")
    data = _payload(completed)
    assert completed.returncode == 2
    assert data["overall_verdict"] == "UNKNOWN"
    assert data["overall_verdict"] != "PASS"
    assert data["unverified_layers"]["live_heizoel24_api"]["verdict"] == "UNKNOWN"
    assert "live_heizoel24_api" in data["evaluated_layers"]


def test_pytest_addopts_cannot_shrink_suite():
    completed = _run_gate(REPO, env={"PYTEST_ADDOPTS": "-k test_zahlenformatierung"})
    data = _payload(completed)
    assert completed.returncode == 0, completed.stderr + completed.stdout
    assert data["overall_verdict"] == "PASS"
    assert data["checks"]["pytest_suite"]["passed"] >= 117
    assert data["checks"]["pytest_suite"]["failed"] == 0


def test_foreign_pythonpath_target_fails(tmp_path):
    stub_root = tmp_path / "foreign"
    pkg = stub_root / "heizoel24_cli"
    pkg.mkdir(parents=True)
    (pkg / "__init__.py").write_text('__version__ = "stale-foreign"\n', encoding="utf-8")
    completed = _run_gate(REPO, env={"PYTHONPATH": str(stub_root)})
    data = _payload(completed)
    assert completed.returncode == 1
    assert data["overall_verdict"] == "FAIL"
    assert data["checks"]["code_identity"]["verdict"] == "FAIL"
    assert data["target_path_matches_repo"] is False


def _run_hook(repo: Path, extra_env: dict[str, str] | None = None) -> subprocess.CompletedProcess[str]:
    hook = repo / ".githooks" / "pre-push"
    env = os.environ.copy()
    env["GIT_DIR"] = str(repo / ".git")
    env["GIT_WORK_TREE"] = str(repo)
    if extra_env:
        env.update(extra_env)
    return subprocess.run(
        ["sh", str(hook)],
        cwd=str(repo),
        env=env,
        stdin=subprocess.DEVNULL,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
        timeout=700,
    )


def test_pre_push_hook_allows_pass_and_blocks_fail(tmp_path):
    assert HOOK.is_file()
    mode = HOOK.stat().st_mode
    assert mode & stat.S_IXUSR

    passing = _run_hook(REPO)
    assert passing.returncode == 0, passing.stderr + passing.stdout

    clone = _copy_repo(tmp_path / "hook-fail")
    (clone / "DIRTY_HOOK_PROOF.txt").write_text("dirty\n", encoding="utf-8")
    blocked = _run_hook(clone)
    assert blocked.returncode != 0
