"""Runs several operations over one connection."""

from pydantic import ValidationError, validate_call

from .bridge import Bridge, BridgeError
from .params import frame_add_params, layer_add_params, palette_create_params, pixels_set_params
from .pixels import invalid

_BUILDERS = {
    "pixels_set": validate_call(pixels_set_params),
    "layer_add": validate_call(layer_add_params),
    "frame_add": validate_call(frame_add_params),
    "palette_create": validate_call(palette_create_params),
}


def run_batch(bridge: Bridge, operations: list[dict]) -> dict:
    results: list[dict] = []
    undo_steps = 0
    failed = None
    for index, operation in enumerate(operations):
        try:
            method, params = _prepare(operation)
            result = bridge.call(method, params)
        except BridgeError as error:
            failed = {"index": index, "code": error.code, "message": error.message}
            break
        undo_steps += result.get("undo_steps", 0)
        results.append(result)
    summary = {"completed": len(results), "undo_steps": undo_steps, "results": results}
    return summary | ({"failed": failed} if failed else {})


def _prepare(operation: dict) -> tuple[str, dict]:
    method = operation.get("method")
    params = operation.get("params", {})
    if not isinstance(method, str) or method not in _BUILDERS:
        raise invalid(f"method {method!r} is not allowed; use one of {', '.join(_BUILDERS)}")
    if not isinstance(params, dict) or operation.keys() - {"method", "params"}:
        raise invalid("an operation only has method, and params as an object")
    try:
        return method, _BUILDERS[method](**params)
    except ValidationError as error:
        details = "; ".join(
            f"{'.'.join(map(str, item['loc']))}: {item['msg']}" for item in error.errors()[:3]
        )
        raise invalid(f"{method}: {details}") from None
