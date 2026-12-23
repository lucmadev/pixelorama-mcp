import pytest

from pixelorama_mcp.bridge import BridgeError
from pixelorama_mcp.catalog import call

RED = "#ff0000ff"


def tree():
    """Layer names from the bottom up, with their group."""
    layers = call("layer", "list")["layers"]
    return [
        entry["name"] + (f"<{layers[entry['parent']]['name']}" if entry["parent"] is not None else "")
        for entry in layers
    ]


@pytest.fixture(autouse=True)
def project(app):
    """Layers a, b, c and d, from the bottom up."""
    call("project", "new", name="layers", width=4, height=4)
    call("layer", "rename", layer=0, name="a")
    for name in "bcd":
        call("layer", "add", name=name)


def test_remove(app):
    call("draw", "pixels_set", pixels=[[0, 0, RED]], layer=1)
    result = call("layer", "remove", layer=1)
    assert (result["layer_count"], result["undo_steps"]) == (3, 1)
    assert tree() == ["a", "c", "d"]
    app.hook("ctrl_z")
    assert tree() == ["a", "b", "c", "d"]
    assert app.hook("cel_pixels", frame=0, layer=1)[0][0] == RED


def test_the_last_layer_and_locked_ones_stay(app):
    app.hook("set_layer", layer=3, property="locked", value=True)
    with pytest.raises(BridgeError) as error:
        call("layer", "remove", layer=3)
    assert error.value.code == "LOCKED"
    app.hook("set_layer", layer=3, property="locked", value=False)
    app.hook("add_group", above=3, count=4, name="g")
    with pytest.raises(BridgeError) as error:
        call("layer", "remove", layer=4)
    assert error.value.code == "INVALID_PARAMS"
    for _ in range(4):
        call("layer", "remove", layer=0)
    with pytest.raises(BridgeError):
        call("layer", "remove", layer=0)


def test_rename_updates_the_timeline(app):
    assert call("layer", "rename", layer=1, name="outline")["undo_steps"] == 1
    assert app.hook("layer_labels") == tree() == ["a", "outline", "c", "d"]
    app.hook("ctrl_z")
    assert app.hook("layer_labels") == tree() == ["a", "b", "c", "d"]
    assert "undo_steps" not in call("layer", "rename", layer=1, name="b")


def test_hide_and_show(app):
    assert call("layer", "set_visible", layer=2, visible=False)["undo_steps"] == 1
    assert [entry["visible"] for entry in call("layer", "list")["layers"]] == [1, 1, 0, 1]
    assert "undo_steps" not in call("layer", "set_visible", layer=2, visible=False)
    app.hook("ctrl_z")
    assert all(entry["visible"] for entry in call("layer", "list")["layers"])


@pytest.mark.parametrize(
    ("layer", "to", "expected"),
    [(0, 3, "bcda"), (3, 0, "dabc"), (1, 2, "acbd"), (2, 1, "acbd")],
)
def test_move(app, layer, to, expected):
    call("draw", "pixels_set", pixels=[[0, 0, RED]], layer=layer)
    assert call("layer", "move", layer=layer, to=to)["undo_steps"] == 1
    assert tree() == app.hook("layer_labels") == list(expected)
    assert app.hook("cel_pixels", frame=0, layer=to)[0][0] == RED
    app.hook("ctrl_z")
    assert tree() == ["a", "b", "c", "d"]
    assert "undo_steps" not in call("layer", "move", layer=layer, to=layer)


@pytest.mark.parametrize(
    ("layer", "to", "expected"),
    [
        (0, 1, ["b<g", "a<g", "c<g", "g", "d"]),
        (0, 3, ["b<g", "c<g", "g", "a", "d"]),
        (4, 3, ["a", "b<g", "c<g", "d<g", "g"]),
        (4, 1, ["a", "d", "b<g", "c<g", "g"]),
        (1, 2, ["a", "c<g", "b<g", "g", "d"]),
        (1, 3, ["a", "c<g", "g", "b", "d"]),
        (2, 0, ["c", "a", "b<g", "g", "d"]),
        (3, 4, ["a", "d", "b<g", "c<g", "g"]),
        (3, 2, ["b<g", "c<g", "g", "a", "d"]),
    ],
)
def test_move_never_splits_a_group(app, layer, to, expected):
    app.hook("add_group", above=2, count=2, name="g")
    start = ["a", "b<g", "c<g", "g", "d"]
    assert tree() == start
    call("layer", "move", layer=layer, to=to)
    assert tree() == expected
    app.hook("ctrl_z")
    assert tree() == start


def test_a_group_does_not_fit_below_its_layers(app):
    app.hook("add_group", above=2, count=2, name="g")
    with pytest.raises(BridgeError) as error:
        call("layer", "move", layer=3, to=1)
    assert error.value.code == "OUT_OF_RANGE"
