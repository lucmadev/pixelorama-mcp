"""Files in the configured folders. Nothing is read or written outside them."""

import json
import os
import re
import tempfile
import zipfile
from pathlib import Path

from .bridge import BridgeError

# Separators, characters Windows forbids (":" would open an alternate stream), controls.
_FORBIDDEN = re.compile(r'[\\/:*?"<>|\x00-\x1f]')
_RESERVED = re.compile(r"(con|prn|aux|nul|com[0-9]|lpt[0-9])\s*(\.|$)", re.IGNORECASE)


EXPORT_DIR = "PIXELORAMA_MCP_EXPORT_DIR"
PROJECT_DIR = "PIXELORAMA_MCP_PROJECT_DIR"
MAX_PROJECT_JSON = 64 * 1024 * 1024


def resolve_target(
    filename: str, suffixes: tuple[str, ...] = (".png",), variable: str = EXPORT_DIR
) -> Path:
    configured = os.environ.get(variable)
    if not configured:
        raise BridgeError("CONFIG", f"{variable} is not set")
    folder = Path(configured).resolve()
    if not folder.is_dir():
        raise BridgeError("CONFIG", f"{variable} is not a folder: {folder}")
    if _FORBIDDEN.search(filename) or _RESERVED.match(filename):
        raise BridgeError("PATH_DENIED", f"{filename!r} must be a plain file name, without folders")
    stem, suffix = os.path.splitext(filename)
    if suffix.lower() not in suffixes or not stem.strip(" ."):
        raise BridgeError("INVALID_PARAMS", f"filename must end in {' or '.join(suffixes)}")
    return folder / filename


def resolve_project(filename: str) -> Path:
    """Pixelorama reads and writes this file itself, so a link must not lead it elsewhere."""
    target = resolve_target(filename, (".pxo",), PROJECT_DIR)
    if target.is_symlink() or target.resolve().parent != target.parent:
        raise BridgeError("PATH_DENIED", f"{filename!r} is a link")
    return target


def check_overwrite(target: Path, overwrite: bool) -> None:
    if target.exists() and not (overwrite and target.is_file()):
        raise BridgeError(
            "FILE_EXISTS", f"{target.name} already exists; pass overwrite to replace it"
        )


def check_project_file(target: Path) -> None:
    """Pixelorama shows a dialog or opens half a project when the file is damaged."""
    if not target.is_file():
        raise BridgeError("FILE_NOT_FOUND", f"there is no {target.name} in {target.parent}")
    try:
        with zipfile.ZipFile(target) as archive:
            if archive.getinfo("data.json").file_size > MAX_PROJECT_JSON:
                raise ValueError("data.json is too big")
            if damaged := archive.testzip():
                raise ValueError(f"{damaged} is damaged")
            data = json.loads(archive.read("data.json"))
        if not data["frames"] or not data["layers"] or min(data["size_x"], data["size_y"]) < 1:
            raise ValueError("it has no frames, layers or size")
    except (OSError, ValueError, KeyError, TypeError, RuntimeError, zipfile.BadZipFile) as error:
        raise BridgeError(
            "INVALID_FILE", f"{target.name} is not a project this version can open ({error})"
        ) from None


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
