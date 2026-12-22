"""Turns tool arguments into the parameters each extension command expects."""

from typing import Annotated

from pydantic import Field

from .pixels import parse_palette, resolve_pixels

Index = Annotated[int, Field(ge=0)]


def pixels_set_params(
    rows: list[str] | None = None,
    legend: dict[str, str] | None = None,
    x: int = 0,
    y: int = 0,
    pixels: list[list[int | str]] | None = None,
    frame: Index | None = None,
    layer: Index | None = None,
) -> dict:
    return {"pixels": resolve_pixels(pixels, rows, legend, x, y), "frame": frame, "layer": layer}


def layer_add_params(name: str | None = None, above: Index | None = None) -> dict:
    return {"name": name, "above": above}


def frame_add_params(after: Index | None = None) -> dict:
    return {"after": after}


def palette_create_params(name: str, colors: list[str]) -> dict:
    return {"name": name, "colors": parse_palette(colors)}
