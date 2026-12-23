"""Drives the server over stdio, the way an MCP client does."""

import asyncio
import base64
import io
import json
import os
import sys

from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client
from PIL import Image


TOOLS = {
    "control", "project", "view", "draw", "layer", "animation", "palette", "io", "quality",
}


def test_draw_look_fix_animate_and_export(app, tmp_path):
    env = {
        "PIXELORAMA_MCP_PORT": str(app.port),
        "PIXELORAMA_MCP_TOKEN_FILE": str(app.token_file),
        "PIXELORAMA_MCP_EXPORT_DIR": str(tmp_path),
        "PIXELORAMA_MCP_PROJECT_DIR": str(tmp_path),
    }
    server = StdioServerParameters(
        command=sys.executable, args=["-m", "pixelorama_mcp.server"], env=dict(os.environ) | env
    )

    async def session_steps():
        async with stdio_client(server) as streams, ClientSession(*streams) as session:
            await session.initialize()
            assert {tool.name for tool in (await session.list_tools()).tools} == TOOLS

            async def call(tool, action, **arguments):
                result = await session.call_tool(tool, {"action": action, **arguments})
                assert not result.isError, result.content
                return result.content

            async def read(tool, action, **arguments):
                return json.loads((await call(tool, action, **arguments))[0].text)

            await call("project", "new", name="mcp", width=16, height=16)
            summary = await read("control", "batch", operations=[
                {"tool": "layer", "action": "add", "name": "ball"},
                {"tool": "draw", "action": "ellipse", "rect": [0, 0, 6, 6], "color": "#ff0000",
                 "filled": True},
                {"tool": "draw", "action": "pixels_set", "pixels": [[99, 0, "#ff0000"]]},
                {"tool": "layer", "action": "add"},
            ])
            assert summary["completed"] == 2 and summary["undo_steps"] == 2
            assert summary["failed"]["index"] == 2
            assert summary["failed"]["code"] == "OUT_OF_RANGE"

            _, picture = await call("view", "screenshot", grid=True)
            assert picture.mimeType == "image/png"
            assert Image.open(io.BytesIO(base64.b64decode(picture.data))).width > 512

            # A ball that moves right over 4 frames.
            for step in range(1, 4):
                await call("animation", "frame_duplicate")
                await call("animation", "cel_clear")
                await call("draw", "ellipse", rect=[step * 3, 0, 6, 6], color="#ff0000",
                           filled=True)
            await call("animation", "set_fps", fps=10)
            await call("view", "contact_sheet")
            await call("io", "export_animation", filename="mcp.gif", scale=2)
            await call("io", "export_spritesheet", filename="mcp.png")
            await call("project", "save", filename="mcp.pxo")

            await call("control", "undo", steps=11)
            status = await read("control", "status")
            assert len(status["project"]["layers"]) == status["project"]["frame_count"] == 1

            for arguments in ({"action": "add", "to": 1}, {"action": "nope"}, {}):
                assert (await session.call_tool("layer", arguments)).isError
            error = await session.call_tool(
                "draw", {"action": "pixels_set", "pixels": [[-1, 0, "#ff0000"]]}
            )
            assert error.isError and "OUT_OF_RANGE" in error.content[0].text

    asyncio.run(asyncio.wait_for(session_steps(), 40))
    sheet = Image.open(tmp_path / "mcp.png")
    assert sheet.size == (64, 16)
    boxes = [sheet.crop((i * 16, 0, i * 16 + 16, 16)).getbbox() for i in range(4)]
    assert boxes == [(i * 3, 0, i * 3 + 6, 6) for i in range(4)]
    animation = Image.open(tmp_path / "mcp.gif")
    assert (animation.n_frames, animation.size, animation.info["duration"]) == (4, (32, 32), 100)
    assert (tmp_path / "mcp.pxo").is_file()
