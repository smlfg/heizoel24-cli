"""`--json` funktioniert vor und nach jedem Unterbefehl, auch im TTY (pty)."""

from __future__ import annotations

import json

import pytest

from support import FakeServer, REPO, load_ux_spec, run_tool

SPEC = load_ux_spec()

COMMANDS = [
    ("angebote", ["angebote", "74072"]),
    ("haendler", ["haendler", "1209"]),
    ("verlauf", ["verlauf", "--tage", "30", "--limit", "5"]),
    ("sorten", ["sorten"]),
    ("watch", ["watch", "74072"]),
]


def _run_json_tty(args, base_url, home):
    result = run_tool(
        args,
        base_url,
        home,
        tty=True,
        merge_stderr=False,
    )
    assert result.returncode == 0, f"{args}: Exit {result.returncode}\n{result.stdout}\n{result.stderr}"
    assert "Traceback (most recent call last)" not in result.output
    text = result.stdout.strip()
    data = json.loads(text)
    assert isinstance(data, dict)
    return data


@pytest.mark.parametrize("name,base_args", COMMANDS, ids=[item[0] for item in COMMANDS])
def test_json_position_vor_und_nach_unterbefehl_im_tty(tmp_path, name, base_args):
    with FakeServer(SPEC, REPO) as server:
        before = _run_json_tty(["--json", *base_args], server.base_url, tmp_path / "before")
        after = _run_json_tty([*base_args, "--json"], server.base_url, tmp_path / "after")
    assert before and after
