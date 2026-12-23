"""Project files and redo."""

import zipfile

import pytest

from pixelorama_mcp.bridge import BridgeError
from pixelorama_mcp.catalog import call

RED, GREEN = "#ff0000", "#00ff00"


@pytest.fixture(autouse=True)
def folder(app, tmp_path, monkeypatch):
    folder = tmp_path / "projects"
    folder.mkdir()
    monkeypatch.setenv("PIXELORAMA_MCP_PROJECT_DIR", str(folder))
    call("project", "new", name="start", width=4, height=3)
    call("draw", "pixels_set", pixels=[[1, 1, RED]])
    return folder


def fails(code, tool, action, **params):
    with pytest.raises(BridgeError) as error:
        call(tool, action, **params)
    assert error.value.code == code, error.value


def current():
    return next(p for p in call("project", "list")["projects"] if p["current"])


def reload(app, folder, name):
    """Open a copy, since the original is still open."""
    (folder / "copy.pxo").write_bytes((folder / name).read_bytes())
    return call("project", "open", filename="copy.pxo")


def test_save_and_open(app, folder):
    call("layer", "add", name="top")
    call("animation", "frame_add")
    call("animation", "set_fps", fps=9)
    result = call("project", "save", filename="hero.pxo")
    assert result == {"path": str(folder.resolve() / "hero.pxo")}
    assert current()["name"] == "hero" and not current()["unsaved_changes"]
    opened = reload(app, folder, "hero.pxo")
    assert (opened["name"], opened["frame_count"], opened["already_open"]) == ("copy", 2, False)
    assert [layer["name"] for layer in opened["layers"]][1] == "top"
    assert call("project", "info")["fps"] == 9
    assert app.hook("cel_pixels", frame=0, layer=0)[1][1] == "#ff0000ff"
    assert call("control", "undo") == {"undone": 0}
    call("draw", "pixels_set", pixels=[[0, 0, GREEN]], frame=0, layer=0)
    assert call("control", "undo") == {"undone": 1}
    assert app.hook("cel_pixels", frame=0, layer=0)[1][1] == "#ff0000ff"


def test_opening_twice_focuses_the_same_tab(app):
    call("project", "save", filename="hero.pxo")
    call("project", "new", name="other", width=2, height=2)
    count = app.hook("state")["project_count"]
    assert call("project", "open", filename="hero.pxo")["already_open"]
    assert app.hook("state")["project_count"] == count and current()["name"] == "hero"


def test_opening_does_not_replace_an_empty_project(app, folder):
    call("project", "save", filename="hero.pxo")
    call("project", "new", name="empty", width=2, height=2)
    count = app.hook("state")["project_count"]
    reload(app, folder, "hero.pxo")
    assert app.hook("state")["project_count"] == count + 1


def test_replacing_needs_overwrite(app, folder):
    call("project", "save", filename="hero.pxo")
    call("draw", "pixels_set", pixels=[[0, 0, GREEN]])
    before = (folder / "hero.pxo").read_bytes()
    fails("FILE_EXISTS", "project", "save", filename="hero.pxo")
    fails("FILE_EXISTS", "project", "save")
    assert (folder / "hero.pxo").read_bytes() == before
    call("project", "save", overwrite=True)
    reload(app, folder, "hero.pxo")
    assert app.hook("cel_pixels", frame=0, layer=0)[0][0] == "#00ff00ff"
    assert [path.name for path in folder.iterdir()] == ["copy.pxo", "hero.pxo"]


def test_files_stay_in_the_folder(folder, tmp_path, monkeypatch):
    fails("PATH_DENIED", "project", "save", filename="../out.pxo")
    fails("INVALID_PARAMS", "project", "save", filename="out.png")
    fails("INVALID_PARAMS", "project", "save")
    call("project", "save", filename="hero.pxo")
    other = tmp_path / "other"
    other.mkdir()
    monkeypatch.setenv("PIXELORAMA_MCP_PROJECT_DIR", str(other))
    fails("PATH_DENIED", "project", "save", overwrite=True)
    monkeypatch.delenv("PIXELORAMA_MCP_PROJECT_DIR")
    fails("CONFIG", "project", "open", filename="hero.pxo")


def test_damaged_files_are_not_opened(app, folder):
    count = app.hook("state")["project_count"]
    (folder / "text.pxo").write_text("hello")
    with zipfile.ZipFile(folder / "empty.pxo", "w") as archive:
        archive.writestr("data.json", "{}")
    fails("INVALID_FILE", "project", "open", filename="text.pxo")
    fails("INVALID_FILE", "project", "open", filename="empty.pxo")
    fails("FILE_NOT_FOUND", "project", "open", filename="none.pxo")
    assert app.hook("state")["project_count"] == count


def test_switch():
    first = current()["index"]
    call("project", "new", name="second", width=2, height=2)
    assert call("project", "info", project=first)["name"] == "start"
    assert call("project", "switch", project=first)["name"] == "start"
    assert current()["index"] == first
    fails("OUT_OF_RANGE", "project", "switch", project=999)


def pixels(app):
    row = app.hook("cel_pixels", frame=0, layer=0)[0]
    return "".join("." if color == "#00000000" else "x" for color in row)


def test_redo(app):
    for x in range(3):
        call("draw", "pixels_set", pixels=[[x, 0, RED]])
    call("control", "undo", steps=3)
    assert call("control", "redo", steps=2) == {"redone": 2}
    assert pixels(app) == "xx.."
    assert call("control", "undo") == {"undone": 1}
    assert call("control", "redo", steps=9) == {"redone": 2}
    assert call("control", "redo") == {"redone": 0}
    assert pixels(app) == "xxx."


def test_redo_stops_at_a_new_change(app):
    call("control", "undo")
    app.hook("stroke", tool="Pencil", **{"from": [0, 0], "to": [0, 0]})
    app.hook("ctrl_z")
    assert call("control", "redo") == {"redone": 0}
    call("draw", "pixels_set", pixels=[[3, 0, RED]])
    call("control", "undo")
    call("draw", "pixels_set", pixels=[[2, 0, RED]])
    assert call("control", "redo") == {"redone": 0}
    assert pixels(app) == "..x."


def test_redo_after_a_forced_undo_gives_the_user_their_work_back(app):
    app.hook("stroke", tool="Pencil", **{"from": [0, 0], "to": [0, 0]})
    call("draw", "pixels_set", pixels=[[3, 0, RED]])
    assert call("control", "undo", steps=2, force=True) == {"undone": 2}
    assert call("control", "redo") == {"redone": 1}
    assert pixels(app) == "x..."
    fails("USER_CHANGED", "control", "undo")
    assert call("control", "redo") == {"redone": 1}
    assert call("control", "undo", steps=5) == {"undone": 1}
    assert pixels(app) == "x..."
