# Development

## Layout

| Path | Contents |
|---|---|
| `extension/.../Main.gd` | TCP server, authentication and timeouts |
| `extension/.../Commands.gd` | Validates parameters and runs each command |
| `extension/.../Adapter.gd` | The only file that touches Pixelorama internals |
| `server/pixelorama_mcp/server.py` | MCP tools |
| `server/pixelorama_mcp/bridge.py` | TCP client |
| `tests/hooks/` | Test-only extension that plays the user's part |

## Tests

```powershell
.venv\Scripts\python -m pip install -e "server[dev]"
.venv\Scripts\python -m pytest tests\unit
.venv\Scripts\python -m pytest tests\live
```

The live tests need `GODOT`, and `PIXELORAMA` if it is not in its default install path. They open the real Pixelorama window with a temporary `APPDATA`, so they never touch your settings or palettes. Headless mode would not do: Pixelorama blends layers with different code there.

## Protocol

One JSON object per line, in UTF-8. The first message must be `auth`:

```json
{"id": 1, "method": "auth", "params": {"token": "...", "protocol": 1}}
{"id": 1, "ok": true, "result": {"protocol": 1}, "undo_steps": 0}
{"id": 2, "ok": false, "error": {"code": "OUT_OF_RANGE", "message": "..."}}
```

- The extension creates a new token each time it starts, and closes the connection if it is wrong.
- It serves one client at a time. The Python server connects once per tool call, so several sessions can take turns.
- It drops clients that don't authenticate within 3 seconds or stay idle for 30.

## What to know about Pixelorama 1.2.4

Check these before supporting another version.

- **It pauses when it loses focus.** The extension's node uses `PROCESS_MODE_ALWAYS`.
- **Cels are not the size of the canvas.** They start at 1×1, grow as you paint, shrink when you erase, and keep an `offset`. Painting has to grow the cel and subtract the offset.
- **`new_project` only fills one pixel** when given a fill color, because of that 1×1 cel. The adapter fills the rest.
- **Undo actions need a known name.** `Global.undo_or_redo` only refreshes textures for some names, so painting is registered as `"Draw"`.
- **`UndoRedo.get_version()` can't tell who edited.** Undoing and drawing again gives the same number. The adapter listens to `version_changed` and treats any change that isn't its own as the user's.
- **`add_new_layer` and `add_new_frame` restore the previous selection.** The adapter selects the new one.
- **A GDScript error doesn't raise.** The call returns null or an empty value, which the extension reports as `INTERNAL`. Details are in Pixelorama's log.
