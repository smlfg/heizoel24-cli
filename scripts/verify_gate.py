#!/usr/bin/env python3
"""Fail-closed verification gate for heizoel24-cli.

Emits exactly one JSON object on stdout with honest PASS / FAIL / UNKNOWN
verdicts. Uses only the Python standard library.

Exit codes: 0 = PASS, 1 = FAIL, 2 = UNKNOWN.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import subprocess
import sys
import tempfile
from pathlib import Path
from typing import Any

PASS, FAIL, UNKNOWN = "PASS", "FAIL", "UNKNOWN"
LIVE_LAYER = "live_heizoel24_api"
LIVE_REASON = "offline mode: live HTTP requests to heizoel24.de not executed"
EVALUATED_CHECKS = ("code_identity", "pii_guard", "pytest_suite", "ux_gate")
PYTEST_TARGETS = ("tests/unit", "tests/acceptance", "tests/harness")
HARNESS_TOP_GLOB = "tests/harness/*.py"

_COUNT_RE = re.compile(
    r"(\d+)\s+(passed|failed|skipped|errors?|xfailed|xpassed|deselected)"
)
_NO_TESTS_RE = re.compile(r"no tests ran", re.I)


def _sha256_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def _canonical_json(payload: Any) -> str:
    return json.dumps(payload, sort_keys=True, separators=(",", ":"), ensure_ascii=True)


def _sha256_canonical(payload: Any) -> str:
    return _sha256_bytes(_canonical_json(payload).encode("utf-8"))


def _hash_files(repo: Path, files: list[Path]) -> str:
    digest = hashlib.sha256()
    for path in sorted(files, key=lambda p: p.relative_to(repo).as_posix()):
        rel = path.relative_to(repo).as_posix()
        digest.update(rel.encode("utf-8"))
        digest.update(b"\0")
        digest.update(path.read_bytes())
        digest.update(b"\0")
    return digest.hexdigest()


def _run(
    cmd: list[str],
    *,
    cwd: Path,
    env: dict[str, str] | None = None,
    timeout: float | None = None,
) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        cmd,
        cwd=str(cwd),
        env=env,
        stdin=subprocess.DEVNULL,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
        timeout=timeout,
    )


def _git(repo: Path, *args: str, check: bool = True) -> subprocess.CompletedProcess[str]:
    env = os.environ.copy()
    env.pop("GIT_DIR", None)
    env.pop("GIT_WORK_TREE", None)
    env.pop("GIT_INDEX_FILE", None)
    completed = subprocess.run(
        ["git", *args],
        cwd=str(repo),
        env=env,
        stdin=subprocess.DEVNULL,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
    )
    if check and completed.returncode != 0:
        raise RuntimeError(
            f"git {' '.join(args)} failed ({completed.returncode}): "
            f"{(completed.stderr or completed.stdout).strip()}"
        )
    return completed


def _head_sha(repo: Path) -> str:
    return _git(repo, "rev-parse", "HEAD").stdout.strip()


def _tracked_files(repo: Path) -> list[str]:
    out = _git(repo, "ls-files", "-z").stdout
    return [item for item in out.split("\0") if item]


def _tracked_bytecode(repo: Path) -> list[str]:
    hits = []
    for rel in _tracked_files(repo):
        parts = Path(rel).parts
        if rel.endswith(".pyc") or "__pycache__" in parts:
            hits.append(rel)
    return hits


def _is_ignored_scratch(rel: str) -> bool:
    return rel == "scratch" or rel.startswith("scratch/")


def _dirty_paths(repo: Path, json_out: Path | None) -> list[str]:
    porcelain = _git(repo, "status", "--porcelain=v1", "-uall").stdout.splitlines()
    ignore: set[str] = set()
    if json_out is not None:
        try:
            resolved = json_out.resolve()
            rel = resolved.relative_to(repo.resolve()).as_posix()
            ignore.add(rel)
        except ValueError:
            pass
    dirty: list[str] = []
    for line in porcelain:
        if len(line) < 4:
            continue
        path = line[3:]
        if " -> " in path:
            path = path.split(" -> ", 1)[1]
        path = path.strip().strip('"')
        if path in ignore or _is_ignored_scratch(path):
            continue
        dirty.append(path)
    return dirty


def _package_dir_for_entry(entry: Path) -> Path | None:
    pkg = entry / "heizoel24_cli"
    if (pkg / "__init__.py").is_file() or pkg.is_dir():
        return pkg
    module = entry / "heizoel24_cli.py"
    if module.is_file():
        return module
    return None


def _path_inside(child: Path, parent: Path) -> bool:
    try:
        child.resolve().relative_to(parent.resolve())
        return True
    except ValueError:
        return False


def _import_target(repo: Path, env: dict[str, str]) -> tuple[str | None, str | None]:
    probe = (
        "import heizoel24_cli, pathlib, sys; "
        "p = pathlib.Path(heizoel24_cli.__file__).resolve(); "
        "print(p)"
    )
    completed = _run([sys.executable, "-c", probe], cwd=repo, env=env, timeout=30)
    if completed.returncode != 0:
        err = (completed.stderr or completed.stdout or "import failed").strip()
        return None, err
    path = (completed.stdout or "").strip().splitlines()
    if not path:
        return None, "import produced no path"
    return path[-1], None


def _isolated_env(repo: Path, extra: dict[str, str] | None = None) -> dict[str, str]:
    env = os.environ.copy()
    src = str((repo / "src").resolve())
    env["PYTHONPATH"] = src
    env["PYTHONDONTWRITEBYTECODE"] = "1"
    env["PYTHONUNBUFFERED"] = "1"
    # Inherited pytest selectors must not shrink the verification suite.
    env.pop("PYTEST_ADDOPTS", None)
    env.pop("PYTEST_CURRENT_TEST", None)
    if extra:
        env.update(extra)
        env.pop("PYTEST_ADDOPTS", None)
        env.pop("PYTEST_CURRENT_TEST", None)
    return env


def _foreign_pythonpath_hits(repo: Path) -> list[str]:
    expected = (repo / "src" / "heizoel24_cli").resolve()
    hits: list[str] = []
    raw = os.environ.get("PYTHONPATH", "")
    if not raw:
        return hits
    for entry in raw.split(os.pathsep):
        if not entry:
            continue
        found = _package_dir_for_entry(Path(entry))
        if found is None:
            continue
        resolved = found.resolve()
        if resolved != expected and not _path_inside(resolved, expected):
            hits.append(str(resolved))
    return hits


def check_code_identity(
    repo: Path,
    *,
    require_clean_git: bool,
    json_out: Path | None,
    commit_before: str,
) -> dict[str, Any]:
    reasons: list[str] = []
    expected = (repo / "src" / "heizoel24_cli").resolve()
    tracked_pyc = _tracked_bytecode(repo)
    dirty = _dirty_paths(repo, json_out)
    git_dirty = bool(dirty)
    foreign_pp = _foreign_pythonpath_hits(repo)

    inherited_env = os.environ.copy()
    inherited_env["PYTHONDONTWRITEBYTECODE"] = "1"
    inherited_path, inherited_err = _import_target(repo, inherited_env)

    isolated = os.environ.copy()
    isolated["PYTHONPATH"] = str((repo / "src").resolve())
    isolated["PYTHONDONTWRITEBYTECODE"] = "1"
    isolated_path, isolated_err = _import_target(repo, isolated)

    imported = isolated_path or inherited_path
    target_ok = bool(isolated_path) and _path_inside(Path(isolated_path), expected)

    if tracked_pyc:
        reasons.append("tracked bytecode in git index: " + ", ".join(tracked_pyc[:8]))
    if require_clean_git and git_dirty:
        reasons.append("dirty working tree: " + ", ".join(dirty[:8]))
    if foreign_pp:
        reasons.append(
            "PYTHONPATH resolves heizoel24_cli outside repo src: " + ", ".join(foreign_pp)
        )
        target_ok = False
    if inherited_path and not _path_inside(Path(inherited_path), expected):
        reasons.append(
            "imported heizoel24_cli is outside repo src: " + inherited_path
        )
        target_ok = False
    if not isolated_path:
        reasons.append("isolated import of heizoel24_cli failed: " + (isolated_err or "unknown"))
        target_ok = False
    elif not _path_inside(Path(isolated_path), expected):
        reasons.append("isolated import path mismatch: " + isolated_path)
        target_ok = False

    verdict = FAIL if reasons else PASS
    if verdict == PASS:
        reasons.append("commit pinned, target path inside repo src, no tracked bytecode")

    return {
        "verdict": verdict,
        "reason": "; ".join(reasons),
        "product_git_commit": commit_before,
        "git_dirty_runtime": git_dirty,
        "dirty_paths": dirty,
        "tracked_bytecode": tracked_pyc,
        "target_path_matches_repo": bool(target_ok),
        "imported_target_path": imported,
        "inherited_import_error": inherited_err,
        "foreign_pythonpath": foreign_pp,
        "require_clean_git": require_clean_git,
    }


def check_pii_guard(repo: Path) -> dict[str, Any]:
    script = repo / "scripts" / "pii_guard.py"
    if not script.is_file():
        return {"verdict": FAIL, "reason": "scripts/pii_guard.py missing", "exit_code": None}
    completed = _run([sys.executable, str(script)], cwd=repo, timeout=60)
    if completed.returncode == 0:
        return {
            "verdict": PASS,
            "reason": (completed.stdout or "pii-guard clean").strip().splitlines()[-1],
            "exit_code": 0,
        }
    detail = (completed.stdout + "\n" + completed.stderr).strip()
    return {
        "verdict": FAIL,
        "reason": detail.splitlines()[-1] if detail else f"pii_guard exit {completed.returncode}",
        "exit_code": completed.returncode,
        "findings": [line for line in (completed.stdout or "").splitlines() if ": email:" in line or ": matrikelnummer:" in line],
    }


def _parse_pytest_counts(output: str) -> dict[str, int]:
    counts = {"passed": 0, "failed": 0, "skipped": 0, "errors": 0}
    summary = ""
    for line in reversed(output.splitlines()):
        if _COUNT_RE.search(line) or _NO_TESTS_RE.search(line):
            summary = line
            break
    if _NO_TESTS_RE.search(output) and not _COUNT_RE.search(summary):
        return counts
    for match in _COUNT_RE.finditer(summary or output):
        n = int(match.group(1))
        kind = match.group(2)
        if kind == "passed":
            counts["passed"] = n
        elif kind == "failed":
            counts["failed"] = n
        elif kind == "skipped":
            counts["skipped"] = n
        elif kind.startswith("error"):
            counts["errors"] = n
    return counts


def _install_isolated_cli(repo: Path, venv_dir: Path) -> Path:
    """Fresh venv install of this repo; never reuse scratch/venv or a global binary."""
    if venv_dir.exists():
        raise RuntimeError(f"venv path already exists: {venv_dir}")
    create = _run([sys.executable, "-m", "venv", str(venv_dir)], cwd=repo, timeout=120)
    if create.returncode != 0:
        raise RuntimeError("venv creation failed: " + (create.stderr or create.stdout).strip())
    pip = venv_dir / "bin" / "pip"
    env = os.environ.copy()
    env["PIP_DISABLE_PIP_VERSION_CHECK"] = "1"
    env["PYTHONDONTWRITEBYTECODE"] = "1"
    install = _run(
        [str(pip), "install", "-q", str(repo)],
        cwd=repo,
        env=env,
        timeout=300,
    )
    if install.returncode != 0:
        raise RuntimeError("pip install failed: " + (install.stderr or install.stdout).strip())
    binary = venv_dir / "bin" / "heizoel24"
    if not binary.is_file():
        raise RuntimeError(f"heizoel24 missing in isolated venv {venv_dir}")
    return binary


def check_pytest_suite(repo: Path, work: Path) -> dict[str, Any]:
    net_log = work / "pytest-net.log"
    try:
        binary = _install_isolated_cli(repo, work / "pytest-venv")
    except Exception as exc:  # noqa: BLE001 - fail-closed if isolated CLI cannot be built
        return {
            "verdict": FAIL,
            "reason": f"isolated CLI install failed: {exc}",
            "passed": 0,
            "failed": 0,
            "skipped": 0,
            "errors": 1,
            "collected": 0,
            "bypass_detected": False,
            "exit_code": None,
        }
    env = _isolated_env(
        repo,
        {
            "ACCEPTANCE_SANDBOX": "1",
            "ACCEPTANCE_NET_LOG": str(net_log),
            "HEIZOEL24_BIN": str(binary),
            "PATH": str(binary.parent) + os.pathsep + os.environ.get("PATH", ""),
            # Keep harness off the pytest parent PYTHONPATH so venv/pip children
            # are not trapped by sitecustomize; CLI children add harness themselves.
            "PYTHONPATH": str((repo / "src").resolve()),
        },
    )
    cmd = [sys.executable, "-m", "pytest", "-q", *PYTEST_TARGETS]
    try:
        completed = _run(cmd, cwd=repo, env=env, timeout=600)
    except subprocess.TimeoutExpired:
        return {
            "verdict": FAIL,
            "reason": "pytest timed out",
            "passed": 0,
            "failed": 0,
            "skipped": 0,
            "errors": 1,
            "collected": 0,
            "bypass_detected": False,
            "exit_code": None,
        }
    output = (completed.stdout or "") + "\n" + (completed.stderr or "")
    counts = _parse_pytest_counts(output)
    collected = counts["passed"] + counts["failed"] + counts["skipped"] + counts["errors"]
    foreign: list[str] = []
    if net_log.is_file():
        foreign = [line.strip() for line in net_log.read_text(encoding="utf-8").splitlines() if line.strip()]
    bypass = bool(foreign)
    reasons: list[str] = []
    if collected == 0:
        reasons.append("0 tests collected")
    if counts["failed"] or counts["errors"] or completed.returncode != 0:
        reasons.append(
            f"pytest exit {completed.returncode}: "
            f"{counts['passed']} passed, {counts['failed']} failed, "
            f"{counts['skipped']} skipped, {counts['errors']} errors"
        )
    if bypass:
        reasons.append("network sandbox bypass/foreign connect: " + "; ".join(foreign[:5]))
    verdict = FAIL if reasons else PASS
    if verdict == PASS:
        reasons.append(
            f"{counts['passed']} passed, {counts['failed']} failed, "
            f"{counts['skipped']} skipped, {counts['errors']} errors"
        )
    return {
        "verdict": verdict,
        "reason": "; ".join(reasons),
        "passed": counts["passed"],
        "failed": counts["failed"],
        "skipped": counts["skipped"],
        "errors": counts["errors"],
        "collected": collected,
        "bypass_detected": bypass,
        "exit_code": completed.returncode,
    }


def _parse_ux_report(report: str) -> dict[str, str]:
    rows: dict[str, str] = {}
    for line in report.splitlines():
        if not line.startswith("| UX"):
            continue
        cells = [cell.strip() for cell in line.strip("|").split("|")]
        if len(cells) >= 2:
            rows[cells[0]] = cells[1]
    return rows


def check_ux_gate(repo: Path, work: Path) -> dict[str, Any]:
    script = repo / "tests" / "harness" / "ux_check.py"
    session = repo / "tests" / "harness" / "ux_session.py"
    if not script.is_file() or not session.is_file():
        return {
            "verdict": FAIL,
            "reason": "ux_check.py or ux_session.py missing",
            "bypass_detected": False,
            "exit_code": None,
        }
    venv = work / "ux-venv"
    report_path = work / "ux_check.md"
    env = os.environ.copy()
    env["PYTHONDONTWRITEBYTECODE"] = "1"
    env["PYTHONUNBUFFERED"] = "1"
    env.pop("HEIZOEL24_BIN", None)
    cmd = [
        sys.executable,
        str(script),
        str(repo),
        "--venv",
        str(venv),
        "--report",
        str(report_path),
    ]
    try:
        completed = _run(cmd, cwd=work, env=env, timeout=600)
    except subprocess.TimeoutExpired:
        return {
            "verdict": FAIL,
            "reason": "ux_check.py timed out",
            "bypass_detected": False,
            "exit_code": None,
        }
    report = ""
    if report_path.is_file():
        report = report_path.read_text(encoding="utf-8")
    else:
        report = completed.stdout or ""
    rows = _parse_ux_report(report)
    fail_ids = [cid for cid, result in rows.items() if result == FAIL]
    ux00 = ""
    for line in report.splitlines():
        if line.startswith("| UX00 |"):
            ux00 = line
            break
    ux00_failed = rows.get("UX00") == FAIL
    bypass = ux00_failed and (
        "fremdem Host" in report
        or "Sandbox protokolliert" in report
        or "keine Fremdverbindung" not in (ux00 or "")
    )
    reasons: list[str] = []
    if completed.returncode != 0 or fail_ids:
        reasons.append(
            "ux_check FAIL: " + (", ".join(fail_ids) if fail_ids else f"exit {completed.returncode}")
        )
    if bypass:
        reasons.append("bypass_detected: foreign connection during UX sessions")
    if not rows:
        reasons.append("ux_check produced no parseable UX rows")
    verdict = FAIL if reasons else PASS
    if verdict == PASS:
        reasons.append("ux_check PASS, bypass_detected false")
    return {
        "verdict": verdict,
        "reason": "; ".join(reasons),
        "bypass_detected": bypass,
        "exit_code": completed.returncode,
        "ux_rows": rows,
        "ux00": ux00,
    }


def _fingerprints(repo: Path) -> dict[str, str]:
    config = repo / "pyproject.toml"
    ux = repo / "docs" / "UX.md"
    fixtures_root = repo / "tests" / "fixtures"
    if not config.is_file():
        raise FileNotFoundError("pyproject.toml missing")
    if not ux.is_file():
        raise FileNotFoundError("docs/UX.md missing")
    task_files = [ux]
    if fixtures_root.is_dir():
        task_files.extend(path for path in fixtures_root.rglob("*") if path.is_file())
    harness_files = [
        repo / "scripts" / "verify_gate.py",
        repo / "scripts" / "pii_guard.py",
    ]
    harness_files.extend(sorted((repo / "tests" / "harness").glob("*.py")))
    missing = [str(path.relative_to(repo)) for path in harness_files if not path.is_file()]
    if missing:
        raise FileNotFoundError("harness fingerprint files missing: " + ", ".join(missing))
    return {
        "config_sha256": _sha256_bytes(config.read_bytes()),
        "task_file_sha256": _hash_files(repo, task_files),
        "harness_sha256": _hash_files(repo, harness_files),
    }


def _overall(verdicts: list[str]) -> tuple[str, int]:
    if any(item == FAIL for item in verdicts):
        return FAIL, 1
    if any(item == UNKNOWN for item in verdicts):
        return UNKNOWN, 2
    if verdicts and all(item == PASS for item in verdicts):
        return PASS, 0
    return UNKNOWN, 2


def _hash_payload(result: dict[str, Any]) -> dict[str, Any]:
    checks = {}
    for name in EVALUATED_CHECKS:
        row = result["checks"][name]
        item = {"verdict": row["verdict"]}
        if name == "pytest_suite":
            item.update(
                {
                    "passed": row.get("passed"),
                    "failed": row.get("failed"),
                    "skipped": row.get("skipped"),
                    "errors": row.get("errors"),
                    "collected": row.get("collected"),
                    "bypass_detected": row.get("bypass_detected"),
                }
            )
        elif name == "ux_gate":
            item.update(
                {
                    "bypass_detected": row.get("bypass_detected"),
                    "ux_rows": row.get("ux_rows"),
                }
            )
        elif name == "code_identity":
            item.update(
                {
                    "git_dirty_runtime": row.get("git_dirty_runtime"),
                    "target_path_matches_repo": row.get("target_path_matches_repo"),
                    "tracked_bytecode": row.get("tracked_bytecode"),
                    "require_clean_git": row.get("require_clean_git"),
                }
            )
        elif name == "pii_guard":
            item["exit_code"] = row.get("exit_code")
        checks[name] = item
    return {
        "overall_verdict": result["overall_verdict"],
        "product_git_commit": result["product_git_commit"],
        "code_changed_during_run": result["code_changed_during_run"],
        "git_dirty_runtime": result["git_dirty_runtime"],
        "require_clean_git": result["require_clean_git"],
        "require_live": result["require_live"],
        "target_path_matches_repo": result["target_path_matches_repo"],
        "bypass_detected": result["bypass_detected"],
        "config_sha256": result["config_sha256"],
        "task_file_sha256": result["task_file_sha256"],
        "harness_sha256": result["harness_sha256"],
        "checks": checks,
        "unverified_layers": result["unverified_layers"],
        "evaluated_layers": result["evaluated_layers"],
    }


def run_gate(repo: Path, *, require_clean_git: bool, require_live: bool, json_out: Path | None) -> dict[str, Any]:
    repo = repo.resolve()
    commit_before = _head_sha(repo)
    fingerprints = _fingerprints(repo)

    with tempfile.TemporaryDirectory(prefix="heizoel24-verify-gate-") as tmp:
        work = Path(tmp)
        code_identity = check_code_identity(
            repo,
            require_clean_git=require_clean_git,
            json_out=json_out,
            commit_before=commit_before,
        )
        pii_guard = check_pii_guard(repo)
        pytest_suite = check_pytest_suite(repo, work)
        ux_gate = check_ux_gate(repo, work)

    commit_after = _head_sha(repo)
    code_changed = commit_after != commit_before
    if code_changed:
        code_identity = dict(code_identity)
        code_identity["verdict"] = FAIL
        extra = f"code_changed_during_run: {commit_before} -> {commit_after}"
        code_identity["reason"] = (code_identity.get("reason") or "") + "; " + extra
        code_identity["code_changed_during_run"] = True
    else:
        code_identity["code_changed_during_run"] = False

    dirty_after = _dirty_paths(repo, json_out)
    git_dirty = bool(dirty_after) or bool(code_identity.get("git_dirty_runtime"))
    if require_clean_git and dirty_after and code_identity["verdict"] == PASS:
        code_identity = dict(code_identity)
        code_identity["verdict"] = FAIL
        code_identity["reason"] = "dirty working tree after run: " + ", ".join(dirty_after[:8])
        code_identity["git_dirty_runtime"] = True

    live_layer = {"verdict": UNKNOWN, "reason": LIVE_REASON}
    unverified = {LIVE_LAYER: live_layer}
    evaluated_layers = list(EVALUATED_CHECKS)
    evaluated_verdicts = [
        code_identity["verdict"],
        pii_guard["verdict"],
        pytest_suite["verdict"],
        ux_gate["verdict"],
    ]
    if require_live:
        evaluated_layers.append(LIVE_LAYER)
        evaluated_verdicts.append(UNKNOWN)

    overall, exit_code = _overall(evaluated_verdicts)
    bypass = bool(pytest_suite.get("bypass_detected") or ux_gate.get("bypass_detected"))
    if bypass and overall == PASS:
        overall, exit_code = FAIL, 1

    result: dict[str, Any] = {
        "schema": "heizoel24-cli.verify-gate.v1",
        "overall_verdict": overall,
        "exit_code": exit_code,
        "product_git_commit": commit_before,
        "product_git_commit_after": commit_after,
        "code_changed_during_run": code_changed,
        "git_dirty_runtime": git_dirty,
        "require_clean_git": require_clean_git,
        "require_live": require_live,
        "target_path_matches_repo": bool(code_identity.get("target_path_matches_repo")),
        "bypass_detected": bypass,
        "config_sha256": fingerprints["config_sha256"],
        "task_file_sha256": fingerprints["task_file_sha256"],
        "harness_sha256": fingerprints["harness_sha256"],
        "checks": {
            "code_identity": code_identity,
            "pii_guard": pii_guard,
            "pytest_suite": pytest_suite,
            "ux_gate": ux_gate,
        },
        "unverified_layers": unverified,
        "evaluated_layers": evaluated_layers,
    }
    result["result_sha256"] = _sha256_canonical(_hash_payload(result))
    return result


def _emit(result: dict[str, Any], json_out: Path | None) -> None:
    text = json.dumps(result, sort_keys=True, indent=2, ensure_ascii=True) + "\n"
    sys.stdout.write(text)
    sys.stdout.flush()
    if json_out is not None:
        json_out.parent.mkdir(parents=True, exist_ok=True)
        json_out.write_text(text, encoding="utf-8")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Fail-closed heizoel24-cli verification gate")
    default_repo = Path(__file__).resolve().parents[1]
    parser.add_argument("--repo", default=str(default_repo), help="repository root")
    parser.add_argument("--require-clean-git", action="store_true")
    parser.add_argument("--require-live", action="store_true")
    parser.add_argument("--json-out", default=None)
    args = parser.parse_args(argv)

    repo = Path(args.repo).resolve()
    json_out = Path(args.json_out).resolve() if args.json_out else None
    try:
        result = run_gate(
            repo,
            require_clean_git=args.require_clean_git,
            require_live=args.require_live,
            json_out=json_out,
        )
    except Exception as exc:  # noqa: BLE001 - fail-closed JSON even on unexpected errors
        result = {
            "schema": "heizoel24-cli.verify-gate.v1",
            "overall_verdict": FAIL,
            "exit_code": 1,
            "product_git_commit": None,
            "code_changed_during_run": False,
            "git_dirty_runtime": None,
            "require_clean_git": bool(args.require_clean_git),
            "require_live": bool(args.require_live),
            "target_path_matches_repo": False,
            "bypass_detected": False,
            "config_sha256": None,
            "task_file_sha256": None,
            "harness_sha256": None,
            "result_sha256": None,
            "checks": {
                "code_identity": {"verdict": FAIL, "reason": f"gate error: {exc}"},
                "pii_guard": {"verdict": UNKNOWN, "reason": "not executed"},
                "pytest_suite": {"verdict": UNKNOWN, "reason": "not executed"},
                "ux_gate": {"verdict": UNKNOWN, "reason": "not executed"},
            },
            "unverified_layers": {LIVE_LAYER: {"verdict": UNKNOWN, "reason": LIVE_REASON}},
            "evaluated_layers": list(EVALUATED_CHECKS),
            "error": str(exc),
        }
    _emit(result, json_out)
    code = result.get("exit_code")
    return 1 if code is None else int(code)


if __name__ == "__main__":
    sys.exit(main())
