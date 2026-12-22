"""Build build/PixeloramaMCP.pck with Godot 4.7 (GODOT env var, or godot on PATH)."""

import os
import shutil
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent


def pack(source: Path, output: Path) -> Path:
    godot = os.environ.get("GODOT") or shutil.which("godot")
    if not godot:
        sys.exit("Godot 4.7 not found: set GODOT to its executable")
    output.parent.mkdir(parents=True, exist_ok=True)
    output.unlink(missing_ok=True)
    # An empty --path keeps Godot from treating the repo as a project.
    subprocess.run(
        [godot, "--headless", "--path", str(output.parent), "--script", str(ROOT / "tools/pack.gd"),
         "--", str(source), str(output)],
        check=True, timeout=60, stdin=subprocess.DEVNULL,
    )
    if not output.is_file():
        sys.exit(f"Godot did not create {output}")
    return output


if __name__ == "__main__":
    print(pack(ROOT / "extension", ROOT / "build/PixeloramaMCP.pck"))
