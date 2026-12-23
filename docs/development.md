# Development

## Layout

| Path | Contents |
|---|---|
| `extension/.../Main.gd` | TCP server, authentication and timeouts |
| `extension/.../Commands.gd` | Validates parameters and runs each command |
| `extension/.../Adapter.gd` | The only file that touches Pixelorama internals |
| `server/pixelorama_mcp/commands.py` | Every action the agent can run |
| `server/pixelorama_mcp/catalog.py` | Builds the tools and batches from those actions |
| `server/pixelorama_mcp/shapes.py`, `analysis.py`, `animation.py` | Geometry, cel checks and animated files, without Pixelorama |
| `server/pixelorama_mcp/bridge.py` | TCP client |
| `tests/hooks/` | Test-only extension that plays the user's part |

## Tests

```powershell
.venv\Scripts\python -m pip install -e "server[dev]"
.venv\Scripts\python -m pytest tests\unit
.venv\Scripts\python -m pytest tests\live
```

The live tests need `GODOT`, and `PIXELORAMA` if it is not in its default install path. They open the real Pixelorama window with a temporary `APPDATA`, so they never touch your settings or palettes. Headless mode would not do: Pixelorama blends layers with different code there.

Each file in `tests\live` opens its own Pixelorama on random ports, so you can run several at once.

## Add an action

Write a function in `commands.py` with `@command(tool, action)`. Its signature and docstring become the schema and the description, so the docstring is written for the agent. A parameter must have the same type in every action of a tool. If it needs something new from Pixelorama, add the command to `Commands.gd` and the internals to `Adapter.gd`.

## Protocol

One JSON object per line, in UTF-8. The first message must be `auth`:

```json
{"id": 1, "method": "auth", "params": {"token": "...", "protocol": 2}}
{"id": 1, "ok": true, "result": {"protocol": 2}, "undo_steps": 0}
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
- **`open_pxo_file` reuses the current project if it is empty**, along with its undo history, and shows dialogs for damaged files. The adapter always asks for a new tab, and the server checks the file first.
- **Palettes and FPS are not in the undo history.** Layer visibility is not either by default, so the adapter adds its own action.
- **Tags count frames from 1.** The adapter converts them to 0.
- **`add_new_layer` and `add_new_frame` restore the previous selection.** The adapter selects the new one.
- **A GDScript error doesn't raise.** The call returns null or an empty value, which the extension reports as `INTERNAL`. Details are in Pixelorama's log.
