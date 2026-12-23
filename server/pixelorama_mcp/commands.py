"""Every command the agent can run. Docstrings are what the agent reads."""

from typing import Annotated, Any

from mcp.server.fastmcp import Image as Picture
from pydantic import Field

from .catalog import command, run_batch
from .export import resolve_target, save
from .images import MAX_SCALE, check_size, decode, default_scale, encode, screenshot, upscale
from .pixels import MAX_SIDE, parse_color, parse_palette, resolve_pixels

Index = Annotated[int, Field(ge=0)]
Side = Annotated[int, Field(ge=1, le=MAX_SIDE)]
Scale = Annotated[int, Field(ge=1, le=MAX_SCALE)]
Steps = Annotated[int, Field(ge=1, le=50)]


# Project


@command("project", "new")
def project_new(
    bridge: Any, name: str, width: Side, height: Side, fill_color: str = "transparent"
) -> dict:
    """Create a project with one layer and one frame, and focus it."""
    return bridge.call("project_new", {
        "name": name, "width": width, "height": height, "fill_color": parse_color(fill_color),
    })


@command("project", "info")
def project_info(bridge: Any, project: Index | None = None) -> dict:
    """Describe a project: size, layers, frame durations, FPS, tags and palettes."""
    return bridge.call("project_info", {"project": project})


# View


@command("view", "screenshot")
def view_screenshot(
    bridge: Any, frame: Index | None = None, scale: Scale | None = None, grid: bool = False
) -> list:
    """See a frame with its visible layers combined. grid adds pixel lines and coordinates."""
    result = bridge.call("canvas_screenshot", {"frame": frame})
    return _show(result, f"Frame {result['frame']}", scale, grid)


# Draw


@command("draw", "pixels_set", batch=True)
def draw_pixels_set(
    bridge: Any,
    rows: list[str] | None = None,
    legend: dict[str, str] | None = None,
    x: int = 0,
    y: int = 0,
    pixels: list[list[int | str]] | None = None,
    frame: Index | None = None,
    layer: Index | None = None,
) -> dict:
    """Paint a grid, rows=[".aa.", "abba"] with legend={"a": "#1a1c2c", "b": "#f4f4f4"} and x, y
    as its top left corner, where "." leaves a pixel as it is; or a list, pixels=[[5, 3,
    "#ffcd75"]]. If any pixel is outside the canvas, nothing is painted."""
    return bridge.call("pixels_set", {
        "pixels": resolve_pixels(pixels, rows, legend, x, y), "frame": frame, "layer": layer,
    })


# Layers


@command("layer", "list")
def layer_list(bridge: Any) -> dict:
    """List the layers with type, visibility, lock, opacity and parent group."""
    return {"layers": bridge.call("project_info")["layers"]}


@command("layer", "add", batch=True)
def layer_add(bridge: Any, name: str | None = None, above: Index | None = None) -> dict:
    """Add an empty pixel layer above another, the current one by default, and select it. The
    layers over it shift up."""
    return bridge.call("layer_add", {"name": name, "above": above})


@command("layer", "remove", batch=True)
def layer_remove(bridge: Any, layer: Index) -> dict:
    """Remove a layer, with everything in it if it is a group."""
    return bridge.call("layer_remove", {"layer": layer})


@command("layer", "rename", batch=True)
def layer_rename(bridge: Any, layer: Index, name: str) -> dict:
    """Rename a layer."""
    return bridge.call("layer_rename", {"layer": layer, "name": name})


@command("layer", "move", batch=True)
def layer_move(bridge: Any, layer: Index, to: Index) -> dict:
    """Move a layer to index to. Between the layers of a group, it joins the group."""
    return bridge.call("layer_move", {"layer": layer, "to": to})


@command("layer", "set_visible", batch=True)
def layer_set_visible(bridge: Any, layer: Index, visible: bool) -> dict:
    """Show or hide a layer."""
    return bridge.call("layer_set_visible", {"layer": layer, "visible": visible})


# Animation


@command("animation", "frame_add", batch=True)
def frame_add(bridge: Any, after: Index | None = None) -> dict:
    """Add an empty frame after another, the current one by default, and select it."""
    return bridge.call("frame_add", {"after": after})


# Palettes


@command("palette", "create", batch=True)
def palette_create(bridge: Any, name: str, colors: list[str]) -> dict:
    """Create a palette of 1 to 64 different colors in the project and select it. Returns its
    final name, which changes if it was taken. undo does not remove it."""
    return bridge.call("palette_create", {"name": name, "colors": parse_palette(colors)})


# Export


@command("io", "export_image")
def export_image(
    bridge: Any,
    filename: str,
    frame: Index | None = None,
    scale: Scale = 1,
    overwrite: bool = False,
) -> dict:
    """Export a frame to a .png."""
    target = resolve_target(filename)
    result = bridge.call("canvas_screenshot", {"frame": frame})
    image = decode(result["png"])
    check_size(image.width * scale, image.height * scale)
    image = upscale(image, scale)
    save(encode(image), target, overwrite)
    return {
        "path": str(target), "frame": result["frame"], "width": image.width, "height": image.height,
    }


# Control


@command("control", "status")
def status(bridge: Any) -> dict:
    """Check the connection and describe the current project and cel."""
    return bridge.call("status")


@command("control", "undo")
def undo(bridge: Any, steps: Steps = 1, force: bool = False) -> dict:
    """Undo your latest changes, up to where they end. If the user edited after you it fails
    with USER_CHANGED; force also undoes the user's work, so ask them first."""
    return bridge.call("undo", {"steps": steps, "force": force})


@command("control", "batch")
def batch(
    bridge: Any, operations: Annotated[list[dict], Field(min_length=1, max_length=50)]
) -> dict:
    """Run up to 50 operations in order: [{"tool": "layer", "action": "add", "name": "fill"},
    {"tool": "draw", "action": "line", "start": [0, 0], "end": [7, 7], "color": "#ffffff"}].
    Takes the actions of draw, layer, animation and palette that change something. It stops at
    the first error, reports it in failed and keeps the earlier ones. Pass the returned
    undo_steps to undo to revert it, unless it is 0."""
    return run_batch(bridge, operations)


# Helpers


def _show(result: dict, subject: str, scale: int | None, grid: bool) -> list:
    image = decode(result["png"])
    scale = scale or default_scale(image)
    check_size(image.width * scale, image.height * scale)
    caption = f"{subject}, {image.width}x{image.height} pixels, shown at {scale}x."
    return [caption, Picture(data=encode(screenshot(image, scale, grid)), format="png")]
