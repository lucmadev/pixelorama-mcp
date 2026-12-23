"""Runs the real Pixelorama in a throwaway profile, with the extension and the test hooks.

Needs a desktop session, GODOT, and PIXELORAMA if it is not in the default install path.
"""

import ctypes
import json
import os
import random
import socket
import subprocess
import sys
import time
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "tools"))

from build import pack  # noqa: E402
from pixelorama_mcp import commands  # noqa: E402, F401  Registers what call() runs.
from pixelorama_mcp.bridge import Bridge  # noqa: E402

DEFAULT_PIXELORAMA = Path(
    os.environ.get("APPDATA", ""), "Orama Interactive/Pixelorama/Pixelorama.exe"
)


def free_port_pair() -> int:
    """Random and even, so test runs at the same time don't pick overlapping pairs."""
    for _ in range(50):
        port = random.randrange(20000, 40000, 2)
        with socket.socket() as first, socket.socket() as second:
            try:
                first.bind(("127.0.0.1", port))
                second.bind(("127.0.0.1", port + 1))
            except OSError:
                continue
            return port
    raise RuntimeError("no free ports")


class App:
    def __init__(self, exe: Path, profile: Path, port: int):
        self.exe, self.profile, self.port = exe, profile, port
        self.token_file = profile / "pixelorama/pixelorama_mcp/token"
        self.process: subprocess.Popen | None = None

    def start(self) -> None:
        self.token_file.unlink(missing_ok=True)
        self.log = open(self.profile / "stdout.log", "ab")
        env = os.environ | {"APPDATA": str(self.profile), "PIXELORAMA_MCP_PORT": str(self.port)}
        self.process = subprocess.Popen([str(self.exe)], env=env, stdout=self.log, stderr=self.log)
        deadline = time.monotonic() + 40
        while time.monotonic() < deadline:
            if self.process.poll() is not None:
                break
            try:
                if self.token_file.is_file() and self.hook("state"):
                    return
            except OSError:
                pass
            time.sleep(0.2)
        code = self.process.poll()
        self.stop()
        raise RuntimeError(f"Pixelorama did not start (exit code {code}):\n" + self.read_log())

    def stop(self) -> None:
        if self.process and self.process.poll() is None:
            self.process.kill()
            self.process.wait(10)
        self.log.close()
        # A kill looks like a crash, and would disable the extension on the next start.
        for name in ("extensions/Monitoring.ini", ".running"):
            (self.profile / "pixelorama" / name).unlink(missing_ok=True)

    def read_log(self) -> str:
        return (self.profile / "stdout.log").read_text(encoding="utf-8", errors="replace")

    def hook(self, method: str, **params):
        with socket.create_connection(("127.0.0.1", self.port + 1), timeout=5) as sock:
            sock.sendall(json.dumps({"method": method, "params": params}).encode() + b"\n")
            return json.loads(sock.makefile().readline())

    def show_window(self, command: int) -> None:
        ctypes.windll.user32.ShowWindow(int(self.hook("state")["hwnd"]), command)
        time.sleep(0.5)


@pytest.fixture(scope="session")
def app(tmp_path_factory):
    exe = Path(os.environ.get("PIXELORAMA") or DEFAULT_PIXELORAMA)
    if not exe.is_file():
        pytest.skip("Pixelorama not found: set PIXELORAMA to its executable")
    profile = tmp_path_factory.mktemp("profile")
    extensions = profile / "pixelorama/extensions"
    pack(ROOT / "extension", extensions / "PixeloramaMCP.pck")
    pack(ROOT / "tests/hooks", extensions / "PixeloramaMCPTestHooks.pck")
    (profile / "pixelorama/config.ini").write_text(
        "[preferences]\nstartup=false\n"
        "[extensions]\nPixeloramaMCP=true\nPixeloramaMCPTestHooks=true\n",
        encoding="utf-8",
    )
    app = App(exe, profile, free_port_pair())
    app.start()
    yield app
    app.stop()
    log = app.read_log()
    assert "SCRIPT ERROR" not in log, log


@pytest.fixture(autouse=True)
def bridge_env(app, monkeypatch):
    monkeypatch.setenv("PIXELORAMA_MCP_PORT", str(app.port))
    monkeypatch.setenv("PIXELORAMA_MCP_TOKEN_FILE", str(app.token_file))


@pytest.fixture
def bridge(app):
    with Bridge() as connection:
        yield connection
