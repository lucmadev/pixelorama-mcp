"""Every command the agent can run. Docstrings are what the agent reads."""

from typing import Annotated, Any, Literal

from mcp.server.fastmcp import Image as Picture
from PIL import Image
from pydantic import Field

from . import analysis, shapes
from .bridge import BridgeError
from .catalog import command, run_batch
from .export import resolve_target, save
from .images import MAX_SCALE, check_size, decode, default_scale, encode, screenshot, upscale
from .pixels import MAX_SIDE, check_amount, invalid, parse_color, parse_palette, resolve_pixels

Index = Annotated[int, Field(ge=0)]
Side = Annotated[int, Field(ge=1, le=MAX_SIDE)]
Scale = Annotated[int, Field(ge=1, le=MAX_SCALE)]
Steps = Annotated[int, Field(ge=1, le=50)]
Coordinate = Annotated[int, Field(ge=-1024, le=1024)]
Position = Annotated[list[Coordinate], Field(min_length=2, max_length=2)]
Rect = Annotated[list[Coordinate], Field(min_length=4, max_length=4)]

MAX_LISTED = 50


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


@command("view", "cel")
def view_cel(
    bridge: Any,
    frame: Index | None = None,
    layer: Index | None = None,
    scale: Scale | None = None,
    grid: bool = False,
) -> list:
    """See one layer of one frame alone, even if it is hidden."""
    result = bridge.call("cel_get_image", {"frame": frame, "layer": layer})
    return _show(result, f"Frame {result['frame']}, layer {result['layer']}", scale, grid)


@command("view", "pixels")
def view_pixels(
    bridge: Any, rect: Rect | None = None, frame: Index | None = None, layer: Index | None = None
) -> dict:
    """Read a cel's exact colors as rows and legend, the format draw pixels_set takes. "." is
    transparent."""
    result, image = _read_cel(bridge, frame, layer)
    area = _check_rect(rect) if rect else (0, 0, *image.size)
    return {
        "frame": result["frame"], "layer": result["layer"], **analysis.read_grid(image, area)
    }


@command("view", "colors")
def view_colors(
    bridge: Any, frame: Index | None = None, layer: Index | None = None, all: bool = False
) -> dict:
    """Count the pixels of each color in a cel, or in the whole project with all."""
    if all:
        images = [image for _, _, image in _read_all(bridge, frame, layer)]
    else:
        images = [_read_cel(bridge, frame, layer)[1]]
    colors = analysis.count_colors(images)
    return {"color_count": len(colors), "colors": colors[:MAX_SIDE]}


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


@command("draw", "erase", batch=True)
def draw_erase(
    bridge: Any, rect: Rect, frame: Index | None = None, layer: Index | None = None
) -> dict:
    """Make a rectangle transparent."""
    points = shapes.rectangle(_check_rect(rect), filled=True)
    return _paint_shape(bridge, points, "transparent", frame, layer)


@command("draw", "line", batch=True)
def draw_line(
    bridge: Any,
    start: Position,
    end: Position,
    color: str,
    thickness: Annotated[int, Field(ge=1, le=64)] = 1,
    frame: Index | None = None,
    layer: Index | None = None,
) -> dict:
    """Draw a line that includes both ends."""
    points = shapes.line(tuple(start), tuple(end), thickness)
    return _paint_shape(bridge, points, color, frame, layer)


@command("draw", "rectangle", batch=True)
def draw_rectangle(
    bridge: Any,
    rect: Rect,
    color: str,
    filled: bool = False,
    radius: Index = 0,
    frame: Index | None = None,
    layer: Index | None = None,
) -> dict:
    """Draw a rectangle. radius rounds its corners."""
    points = shapes.rectangle(_check_rect(rect), filled, radius)
    return _paint_shape(bridge, points, color, frame, layer)


@command("draw", "ellipse", batch=True)
def draw_ellipse(
    bridge: Any,
    rect: Rect,
    color: str,
    filled: bool = False,
    frame: Index | None = None,
    layer: Index | None = None,
) -> dict:
    """Draw the ellipse that fits in rect. A square rect gives a circle."""
    points = shapes.ellipse(_check_rect(rect), filled)
    return _paint_shape(bridge, points, color, frame, layer)


@command("draw", "bucket_fill", batch=True)
def draw_bucket_fill(
    bridge: Any,
    position: Position,
    color: str,
    tolerance: Annotated[int, Field(ge=0, le=255)] = 0,
    contiguous: bool = True,
    frame: Index | None = None,
    layer: Index | None = None,
) -> dict:
    """Fill the area of similar color around position. It only looks at that layer. Without
    contiguous it fills every similar pixel."""
    result, image = _read_cel(bridge, frame, layer)
    points = analysis.fill_area(image, tuple(position), tolerance, contiguous)
    return _paint_points(bridge, points, color, result["frame"], result["layer"])


@command("draw", "color_replace", batch=True)
def draw_color_replace(
    bridge: Any,
    old: str,
    new: str,
    all: bool = False,
    frame: Index | None = None,
    layer: Index | None = None,
) -> dict:
    """Replace a color in a cel, or in the whole project with all, as one undo step."""
    source, target = parse_color(old), parse_color(new)
    if all:
        cels = _read_all(bridge, frame, layer)
    else:
        result, image = _read_cel(bridge, frame, layer)
        cels = [(result["frame"], result["layer"], image)]
    edits = [
        {"frame": f, "layer": l, "pixels": [(x, y, target) for x, y in points]}
        for f, l, image in cels
        if (points := analysis.find_color(image, source))
    ]
    if not edits:
        return {"painted": 0}
    check_amount([pixel for edit in edits for pixel in edit["pixels"]])
    return bridge.call("cels_paint", {"cels": edits})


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


