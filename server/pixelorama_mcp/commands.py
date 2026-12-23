"""Every command the agent can run. Docstrings are what the agent reads."""

from pathlib import Path
from typing import Annotated, Any, Literal

from mcp.server.fastmcp import Image as Picture
from PIL import Image
from pydantic import Field

from . import analysis, shapes
from .animation import encode_animation, spritesheet
from .bridge import BridgeError
from .catalog import command, run_batch
from .export import (
    check_overwrite,
    check_project_file,
    resolve_project,
    resolve_target,
    save,
)
from .images import (
    MAX_SCALE,
    check_size,
    contact_sheet,
    decode,
    default_scale,
    encode,
    screenshot,
    upscale,
)
from .pixels import MAX_SIDE, check_amount, invalid, parse_color, parse_palette, resolve_pixels

Index = Annotated[int, Field(ge=0)]
Side = Annotated[int, Field(ge=1, le=MAX_SIDE)]
Scale = Annotated[int, Field(ge=1, le=MAX_SCALE)]
Steps = Annotated[int, Field(ge=1, le=50)]
Coordinate = Annotated[int, Field(ge=-1024, le=1024)]
Position = Annotated[list[Coordinate], Field(min_length=2, max_length=2)]
Rect = Annotated[list[Coordinate], Field(min_length=4, max_length=4)]

MAX_LISTED = 50
MAX_FRAMES = 256


# Project


@command("project", "new")
def project_new(
    bridge: Any, name: str, width: Side, height: Side, fill_color: str = "transparent"
) -> dict:
    """Create a project with one layer and one frame, and focus it."""
    return bridge.call("project_new", {
        "name": name, "width": width, "height": height, "fill_color": parse_color(fill_color),
    })


@command("project", "open")
def project_open(bridge: Any, filename: str) -> dict:
    """Open a .pxo from the project folder in a new tab, or focus it if it is already open."""
    target = resolve_project(filename)
    check_project_file(target)
    return bridge.call("project_open", {"path": target.as_posix()})


@command("project", "save")
def project_save(bridge: Any, filename: str | None = None, overwrite: bool = False) -> dict:
    """Save the current project as a .pxo in the project folder. Without filename it uses the
    project's own file. Replacing any file needs overwrite, and saves the user's edits too."""
    if filename is None:
        current = bridge.call("project_info")["path"]
        if not current:
            raise invalid("the project was never saved, so pass a filename")
        target = resolve_project(Path(current).name)
        if Path(current).resolve() != target:
            raise BridgeError(
                "PATH_DENIED", "the project's file is outside the project folder; pass a filename"
            )
    else:
        target = resolve_project(filename)
    check_overwrite(target, overwrite)
    bridge.call("project_save", {"path": target.as_posix()})
    if not target.is_file():
        raise BridgeError("SAVE_FAILED", f"Pixelorama did not write {target}")
    return {"path": str(target)}


@command("project", "list")
def project_list(bridge: Any) -> dict:
    """List the open projects, and which have unsaved changes."""
    return bridge.call("project_list")


@command("project", "switch")
def project_switch(bridge: Any, project: Index) -> dict:
    """Focus an open project by its index in list."""
    return bridge.call("project_switch", {"project": project})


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


@command("view", "contact_sheet")
def view_contact_sheet(
    bridge: Any, first: Index | None = None, last: Index | None = None, scale: Scale | None = None
) -> list:
    """See all the frames, or from first to last, numbered in one image."""
    frames = _frame_range(bridge.call("project_info"), first, last, None)
    sheet, scale = contact_sheet(_render(bridge, frames), frames[0], scale)
    caption = f"Frames {frames[0]} to {frames[-1]}, shown at {scale}x."
    return [caption, Picture(data=encode(sheet), format="png")]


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


@command("animation", "frame_duplicate", batch=True)
def frame_duplicate(bridge: Any, frame: Index | None = None) -> dict:
    """Copy a frame with its drawing right after it, and select the copy."""
    return bridge.call("frame_duplicate", {"frame": frame})


