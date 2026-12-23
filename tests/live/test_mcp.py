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
    "project", "view", "draw", "layer", "animation", "palette", "io", "control", "quality",
}


def test_draw_look_fix_and_export(app, tmp_path):
    env = {
        "PIXELORAMA_MCP_PORT": str(app.port),
        "PIXELORAMA_MCP_TOKEN_FILE": str(app.token_file),
        "PIXELORAMA_MCP_EXPORT_DIR": str(tmp_path),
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

            await call("project", "new", name="mcp", width=16, height=16)
            batch = [
                {"tool": "layer", "action": "add", "name": "fill"},
                {"tool": "draw", "action": "pixels_set", "rows": ["ab"],
                 "legend": {"a": "#ff0000", "b": "#00ff00"}},
                {"tool": "draw", "action": "pixels_set", "pixels": [[99, 0, "#ff0000"]]},
                {"tool": "layer", "action": "add"},
                {"tool": "layer", "action": "add"},
            ]
            summary = json.loads((await call("control", "batch", operations=batch))[0].text)
            assert summary["completed"] == 2 and summary["undo_steps"] == 2
            assert summary["failed"]["index"] == 2
            assert summary["failed"]["code"] == "OUT_OF_RANGE"

            _, picture = await call("view", "screenshot", grid=True)
            assert picture.mimeType == "image/png"
            assert Image.open(io.BytesIO(base64.b64decode(picture.data))).width > 512

            await call("draw", "pixels_set", pixels=[[1, 0, "#0000ff"]])
            await call("io", "export_image", filename="mcp.png")
            await call("control", "undo", steps=3)
            status = json.loads((await call("control", "status"))[0].text)
            assert len(status["project"]["layers"]) == 1

            error = await session.call_tool(
                "draw", {"action": "pixels_set", "pixels": [[-1, 0, "#ff0000"]]}
            )
            assert error.isError and "OUT_OF_RANGE" in error.content[0].text

    asyncio.run(asyncio.wait_for(session_steps(), 40))
    image = Image.open(tmp_path / "mcp.png")
    assert image.size == (16, 16)
    assert image.getpixel((0, 0)) == (255, 0, 0, 255)
    assert image.getpixel((1, 0)) == (0, 0, 255, 255)