@command("palette", "list")
def palette_list(bridge: Any) -> dict:
    """List the palettes, and the colors of the current one."""
    return bridge.call("palette_list")


@command("palette", "create", batch=True)
def palette_create(bridge: Any, name: str, colors: list[str]) -> dict:
    """Create a palette of 1 to 64 different colors in the project and select it. Returns its
    final name, which changes if it was taken. undo does not remove it."""
    return bridge.call("palette_create", {"name": name, "colors": parse_palette(colors)})


@command("palette", "select", batch=True)
def palette_select(bridge: Any, name: str) -> dict:
    """Select a palette by name. undo does not revert it."""
    return bridge.call("palette_select", {"name": name})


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


# Quality


@command("quality", "palette")
def check_palette(
    bridge: Any,
    palette: str | None = None,
    max_colors: Annotated[int, Field(ge=1)] | None = None,
) -> dict:
    """Find colors in the project that are not in a palette, the current one by default, and
    check the number of colors."""
    chosen = bridge.call("palette_list", {"name": palette})
    allowed = {analysis.to_hex(tuple(bytes.fromhex(c[1:]))) for c in chosen["colors"]}
    used = analysis.count_colors([image for _, _, image in _read_all(bridge, None, None)])
    outside = [entry for entry in used if entry["color"] not in allowed]
    too_many = max_colors is not None and len(used) > max_colors
    return {
        "ok": not outside and not too_many, "palette": chosen["current"],
        "color_count": len(used), "outside_palette": outside[:MAX_LISTED],
    }


@command("quality", "orphan_pixels")
def check_orphan_pixels(
    bridge: Any, frame: Index | None = None, layer: Index | None = None
) -> dict:
    """Find pixels in a cel with no neighbor of their color, diagonals included. Some, such as
    a shine, can be on purpose."""
    found = analysis.orphans(_read_cel(bridge, frame, layer)[1])
    return {"ok": not found, "count": len(found), "pixels": found[:MAX_LISTED]}


@command("quality", "symmetry")
def check_symmetry(
    bridge: Any, axis: Literal["x", "y"], frame: Index | None = None, layer: Index | None = None
) -> dict:
    """Find pixels in a cel that differ from their mirror across the center of the canvas: axis
    x compares left with right, y top with bottom."""
    found = analysis.asymmetries(_read_cel(bridge, frame, layer)[1], axis)
    pairs = [
        {"position": first, "color": color, "mirror": second, "mirror_color": other}
        for first, color, second, other in found[:MAX_LISTED]
    ]
    return {"ok": not found, "count": len(found), "differences": pairs}


# Helpers


def _show(result: dict, subject: str, scale: int | None, grid: bool) -> list:
    image = decode(result["png"])
    scale = scale or default_scale(image)
    check_size(image.width * scale, image.height * scale)
    caption = f"{subject}, {image.width}x{image.height} pixels, shown at {scale}x."
    return [caption, Picture(data=encode(screenshot(image, scale, grid)), format="png")]


def _read_cel(bridge: Any, frame: int | None, layer: int | None) -> tuple[dict, Image.Image]:
    result = bridge.call("cel_get_image", {"frame": frame, "layer": layer})
    return result, decode(result["png"])


def _read_all(
    bridge: Any, frame: int | None, layer: int | None
) -> list[tuple[int, int, Image.Image]]:
    """Every cel with pixels, as frame, layer and image."""
    if frame is not None or layer is not None:
        raise invalid("all covers the whole project, so don't pass frame or layer with it")
    info = bridge.call("project_info")
    layers = [entry["index"] for entry in info["layers"] if entry["type"] in ("pixel", "tilemap")]
    return [
        (f, l, _read_cel(bridge, f, l)[1])
        for f in range(len(info["frame_durations"]))
        for l in layers
    ]


def _check_rect(rect: list[int]) -> tuple[int, int, int, int]:
    if rect[2] < 1 or rect[3] < 1:
        raise invalid("rect is [x, y, width, height], with a width and height of at least 1")
    return tuple(rect)


def _paint_shape(
    bridge: Any, points: set, color: str, frame: int | None, layer: int | None
) -> dict:
    """Shapes are cut at the edge of the canvas, like the native tools do."""
    project = bridge.call("project_info")
    width, height = project["width"], project["height"]
    inside = [(x, y) for x, y in points if 0 <= x < width and 0 <= y < height]
    if not inside:
        raise BridgeError("OUT_OF_RANGE", f"all of it is outside the {width}x{height} canvas")
    return _paint_points(bridge, inside, color, frame, layer)


def _paint_points(
    bridge: Any, points: Any, color: str, frame: int | None, layer: int | None
) -> dict:
    value = parse_color(color)
    pixels = check_amount([(x, y, value) for x, y in points])
    if not pixels:
        return {"frame": frame, "layer": layer, "painted": 0}
    return bridge.call("pixels_set", {"pixels": pixels, "frame": frame, "layer": layer})
