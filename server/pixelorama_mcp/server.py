"""MCP tools for drawing in Pixelorama."""

from mcp.server.fastmcp import FastMCP

from . import commands  # noqa: F401  Registers the commands.
from .catalog import build_tool

mcp = FastMCP("pixelorama")

_CEL = "Without frame or layer it uses the current one."

_TOOLS = {
    "control": "Check the connection, undo, redo, and run several operations in one call.",
    "project": "Create, open, save and describe Pixelorama projects. Frame and layer indices "
    "start at 0, and layer 0 is the bottom one.",
    "view": f"Look at the drawing to check your work. {_CEL} From scale 4 up, transparent pixels "
    "show as a fine gray checkerboard, which is not part of the drawing.",
    "draw": "Paint on one cel, as one undo step. (0, 0) is the top left corner, rect is [x, y, "
    'width, height], and colors are #RRGGBB, #RRGGBBAA or "transparent". Shapes are cut at the '
    f"edge of the canvas. {_CEL}",
    "layer": "Manage layers. Layer 0 is the bottom one.",
    "animation": "Manage frames and speed. Frames start at 0.",
    "palette": "Manage color palettes.",
    "io": "Export to the configured folder, with visible layers combined. filename has no "
    "folders. Replacing a file needs overwrite.",
    "quality": f"Check the drawing for common pixel art problems. It changes nothing. {_CEL}",
}

for _name, _intro in _TOOLS.items():
    _tool = build_tool(_name, _intro)
    mcp.add_tool(_tool, name=_name, description=_tool.__doc__)


def main() -> None:
    mcp.run()


if __name__ == "__main__":
    main()
