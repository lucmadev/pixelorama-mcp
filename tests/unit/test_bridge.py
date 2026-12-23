import json
import socket
import threading

import pytest

from pixelorama_mcp.bridge import Bridge, BridgeError


def test_an_extension_from_another_release_is_explained(tmp_path, monkeypatch):
    listener = socket.create_server(("127.0.0.1", 0))

    def reject():
        peer, _ = listener.accept()
        with peer:
            request = json.loads(peer.makefile().readline())
            error = {"code": "UNSUPPORTED", "message": "this extension speaks protocol 1"}
            peer.sendall(json.dumps({"id": request["id"], "ok": False, "error": error}).encode())
            peer.sendall(b"\n")

    thread = threading.Thread(target=reject)
    thread.start()
    token = tmp_path / "token"
    token.write_text("x")
    monkeypatch.setenv("PIXELORAMA_MCP_PORT", str(listener.getsockname()[1]))
    monkeypatch.setenv("PIXELORAMA_MCP_TOKEN_FILE", str(token))
    with pytest.raises(BridgeError) as error:
        Bridge()
    thread.join(5)
    listener.close()
    assert "same release" in error.value.message
