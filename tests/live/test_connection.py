import json
import socket
import time

import pytest

from pixelorama_mcp.bridge import Bridge, BridgeError

SW_SHOWNOACTIVATE, SW_MINIMIZE, SW_RESTORE = 4, 6, 9


def test_runs_in_an_isolated_profile(app):
    assert str(app.profile).replace("\\", "/") in app.hook("state")["user_dir"]


def test_status_describes_the_project(bridge):
    status = bridge.call("status")
    assert status["pixelorama_version"].startswith("v1.2.4")
    assert status["api_version"] == 10
    assert status["project"]["frame_count"] == 1
    assert len(status["project"]["layers"]) == 1


@pytest.mark.parametrize("window", ["minimized", "in_background"])
def test_status_answers_while_paused(app, window):
    app.show_window(SW_MINIMIZE)
    if window == "in_background":
        app.show_window(SW_SHOWNOACTIVATE)
    app.hook("lose_focus")
    try:
        state = app.hook("state")
        assert state["paused"] and state["minimized"] == (window == "minimized")
        start = time.monotonic()
        with Bridge() as bridge:
            bridge.call("status")
        assert time.monotonic() - start < 2
    finally:
        app.show_window(SW_RESTORE)


def test_wrong_token_is_rejected_and_disconnected(app, tmp_path, monkeypatch):
    bad = tmp_path / "token"
    bad.write_text("0" * 64)
    monkeypatch.setenv("PIXELORAMA_MCP_TOKEN_FILE", str(bad))
    with pytest.raises(BridgeError) as error:
        Bridge()
    assert error.value.code == "UNAUTHORIZED"


@pytest.mark.parametrize("line", [b"not json\n", b'{"id":1,"method":"status"}\n', b"[1]\n"])
def test_nothing_runs_before_auth(app, line):
    with socket.create_connection(("127.0.0.1", app.port), timeout=5) as sock:
        sock.sendall(line)
        reader = sock.makefile("rb")
        assert json.loads(reader.readline())["error"]["code"] == "UNAUTHORIZED"
        assert reader.readline() == b""


def test_silent_client_does_not_block_others(app):
    with socket.create_connection(("127.0.0.1", app.port), timeout=5):
        with Bridge() as bridge:
            assert bridge.call("status")


def test_unknown_method(bridge):
    with pytest.raises(BridgeError) as error:
        bridge.call("run_gdscript")
    assert error.value.code == "UNSUPPORTED"
