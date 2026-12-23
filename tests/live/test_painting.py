import random

import pytest

from pixelorama_mcp.bridge import BridgeError
from pixelorama_mcp.catalog import call

CLEAR = "#00000000"
RED = "#ff0000ff"


def cel(app, frame=0, layer=0):
    return app.hook("cel_pixels", frame=frame, layer=layer)


@pytest.fixture
def project(app):
    return call("project", "new", name="test", width=16, height=16)


def test_project_new_keeps_other_projects_open(app):
    before = app.hook("state")["project_count"]
    project = call("project", "new", name="sword", width=5, height=7, fill_color="#102030")
    assert (project["name"], project["width"], project["height"]) == ("sword", 5, 7)
    assert app.hook("state")["project_count"] == before + 1
    assert cel(app) == [["#102030ff"] * 5] * 7


def test_project_new_rejects_a_bad_name(app):
    with pytest.raises(BridgeError) as error:
        call("project", "new", name="a/b", width=5, height=5)
    assert error.value.code == "INVALID_PARAMS"


def test_full_grid_matches_and_is_one_ctrl_z(app, project):
    colors = [f"#{random.Random(i).randrange(1 << 24):06x}" for i in range(26)]
    legend = {chr(97 + i): color for i, color in enumerate(colors)}
    rng = random.Random(1)
    rows = ["".join(rng.choice(list(legend)) for _ in range(16)) for _ in range(16)]
    result = call("draw", "pixels_set", rows=rows, legend=legend)
    assert result["painted"] == 256 and result["undo_steps"] == 1
    assert cel(app) == [[legend[c] + "ff" for c in row] for row in rows]
    app.hook("ctrl_z")
    assert cel(app) == [[CLEAR] * 16] * 16


def test_out_of_range_pixel_paints_nothing(app, project):
    version = app.hook("state")["undo_version"]
    for point in ([16, 0], [0, 16], [-1, 0]):
        with pytest.raises(BridgeError) as error:
            call("draw", "pixels_set", pixels=[[3, 3, RED], [*point, RED]])
        assert error.value.code == "OUT_OF_RANGE"
    assert cel(app) == [[CLEAR] * 16] * 16
    assert app.hook("state")["undo_version"] == version


def test_painting_after_the_eraser_keeps_the_rest_in_place(app, project):
    call("draw", "pixels_set", rows=["a" * 16] * 16, legend={"a": RED})
    app.hook("stroke", tool="Eraser", **{"from": [0, 0], "to": [15, 0]})
    app.hook("stroke", tool="Eraser", **{"from": [0, 0], "to": [0, 15]})
    before = cel(app)
    assert app.hook("cel_bounds", frame=0, layer=0)[:2] != [0, 0], "the cel should be cropped"
    call("draw", "pixels_set", pixels=[[0, 0, "#00ff00"]])
    after = cel(app)
    assert after[0][0] == "#00ff00ff"
    after[0][0] = before[0][0]
    assert after == before
    app.hook("ctrl_z")
    assert cel(app) == before


def test_painting_an_emptied_cel_stays_inside_the_canvas(app, project):
    call("draw", "pixels_set", rows=["a" * 16] * 16, legend={"a": "transparent"})
    call("draw", "pixels_set", rows=["a" * 16] * 16, legend={"a": RED})
    assert app.hook("cel_bounds", frame=0, layer=0) == [0, 0, 16, 16]


def test_locked_layer(app, project):
    app.hook("set_layer", layer=0, property="locked", value=True)
    with pytest.raises(BridgeError) as error:
        call("draw", "pixels_set", pixels=[[0, 0, RED]])
    assert error.value.code == "LOCKED"


def test_missing_layer(app, project):
    with pytest.raises(BridgeError) as error:
        call("draw", "pixels_set", pixels=[[0, 0, RED]], layer=3)
    assert error.value.code == "OUT_OF_RANGE"


def test_busy_during_a_user_stroke(app, project):
    app.hook("begin_stroke", tool="Pencil", **{"from": [2, 2]})
    try:
        with pytest.raises(BridgeError) as error:
            call("draw", "pixels_set", pixels=[[0, 0, RED]])
        assert error.value.code == "BUSY"
    finally:
        app.hook("end_stroke", to=[4, 2])
    call("draw", "pixels_set", pixels=[[0, 0, RED]])
