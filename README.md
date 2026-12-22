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

### With an agent (recommend)

Open Claude Code or another coding agent and paste:

```text
Install Pixelorama MCP from https://github.com/lucmadev/pixelorama-mcp by following the manual steps in README.md.

- First check that I have Pixelorama 1.2.4, Python 3.10+ and Godot 4.7. If one is missing, install that
- Ask me which folder to export images to, and create it if needed.
- Download the latest release, then tell me how to add and enable it in Pixelorama. Wait until I confirm.
- Install the server in a virtual environment and register it in the agent I'm using, with absolute paths. If that isn't Claude Code, use its own MCP configuration format.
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

**4. Register it in Claude Code.** Use absolute paths, and an export folder that already exists:

```powershell
claude mcp add pixelorama `
  --env PIXELORAMA_MCP_TOKEN_FILE="$env:APPDATA\pixelorama\pixelorama_mcp\token" `
  --env PIXELORAMA_MCP_EXPORT_DIR="C:\path\to\exports" `
  -- "$PWD\.venv\Scripts\pixelorama-mcp.exe"
```

With Pixelorama open, ask Claude to check the Pixelorama status or use /mcp.

## Configuration

| Variable | Default | Use |
|---|---|---|
| `PIXELORAMA_MCP_TOKEN_FILE` | required | Token file created by the extension |
| `PIXELORAMA_MCP_EXPORT_DIR` | required to export | The only folder it can export to |
| `PIXELORAMA_MCP_PORT` | `8765` | Local port. To change it, set it for both Pixelorama and the server |

## Tools

| Tool | What it does |
|---|---|
| `status` | Checks the connection and describes the current project |
| `project_new` | Creates a project of up to 256×256 |
| `pixels_set` | Paints a grid of letters or a list of pixels |
| `canvas_screenshot` | Shows a frame, optionally with a grid and coordinates |
| `layer_add` | Adds a pixel layer |
| `frame_add` | Adds an empty frame |
| `palette_create` | Creates a palette inside the project |
| `undo` | Undoes the agent's changes, never yours unless forced |
| `export_image` | Exports a frame to PNG, scaled up to 32x |
| `batch_run` | Runs up to 50 operations in one call |

## Limits

- It can't open or save `.pxo` files. Save with Ctrl+S.
- Creating a palette is not an undo step, so neither `undo` nor Ctrl+Z removes it.
- A batch is one undo step per operation, not a single one.
- It ignores your active selection when painting, and paints on hidden layers.
- Projects in indexed color mode and tilemap layers can't be painted.

## Troubleshooting

- **Not connected:** check that Pixelorama is open and the extension is enabled. After a crash, Pixelorama can disable the extension or move it to `%APPDATA%\pixelorama\give_in_bug_report`; if so, add it again.
- **`BUSY`:** you were in the middle of a stroke or transforming a selection. Finish it and retry.
- **`USER_CHANGED`:** you edited after the agent, and undoing would discard your work.

How it works inside, and how to run the tests: [docs/development.md](docs/development.md).
