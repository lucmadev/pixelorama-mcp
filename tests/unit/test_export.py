import pytest

from pixelorama_mcp.bridge import BridgeError
from pixelorama_mcp.export import resolve_target, save


@pytest.fixture
def folder(tmp_path, monkeypatch):
    folder = tmp_path / "out"
    folder.mkdir()
    monkeypatch.setenv("PIXELORAMA_MCP_EXPORT_DIR", str(folder))
    return folder


@pytest.mark.parametrize(
    "name",
    ["../out.png", "..\\out.png", "C:\\x.png", "C:x.png", "/x.png", "a/b.png", "x.png:y.png",
     "nul.png", "COM1.png", "x\0.png", "x.gif", "x", ".png", "...png", ""],
)
def test_rejected_names(folder, name):
    with pytest.raises(BridgeError):
        resolve_target(name)


def test_accepts_plain_names(folder):
    assert resolve_target("iron sword.PNG") == folder.resolve() / "iron sword.PNG"
    assert resolve_target("console.png")


@pytest.mark.parametrize("value", [None, "missing-folder"])
def test_needs_a_configured_folder(monkeypatch, value):
    monkeypatch.delenv("PIXELORAMA_MCP_EXPORT_DIR", raising=False)
    if value:
        monkeypatch.setenv("PIXELORAMA_MCP_EXPORT_DIR", value)
    with pytest.raises(BridgeError) as error:
        resolve_target("x.png")
    assert error.value.code == "CONFIG"


def test_overwrite(folder):
    target = resolve_target("x.png")
    save(b"one", target, overwrite=False)
    with pytest.raises(BridgeError) as error:
        save(b"two", target, overwrite=False)
    assert error.value.code == "FILE_EXISTS" and target.read_bytes() == b"one"
    save(b"two", target, overwrite=True)
    assert target.read_bytes() == b"two"
    assert list(folder.iterdir()) == [target]
