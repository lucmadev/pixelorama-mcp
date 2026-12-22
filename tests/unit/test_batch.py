import pytest

from pixelorama_mcp.batch import run_batch
from pixelorama_mcp.bridge import BridgeError


class FakeBridge:
    def __init__(self):
        self.calls = []

    def call(self, method, params):
        self.calls.append((method, params))
        if params.get("above") == 9:
            raise BridgeError("OUT_OF_RANGE", "layer 9 does not exist")
        return {} if method == "palette_create" else {"undo_steps": 1}


LAYER = {"method": "layer_add"}


def test_counts_only_steps_that_can_be_undone():
    palette = {"method": "palette_create", "params": {"name": "p", "colors": ["#000000"]}}
    summary = run_batch(FakeBridge(), [LAYER, palette, LAYER])
    assert (summary["completed"], summary["undo_steps"]) == (3, 2)
    assert "failed" not in summary


@pytest.mark.parametrize(
    "bad",
    [
        {"method": "undo"},
        {"method": "batch_run", "params": {"operations": []}},
        {"method": None},
        {"method": ["layer_add"]},
        {},
        {"method": "layer_add", "params": []},
        {"method": "layer_add", "params": {"unknown": 1}},
        {"method": "layer_add", "params": {"above": -1}},
        {"method": "layer_add", "params": {"above": 9}},
        {"method": "layer_add", "name": "misplaced"},
        {"method": "palette_create"},
        {"method": "pixels_set", "params": {"rows": "aa", "legend": {"a": "#000000"}}},
        {"method": "pixels_set", "params": {"pixels": [[0, 0, "red"]]}},
    ],
)
def test_stops_at_the_first_error(bad):
    bridge = FakeBridge()
    summary = run_batch(bridge, [LAYER, LAYER, bad, LAYER, LAYER])
    assert (summary["completed"], summary["undo_steps"]) == (2, 2)
    assert summary["failed"]["index"] == 2
    assert len(bridge.calls) <= 3
