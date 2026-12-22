"""Writes exports, only inside PIXELORAMA_MCP_EXPORT_DIR."""

import os
import re
import tempfile
from pathlib import Path

from .bridge import BridgeError

# Separators, characters Windows forbids (":" would open an alternate stream), controls.
_FORBIDDEN = re.compile(r'[\\/:*?"<>|\x00-\x1f]')
_RESERVED = re.compile(r"(con|prn|aux|nul|com[0-9]|lpt[0-9])\s*(\.|$)", re.IGNORECASE)


def resolve_target(filename: str) -> Path:
    configured = os.environ.get("PIXELORAMA_MCP_EXPORT_DIR")
    if not configured:
        raise BridgeError("CONFIG", "PIXELORAMA_MCP_EXPORT_DIR is not set")
    folder = Path(configured).resolve()
    if not folder.is_dir():
        raise BridgeError("CONFIG", f"PIXELORAMA_MCP_EXPORT_DIR is not a folder: {folder}")
    if _FORBIDDEN.search(filename) or _RESERVED.match(filename):
        raise BridgeError("PATH_DENIED", f"{filename!r} must be a plain file name, without folders")
    if not filename.lower().endswith(".png") or not filename[:-4].strip(" ."):
        raise BridgeError("INVALID_PARAMS", "filename must end in .png")
    return folder / filename


def save(data: bytes, target: Path, overwrite: bool) -> None:
    try:
        if overwrite:
            _replace(data, target)
        else:
            with open(target, "xb") as file:
                file.write(data)
    except FileExistsError:
        raise BridgeError(
            "FILE_EXISTS", f"{target.name} already exists; pass overwrite to replace it"
        ) from None
    except OSError as error:
        raise BridgeError("EXPORT_FAILED", f"could not write {target}: {error}") from error


def _replace(data: bytes, target: Path) -> None:
    """Swap the file in one go. This also replaces a symlink instead of writing through it."""
    descriptor, temporary = tempfile.mkstemp(suffix=".tmp", dir=target.parent)
    try:
        with os.fdopen(descriptor, "wb") as file:
            file.write(data)
        os.replace(temporary, target)
    finally:
        Path(temporary).unlink(missing_ok=True)
