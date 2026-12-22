"""MCP tools for drawing in Pixelorama."""

from typing import Annotated

from mcp.server.fastmcp import FastMCP, Image
from pydantic import Field

from .batch import run_batch
from .bridge import Bridge
from .export import resolve_target, save
from .images import MAX_SCALE, decode, default_scale, encode, screenshot, upscale
from .params import (
    Index,
    frame_add_params,
    layer_add_params,
    palette_create_params,
    pixels_set_params,
)
from .pixels import MAX_SIDE, parse_color

mcp = FastMCP("pixelorama")

Side = Annotated[int, Field(ge=1, le=MAX_SIDE)]
Scale = Annotated[int, Field(ge=1, le=MAX_SCALE)]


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
    params = pixels_set_params(rows, legend, x, y, pixels, frame, layer)
    with Bridge() as bridge:
        return bridge.call("pixels_set", params)


@mcp.tool()
def canvas_screenshot(
    frame: Index | None = None, scale: Scale | None = None, grid: bool = False
) -> list:
    """Look at a frame with all its visible layers combined. Use it to check your work.

    grid adds pixel lines and coordinates around the image; the project never changes. From
    scale 4 up, transparent pixels show as a fine gray checkerboard, which is not part of the
    drawing. By default the scale is the largest that keeps the image within 512 px."""
    with Bridge() as bridge:
        result = bridge.call("canvas_screenshot", {"frame": frame})
    image = decode(result["png"])
    scale = scale or default_scale(image)
    caption = f"Frame {result['frame']}, {image.width}x{image.height} pixels, shown at {scale}x."
    return [caption, Image(data=encode(screenshot(image, scale, grid)), format="png")]


@mcp.tool()
def layer_add(name: str | None = None, above: Index | None = None) -> dict:
    """Add an empty pixel layer above the given one (the current one by default), make it
    current, and return its index. Layer 0 is the bottom one, so the layers above shift up."""
    with Bridge() as bridge:
        return bridge.call("layer_add", layer_add_params(name, above))


@mcp.tool()
def frame_add(after: Index | None = None) -> dict:
    """Add an empty frame after the given one (the current one by default), make it current,
    and return its index."""
    with Bridge() as bridge:
        return bridge.call("frame_add", frame_add_params(after))


@mcp.tool()
def palette_create(name: str, colors: list[str]) -> dict:
    """Create a palette of 1 to 64 different colors inside the project and select it. Returns
    its final name, which changes if that name was taken. undo does not remove palettes."""
    with Bridge() as bridge:
        return bridge.call("palette_create", palette_create_params(name, colors))


@mcp.tool()
def undo(steps: Annotated[int, Field(ge=1, le=50)] = 1, force: bool = False) -> dict:
    """Undo your latest changes and return how many steps were undone. It stops where your own
    changes end. If the user edited after you, it fails with USER_CHANGED and undoes nothing;
    force undoes anyway, including the user's work, so ask them first."""
    with Bridge() as bridge:
        return bridge.call("undo", {"steps": steps, "force": force})


@mcp.tool()
def export_image(
    filename: str, frame: Index | None = None, scale: Scale = 1, overwrite: bool = False
) -> dict:
    """Export a frame, with its visible layers combined, as a PNG in the configured folder.
    filename must end in .png and have no folders. Returns the full path."""
    target = resolve_target(filename)
    with Bridge() as bridge:
        result = bridge.call("canvas_screenshot", {"frame": frame})
    image = upscale(decode(result["png"]), scale)
    save(encode(image), target, overwrite)
    return {
        "path": str(target), "frame": result["frame"], "width": image.width, "height": image.height,
    }


@mcp.tool()
def batch_run(operations: Annotated[list[dict], Field(min_length=1, max_length=50)]) -> dict:
    """Run up to 50 operations in order, e.g. [{"method": "layer_add", "params": {"name": "fill"}},
    {"method": "pixels_set", "params": {"pixels": [[7, 4, "#ffffff"]]}}]. Allows layer_add,
    frame_add, palette_create and pixels_set, with the same parameters as those tools.

    It stops at the first error, reports it in "failed" and keeps the earlier operations. Pass
    the returned undo_steps to undo to revert the batch (if it is 0 there is nothing to undo)."""
    with Bridge() as bridge:
        return run_batch(bridge, operations)


def main() -> None:
    mcp.run()


if __name__ == "__main__":
    main()