@command("animation", "frame_remove", batch=True)
def frame_remove(bridge: Any, frame: Index) -> dict:
    """Remove a frame."""
    return bridge.call("frame_remove", {"frame": frame})


@command("animation", "frame_select", batch=True)
def frame_select(bridge: Any, frame: Index, layer: Index | None = None) -> dict:
    """Make a frame current, and a layer if given."""
    return bridge.call("frame_select", {"frame": frame, "layer": layer})


@command("animation", "cel_clear", batch=True)
def cel_clear(bridge: Any, frame: Index | None = None, layer: Index | None = None) -> dict:
    """Erase everything in one layer of one frame."""
    result, image = _read_cel(bridge, frame, layer)
    width = image.width
    points = [
        (i % width, i // width)
        for i, color in enumerate(analysis.visible_colors(image))
        if color[3]
    ]
    return _paint_points(bridge, points, "transparent", result["frame"], result["layer"])


@command("animation", "set_fps", batch=True)
def set_fps(bridge: Any, fps: Annotated[float, Field(ge=1, le=144)]) -> dict:
    """Set the frames per second. undo does not revert it."""
    return bridge.call("animation_set_fps", {"fps": fps})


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


@command("io", "export_spritesheet")
def export_spritesheet(
    bridge: Any,
    filename: str,
    columns: Annotated[int, Field(ge=1)] | None = None,
    tag: str | None = None,
    scale: Scale = 1,
    overwrite: bool = False,
) -> dict:
    """Export the frames, or those of a tag, to one .png, by default in a single row."""
    target = resolve_target(filename)
    frames = _frame_range(bridge.call("project_info"), None, None, tag)
    sheet = spritesheet(_render(bridge, frames), columns, scale)
    save(encode(sheet), target, overwrite)
    columns = min(columns or len(frames), len(frames))
    return {
        "path": str(target), "frames": len(frames), "columns": columns,
        "width": sheet.width, "height": sheet.height,
    }


@command("io", "export_animation")
def export_animation(
    bridge: Any,
    filename: str,
    tag: str | None = None,
    scale: Scale = 1,
    overwrite: bool = False,
) -> dict:
    """Export the frames, or those of a tag, as a looping .gif or .apng. notes says what the
    format could not keep."""
    target = resolve_target(filename, (".gif", ".apng"))
    info = bridge.call("project_info")
    frames = _frame_range(info, None, None, tag)
    durations = [1000 / info["fps"] * info["frame_durations"][frame] for frame in frames]
    data, notes = encode_animation(
        _render(bridge, frames), durations, target.suffix.lower()[1:], scale
    )
    save(data, target, overwrite)
    result = {"path": str(target), "frames": len(frames), "milliseconds": round(sum(durations))}
    return result | ({"notes": notes} if notes else {})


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


@command("control", "redo")
def redo(bridge: Any, steps: Steps = 1) -> dict:
    """Redo what you undid, unless something changed since."""
    return bridge.call("redo", {"steps": steps})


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


def _render(bridge: Any, frames: range) -> list[Image.Image]:
    return [decode(bridge.call("canvas_screenshot", {"frame": f})["png"]) for f in frames]


def _frame_range(info: dict, first: int | None, last: int | None, tag: str | None) -> range:
    count = len(info["frame_durations"])
    if tag is not None:
        found = next((entry for entry in info["tags"] if entry["name"] == tag), None)
        if not found:
            names = ", ".join(entry["name"] for entry in info["tags"]) or "none"
            raise invalid(f"there is no tag {tag!r}; the project has: {names}")
        first, last = found["first"], found["last"]
    first = 0 if first is None else first
    last = count - 1 if last is None else last
    if not first <= last < count:
        raise BridgeError(
            "OUT_OF_RANGE", f"frames {first} to {last} are not valid; there are {count}"
        )
    if last - first >= MAX_FRAMES:
        raise invalid(f"too many frames: {last - first + 1}, the limit is {MAX_FRAMES}")
    return range(first, last + 1)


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
