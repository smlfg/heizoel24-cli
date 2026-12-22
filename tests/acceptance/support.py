"""Gemeinsame Hilfen für Akzeptanztests (nur Standardbibliothek + pytest)."""

from __future__ import annotations

import json
import os
import pty
import select
import shutil
import subprocess
import sys
import threading
import time
from dataclasses import dataclass, field
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Callable
from urllib.parse import parse_qs, urlsplit

REPO = Path(__file__).resolve().parents[2]
HARNESS = REPO / "tests" / "harness"
if str(HARNESS) not in sys.path:
    sys.path.insert(0, str(HARNESS))

from fake_server import FakeServer  # noqa: E402
from ux_spec import parse as parse_ux_spec  # noqa: E402


def load_ux_spec():
    return parse_ux_spec(REPO / "docs" / "UX.md")


def tool_command() -> list[str]:
    explicit = os.environ.get("HEIZOEL24_BIN")
    if explicit:
        return [explicit]
    candidates = [
        REPO / "scratch" / "venv" / "bin" / "heizoel24",
        REPO / ".venv" / "bin" / "heizoel24",
        Path(sys.executable).parent / "heizoel24",
    ]
    for candidate in candidates:
        if candidate.is_file() and os.access(candidate, os.X_OK):
            return [str(candidate)]
    found = shutil.which("heizoel24")
    if found:
        return [found]
    return [sys.executable, "-m", "heizoel24_cli"]


@dataclass
class ToolResult:
    returncode: int
    stdout: str
    stderr: str

    @property
    def output(self) -> str:
        return self.stdout + self.stderr


def build_env(
    base_url: str | None = None,
    home: Path | None = None,
    extra: dict[str, str] | None = None,
) -> dict[str, str]:
    env = dict(os.environ)
    for key in list(env):
        if key.startswith("HEIZOEL24_"):
            del env[key]
    if home is not None:
        home.mkdir(parents=True, exist_ok=True)
        for relative in (".config", ".local/share", ".local/state", ".cache"):
            (home / relative).mkdir(parents=True, exist_ok=True)
        env["HOME"] = str(home)
        env["XDG_CONFIG_HOME"] = str(home / ".config")
        env["XDG_DATA_HOME"] = str(home / ".local" / "share")
        env["XDG_STATE_HOME"] = str(home / ".local" / "state")
        env["XDG_CACHE_HOME"] = str(home / ".cache")
    python_paths = [str(REPO / "src"), str(REPO), str(HARNESS)]
    existing = env.get("PYTHONPATH")
    if existing:
        python_paths.append(existing)
    env["PYTHONPATH"] = os.pathsep.join(python_paths)
    env["PYTHONUNBUFFERED"] = "1"
    env["PYTHONDONTWRITEBYTECODE"] = "1"
    env["TERM"] = "xterm"
    env["LANG"] = "C.UTF-8"
    env["HEIZOEL24_HEUTE"] = "2026-12-22"
    if base_url:
        env["HEIZOEL24_BASE_URL"] = base_url
    if extra:
        env.update(extra)
    return env


def _run_tty(
    cmd: list[str],
    env: dict[str, str],
    timeout: float,
    merge_stderr: bool,
) -> ToolResult:
    master, slave = pty.openpty()
    try:
        import fcntl
        import struct
        import termios

        fcntl.ioctl(master, termios.TIOCSWINSZ, struct.pack("HHHH", 40, 120, 0, 0))
    except OSError:
        pass
    proc = subprocess.Popen(
        cmd,
        cwd=str(REPO),
        env=env,
        stdin=subprocess.DEVNULL,
        stdout=slave,
        stderr=slave if merge_stderr else subprocess.PIPE,
        close_fds=True,
        start_new_session=True,
    )
    os.close(slave)
    chunks: list[bytes] = []
    deadline = time.monotonic() + timeout
    try:
        while True:
            if proc.poll() is None and time.monotonic() > deadline:
                proc.kill()
                raise TimeoutError(f"Zeitüberschreitung: {' '.join(cmd)}")
            ready, _, _ = select.select([master], [], [], 0.05)
            if ready:
                try:
                    data = os.read(master, 65536)
                except OSError:
                    data = b""
                if data:
                    chunks.append(data)
                    continue
                if proc.poll() is not None:
                    break
            elif proc.poll() is not None:
                while True:
                    ready, _, _ = select.select([master], [], [], 0)
                    if not ready:
                        break
                    try:
                        data = os.read(master, 65536)
                    except OSError:
                        break
                    if not data:
                        break
                    chunks.append(data)
                break
        code = proc.wait(timeout=5)
    finally:
        try:
            os.close(master)
        except OSError:
            pass
        if proc.poll() is None:
            proc.kill()
            proc.wait(timeout=5)
    stdout = b"".join(chunks).decode("utf-8", "replace")
    stderr = ""
    if not merge_stderr and proc.stderr is not None:
        stderr = proc.stderr.read().decode("utf-8", "replace")
    return ToolResult(code, stdout, stderr)


