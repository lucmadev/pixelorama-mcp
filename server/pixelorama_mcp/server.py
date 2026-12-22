"""MCP tools for drawing in Pixelorama."""

from typing import Annotated

from mcp.server.fastmcp import FastMCP
from pydantic import Field

from .bridge import Bridge
from .pixels import MAX_SIDE, parse_color, resolve_pixels

mcp = FastMCP("pixelorama")

Side = Annotated[int, Field(ge=1, le=MAX_SIDE)]
Index = Annotated[int, Field(ge=0)]


@mcp.tool()
def status() -> dict:
    """Check the connection and describe the current project: name, size, layers, frames and
    active cel. Indices start at 0 and layer 0 is the bottom one."""
    with Bridge() as bridge:
        return bridge.call("status")


@mcp.tool()
def project_new(name: str, width: Side, height: Side, fill_color: str = "transparent") -> dict:
    """Create a project with one layer and one frame, and bring it into focus. Projects that
    are already open stay untouched. Colors are #RRGGBB, #RRGGBBAA or "transparent"."""
    params = {"name": name, "width": width, "height": height, "fill_color": parse_color(fill_color)}
    with Bridge() as bridge:
        return bridge.call("project_new", params)


@mcp.tool()
def pixels_set(
    rows: list[str] | None = None,
    legend: dict[str, str] | None = None,
    x: int = 0,
    y: int = 0,
    pixels: list[list[int | str]] | None = None,
    frame: Index | None = None,
    layer: Index | None = None,
) -> dict:
    """Paint pixels on one cel, as a single undo step. (0, 0) is the top left corner.

    For dense areas pass a grid: rows=[".aa.", "abba"], legend={"a": "#1a1c2c", "b": "#f4f4f4"},
    with x and y as its top left corner. "." leaves a pixel as it is; map a letter to
    "transparent" to erase. For small fixes pass pixels=[[5, 3, "#ffcd75"]] instead.

    If any pixel is outside the canvas, nothing is painted. Without frame or layer it paints
    on the current cel."""
    params = pixels_params(rows, legend, x, y, pixels, frame, layer)
    with Bridge() as bridge:
        return bridge.call("pixels_set", params)


def pixels_params(
    rows=None, legend=None, x=0, y=0, pixels=None, frame=None, layer=None
) -> dict:
    return {"pixels": resolve_pixels(pixels, rows, legend, x, y), "frame": frame, "layer": layer}


def main() -> None:
    mcp.run()


if __name__ == "__main__":
    main()
