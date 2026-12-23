"""TCP client for the Pixelorama extension."""

import json
import os
import socket
from pathlib import Path

PROTOCOL = 2
DEFAULT_PORT = 8765
TIMEOUT_SECONDS = 15


class BridgeError(Exception):
    def __init__(self, code: str, message: str):
        super().__init__(f"{code}: {message}")
        self.code = code
        self.message = message


def _connection_help(reason: str) -> BridgeError:
    return BridgeError(
        "NOT_CONNECTED",
        f"{reason} Check that Pixelorama is open, that the Pixelorama MCP extension is enabled "
        "(Edit > Preferences > Extensions), that PIXELORAMA_MCP_PORT is the same on both sides, "
        "and that PIXELORAMA_MCP_TOKEN_FILE points to the token file the extension created.",
    )


class Bridge:
    """One authenticated connection. Open it per tool call: the extension serves one client
    at a time, so holding it would lock out every other session."""

    def __init__(self) -> None:
        self._next_id = 0
        port, token = _read_config()
        try:
            self._socket = socket.create_connection(("127.0.0.1", port), timeout=TIMEOUT_SECONDS)
        except OSError as error:
            raise _connection_help(f"Could not connect to 127.0.0.1:{port} ({error}).") from error
        self._reader = self._socket.makefile("rb")
        try:
            self.call("auth", {"token": token, "protocol": PROTOCOL})
        except BridgeError as error:
            self.close()
            if error.code == "UNSUPPORTED":
                raise BridgeError(
                    "UNSUPPORTED",
                    f"{error.message}, but this server speaks protocol {PROTOCOL}. Install the "
                    "extension and the server from the same release.",
                ) from None
            raise
        except BaseException:
            self.close()
            raise

    def __enter__(self) -> "Bridge":
        return self

    def __exit__(self, *_: object) -> None:
        self.close()

    def close(self) -> None:
        self._reader.close()
        self._socket.close()

    def call(self, method: str, params: dict | None = None) -> dict:
        """Return the command's result, with undo_steps added when it changed the history."""
        self._next_id += 1
        request = {"id": self._next_id, "method": method, "params": params or {}}
        try:
            self._socket.sendall(json.dumps(request).encode() + b"\n")
            line = self._reader.readline()
        except OSError as error:
            raise _connection_help(f"The connection failed during {method} ({error}).") from error
        if not line.endswith(b"\n"):
            raise _connection_help(f"Pixelorama closed the connection during {method}.")
        response = json.loads(line)
        if response.get("id") != self._next_id:
            raise BridgeError("INTERNAL", "Pixelorama answered a different request")
        if not response["ok"]:
            raise BridgeError(response["error"]["code"], response["error"]["message"])
        result = response["result"]
        if response["undo_steps"]:
            result["undo_steps"] = response["undo_steps"]
        return result


def _read_config() -> tuple[int, str]:
    raw_port = os.environ.get("PIXELORAMA_MCP_PORT") or str(DEFAULT_PORT)
    if not raw_port.isdecimal() or not 0 < int(raw_port) < 65536:
        raise BridgeError("CONFIG", f"PIXELORAMA_MCP_PORT is not a valid port: {raw_port}")
    token_file = os.environ.get("PIXELORAMA_MCP_TOKEN_FILE")
    if not token_file:
        raise BridgeError("CONFIG", "PIXELORAMA_MCP_TOKEN_FILE is not set")
    try:
        token = Path(token_file).read_text(encoding="utf-8").strip()
    except OSError as error:
        raise _connection_help(f"Could not read the token file {token_file} ({error}).") from error
    return int(raw_port), token