def run_tool(
    args: list[str],
    base_url: str,
    home: Path,
    *,
    tty: bool = False,
    merge_stderr: bool = True,
    extra_env: dict[str, str] | None = None,
    timeout: float = 25.0,
) -> ToolResult:
    cmd = tool_command() + list(args)
    env = build_env(base_url, home, extra_env)
    if tty:
        return _run_tty(cmd, env, timeout, merge_stderr)
    completed = subprocess.run(
        cmd,
        cwd=str(REPO),
        env=env,
        stdin=subprocess.DEVNULL,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
        timeout=timeout,
    )
    return ToolResult(completed.returncode, completed.stdout, completed.stderr)


@dataclass
class StubRequest:
    method: str
    path: str
    query: str
    headers: dict[str, str]
    body: bytes

    def json(self):
        return json.loads(self.body.decode("utf-8"))

    def query_params(self) -> dict[str, list[str]]:
        return parse_qs(self.query, keep_blank_values=True)


@dataclass
class StubResponse:
    status: int = 200
    content_type: str = "application/json"
    body: bytes | str | dict | list = b""
    headers: dict[str, str] = field(default_factory=dict)


def json_response(data, status: int = 200, headers: dict[str, str] | None = None) -> StubResponse:
    return StubResponse(status, "application/json", data, headers or {})


class StubServer:
    """Kleiner lokaler HTTP-Stub mit freien Antworten (Status, Header, Handler)."""

    def __init__(self):
        self._routes: dict[tuple[str, str], Callable[[StubRequest], StubResponse]] = {}
        self.requests: list[StubRequest] = []
        self._httpd: ThreadingHTTPServer | None = None
        self._thread: threading.Thread | None = None
        self.base_url = ""

    def add(
        self,
        method: str,
        path: str,
        body: bytes | str | dict | list = b"",
        *,
        status: int = 200,
        content_type: str = "application/json",
        headers: dict[str, str] | None = None,
    ) -> None:
        response = StubResponse(status, content_type, body, dict(headers or {}))
        self._routes[(method.upper(), path)] = lambda _request: response

    def add_json(self, method: str, path: str, data, *, status: int = 200, headers=None) -> None:
        self.add(method, path, data, status=status, content_type="application/json", headers=headers)

    def add_handler(
        self,
        method: str,
        path: str,
        handler: Callable[[StubRequest], StubResponse],
    ) -> None:
        self._routes[(method.upper(), path)] = handler

    def __enter__(self) -> "StubServer":
        server = self

        class Handler(BaseHTTPRequestHandler):
            def log_message(self, fmt, *args):
                return

            def _handle(self):
                parts = urlsplit(self.path)
                length = int(self.headers.get("Content-Length", "0") or "0")
                body = self.rfile.read(length) if length > 0 else b""
                request = StubRequest(
                    method=self.command.upper(),
                    path=parts.path,
                    query=parts.query,
                    headers={key.lower(): value for key, value in self.headers.items()},
                    body=body,
                )
                server.requests.append(request)
                handler = server._routes.get((request.method, request.path))
                if handler is None:
                    response = StubResponse(404, "text/plain; charset=utf-8", "not found")
                else:
                    response = handler(request)
                payload = response.body
                if isinstance(payload, (dict, list, bool, int, float)) or payload is None:
                    payload = json.dumps(payload, ensure_ascii=False).encode("utf-8")
                elif isinstance(payload, str):
                    payload = payload.encode("utf-8")
                self.send_response(response.status)
                self.send_header("Content-Type", response.content_type)
                self.send_header("Content-Length", str(len(payload)))
                for key, value in response.headers.items():
                    self.send_header(key, value)
                self.end_headers()
                if request.method != "HEAD":
                    try:
                        self.wfile.write(payload)
                    except BrokenPipeError:
                        pass

            do_GET = _handle
            do_POST = _handle
            do_HEAD = _handle

        self._httpd = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        self._httpd.daemon_threads = True
        port = self._httpd.server_address[1]
        self.base_url = f"http://127.0.0.1:{port}"
        self._thread = threading.Thread(target=self._httpd.serve_forever, daemon=True)
        self._thread.start()
        return self

    def __exit__(self, exc_type, exc, tb) -> None:
        if self._httpd is not None:
            self._httpd.shutdown()
            self._httpd.server_close()
        if self._thread is not None:
            self._thread.join(timeout=5)


def fixture_json(name: str):
    return json.loads((REPO / "tests" / "fixtures" / "ux" / name).read_text(encoding="utf-8"))
