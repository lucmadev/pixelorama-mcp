import pytest
from PIL import Image

from pixelorama_mcp import server
from pixelorama_mcp.bridge import BridgeError


@pytest.fixture(autouse=True)
def folder(tmp_path, monkeypatch):
    folder = tmp_path / "out"
    folder.mkdir()
    monkeypatch.setenv("PIXELORAMA_MCP_EXPORT_DIR", str(folder))
    server.project_new("export", 4, 3)
    server.pixels_set(pixels=[[1, 2, "#ff0000"]])
    return folder


@pytest.mark.parametrize("scale", [1, 16])
def test_export_keeps_transparency_and_scale(folder, scale):
    result = server.export_image("x.png", scale=scale)
    assert result["path"] == str(folder.resolve() / "x.png")
    image = Image.open(result["path"])
    assert image.size == (4 * scale, 3 * scale) == (result["width"], result["height"])
    assert image.getpixel((1 * scale, 2 * scale)) == (255, 0, 0, 255)
    assert image.getpixel((0, 0))[3] == 0


def test_cannot_leave_the_folder(folder):
    with pytest.raises(BridgeError) as error:
        server.export_image("../outside.png")
    assert error.value.code == "PATH_DENIED"
    assert not (folder.parent / "outside.png").exists()


def test_second_export_needs_overwrite():
    server.export_image("x.png")
    with pytest.raises(BridgeError) as error:
        server.export_image("x.png")
    assert error.value.code == "FILE_EXISTS"
    server.export_image("x.png", overwrite=True)
