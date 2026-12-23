import asyncio

import pytest

from pixelorama_mcp import server
from pixelorama_mcp.bridge import BridgeError
from pixelorama_mcp.catalog import execute, run_batch


class FakeBridge:
    def __init__(self):
        self.calls = []

    def call(self, method, params=None):
        self.calls.append((method, params))
        if (params or {}).get("above") == 9:
            raise BridgeError("OUT_OF_RANGE", "layer 9 does not exist")
        if method == "project_info":
            return {"width": 8, "height": 8}
        return {} if method == "palette_create" else {"undo_steps": 1}


LAYER = {"tool": "layer", "action": "add"}
DRAW = {"tool": "draw", "action": "pixels_set"}


def test_batch_counts_only_steps_that_can_be_undone():
    palette = {"tool": "palette", "action": "create", "name": "p", "colors": ["#000000"]}
    summary = run_batch(FakeBridge(), [LAYER, palette, LAYER])
    assert (summary["completed"], summary["undo_steps"]) == (3, 2)
    assert "failed" not in summary


@pytest.mark.parametrize(
    "bad",
    [
        {"tool": "control", "action": "undo"},
        {"tool": "control", "action": "batch", "operations": []},
        {"tool": "project", "action": "save"},
        {"tool": None, "action": "add"},
        {"tool": ["layer"], "action": "add"},
        {"tool": "layer", "action": ["add"]},
        {"tool": "layer"},
        {},
        LAYER | {"unknown": 1},
        LAYER | {"above": -1},
        LAYER | {"above": 9},
        LAYER | {"bridge": 1},
        {"tool": "palette", "action": "create"},
        DRAW | {"rows": "aa", "legend": {"a": "#000000"}},
        DRAW | {"pixels": [[0, 0, "red"]]},
        {"tool": "draw", "action": "line", "start": [0], "end": [1, 1], "color": "#000000"},
        {"tool": "draw", "action": "ellipse", "rect": [0, 0, 0, 4], "color": "#000000"},
        {"tool": "draw", "action": "ellipse", "rect": [8, 0, 4, 4], "color": "#000000"},
    ],
)
def test_batch_stops_at_the_first_error(bad):
    summary = run_batch(FakeBridge(), [LAYER, LAYER, bad, LAYER, LAYER])
    assert (summary["completed"], summary["undo_steps"]) == (2, 2)
    assert summary["failed"]["index"] == 2


def test_batch_leaves_the_operations_as_they_were():
    operation = dict(LAYER, name="x")
    run_batch(FakeBridge(), [operation])
    assert operation == dict(LAYER, name="x")


def test_shapes_are_cut_at_the_canvas():
    bridge = FakeBridge()
    execute(bridge, "draw", "rectangle", {
        "rect": [-2, -2, 4, 4], "color": "#ff0000", "filled": True,
    })
    method, params = bridge.calls[-1]
    assert method == "pixels_set"
    assert sorted(params["pixels"]) == [(x, y, "#ff0000ff") for x in (0, 1) for y in (0, 1)]


def test_parameters_of_another_action_are_rejected():
    with pytest.raises(BridgeError) as error:
        execute(FakeBridge(), "layer", "add", {"to": 1})
    assert "it takes name, above" in error.value.message


def test_tools_describe_every_action():
    tools = {tool.name: tool for tool in asyncio.run(server.mcp.list_tools())}
    assert set(tools) == {
        "control", "project", "view", "draw", "layer", "animation", "palette", "io", "quality",
    }
    total = 0
    for tool in tools.values():
        choice = tool.inputSchema["properties"]["action"]
        actions = choice.get("enum") or [choice["const"]]
        assert tool.inputSchema["required"] == ["action"]
        assert all(f"- {action}(" in tool.description for action in actions)
        total += len(actions)
    assert total == 43
    assert "add(name?, above?)" in tools["layer"].description
