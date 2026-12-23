import pytest
from PIL import Image

from pixelorama_mcp.bridge import BridgeError
from pixelorama_mcp.catalog import call


@pytest.fixture(autouse=True)
def folder(tmp_path, monkeypatch):
    folder = tmp_path / "out"
    folder.mkdir()
    monkeypatch.setenv("PIXELORAMA_MCP_EXPORT_DIR", str(folder))
    call("project", "new", name="export", width=4, height=3)
    call("draw", "pixels_set", pixels=[[1, 2, "#ff0000"]])
    return folder


@pytest.mark.parametrize("scale", [1, 16])
def test_export_keeps_transparency_and_scale(folder, scale):
    result = call("io", "export_image", filename="x.png", scale=scale)
    assert result["path"] == str(folder.resolve() / "x.png")
    image = Image.open(result["path"])
    assert image.size == (4 * scale, 3 * scale) == (result["width"], result["height"])
    assert image.getpixel((1 * scale, 2 * scale)) == (255, 0, 0, 255)
    assert image.getpixel((0, 0))[3] == 0


def test_cannot_leave_the_folder(folder):
    with pytest.raises(BridgeError) as error:
        call("io", "export_image", filename="../outside.png")
    assert error.value.code == "PATH_DENIED"
    assert not (folder.parent / "outside.png").exists()


def test_second_export_needs_overwrite():
    call("io", "export_image", filename="x.png")
    with pytest.raises(BridgeError) as error:
        call("io", "export_image", filename="x.png")
    assert error.value.code == "FILE_EXISTS"
    call("io", "export_image", filename="x.png", overwrite=True)
