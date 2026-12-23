# Pixelorama MCP

An MCP server that lets an agent such as Claude draw pixel art in [Pixelorama](https://pixelorama.org) while you watch: it paints, looks at the canvas, corrects itself and exports. The result is a normal project with editable layers, and you can undo each paint, layer or frame with Ctrl+Z.

```text
Claude ──MCP (stdio)──> Python server ──TCP on 127.0.0.1──> Pixelorama extension
```

## Requirements

- Pixelorama 1.2.4
- Python 3.10 or later
- Godot 4.7, only to build the extension

It is tested on Windows only.

## Install

### With an agent (recommended)

Open Claude Code or another coding agent and paste:

```text
Install Pixelorama MCP from https://github.com/lucmadev/pixelorama-mcp. Follow the manual steps in README.md, but use the extension from the latest release instead of building it.

- First check that I have Pixelorama 1.2.4 and Python 3.10+. If one is missing, install it.
- Ask me which folder to export images to and which one to keep .pxo projects in, and create them if needed.
- Download PixeloramaMCP.pck from the latest release and keep its file name. Tell me how to add and enable it in Pixelorama, and wait until I confirm.
- Clone the repository at that release's tag, so the server matches the extension. Install the server in a virtual environment and register it in the agent I'm using, with absolute paths. If that isn't Claude Code, use its own MCP configuration format.
- Check that the token file exists, but never print its contents.
- Finish by telling me to restart the agent and ask it for the Pixelorama status.
```

### Manually

**1. Build the extension.** Point `GODOT` to your Godot executable:

```powershell
$env:GODOT = "C:\path\to\Godot_v4.7.2-stable_win64_console.exe"
python tools\build.py
```

**2. Add it to Pixelorama.** Open Edit > Preferences > Extensions, add `build\PixeloramaMCP.pck` and enable it. Keep the file name: Pixelorama uses it to find the extension. A message shows where the token file is, normally `%APPDATA%\pixelorama\pixelorama_mcp\token`.

**3. Install the server:**

```powershell
python -m venv .venv
.venv\Scripts\python -m pip install -e server
```

**4. Register it in Claude Code.** Use absolute paths, and folders that already exist:

```powershell
claude mcp add pixelorama `
  --env PIXELORAMA_MCP_TOKEN_FILE="$env:APPDATA\pixelorama\pixelorama_mcp\token" `
  --env PIXELORAMA_MCP_EXPORT_DIR="C:\path\to\exports" `
  --env PIXELORAMA_MCP_PROJECT_DIR="C:\path\to\projects" `
  -- "$PWD\.venv\Scripts\pixelorama-mcp.exe"
```

With Pixelorama open, ask Claude to check the Pixelorama status or use /mcp.

## Configuration

| Variable | Default | Use |
|---|---|---|
| `PIXELORAMA_MCP_TOKEN_FILE` | required | Token file created by the extension |
| `PIXELORAMA_MCP_EXPORT_DIR` | required to export | The only folder it can export to |
| `PIXELORAMA_MCP_PROJECT_DIR` | required to open or save | The only folder for `.pxo` projects |
| `PIXELORAMA_MCP_PORT` | `8765` | Local port. To change it, set it for both Pixelorama and the server |

## Tools

Each tool takes an `action`, for example `layer(action="add", name="outline")`.

| Tool | Actions |
|---|---|
| `control` | `status`, `undo`, `redo`, `batch` |
| `project` | `new`, `open`, `save`, `list`, `switch`, `info` |
| `view` | `screenshot`, `cel`, `pixels`, `contact_sheet`, `colors` |
| `draw` | `pixels_set`, `erase`, `line`, `rectangle`, `ellipse`, `bucket_fill`, `color_replace` |
| `layer` | `list`, `add`, `remove`, `rename`, `move`, `set_visible` |
| `animation` | `frame_add`, `frame_duplicate`, `frame_remove`, `frame_select`, `cel_clear`, `set_fps` |
| `palette` | `list`, `create`, `select` |
| `io` | `export_image`, `export_spritesheet`, `export_animation` (GIF and APNG) |
| `quality` | `palette`, `orphan_pixels`, `symmetry` |

- `undo` only undoes the agent's changes, never yours unless forced. `redo` only redoes what `undo` undid.
- `batch` runs up to 50 operations in one call.
- `quality` only reports. It never changes the drawing.

## Upgrade from 0.1.0

Update the extension and the server together: they refuse to connect if they don't match. The tools have new names, so `layer_add` is now `layer` with `action="add"`. If you allowed tools by name in your agent, allow the new ones.

## Limits

- Creating or selecting a palette and changing the FPS are not undo steps, so neither `undo` nor Ctrl+Z reverts them.
- GIF has 255 colors per frame, no partial transparency and times in steps of 10 ms. The export says what it had to change; APNG keeps everything.
- It can't open `.pxo` files from before Pixelorama 1.0.
- A batch is one undo step per operation, not a single one.
- It ignores your active selection when painting, and paints on hidden layers.
- Projects in indexed color mode and tilemap layers can't be painted.

## Troubleshooting

- **Not connected:** check that Pixelorama is open and the extension is enabled. After a crash, Pixelorama can disable the extension or move it to `%APPDATA%\pixelorama\give_in_bug_report`; if so, add it again.
- **`BUSY`:** you were in the middle of a stroke or transforming a selection. Finish it and retry.
- **`USER_CHANGED`:** you edited after the agent, and undoing would discard your work.

How it works inside, and how to run the tests: [docs/development.md](docs/development.md).
