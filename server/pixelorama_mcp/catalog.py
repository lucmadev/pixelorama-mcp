"""The commands, grouped in tools that take an action.

A command is a function whose first parameter is the bridge. Its signature and docstring
make up the tool's schema and description, and validate what the agent sends."""

import inspect
import typing
from collections.abc import Callable
from dataclasses import dataclass
from typing import Any, Literal, Optional

from pydantic import ValidationError, validate_call

from .bridge import Bridge, BridgeError
from .pixels import invalid


@dataclass(frozen=True)
class Command:
    run: Callable
    parameters: dict[str, inspect.Parameter]
    summary: str
    batch: bool


_COMMANDS: dict[str, dict[str, Command]] = {}


def command(tool: str, action: str, batch: bool = False) -> Callable:
    """Register a command. batch allows it inside a batch."""

    def register(function: Callable) -> Callable:
        hints = typing.get_type_hints(function, include_extras=True)
        parameters = {
            name: parameter.replace(annotation=hints[name])
            for name, parameter in list(inspect.signature(function).parameters.items())[1:]
        }
        summary = " ".join(inspect.getdoc(function).split())
        _COMMANDS.setdefault(tool, {})[action] = Command(
            validate_call(function), parameters, summary, batch
        )
        return function

    return register


def execute(bridge: Any, tool: str, action: str, params: dict) -> Any:
    chosen = _find(tool, action)
    unknown = params.keys() - chosen.parameters.keys()
    if unknown:
        raise invalid(
            f"{tool} {action} does not take {', '.join(sorted(unknown))}; "
            f"it takes {', '.join(chosen.parameters) or 'no parameters'}"
        )
    try:
        return chosen.run(bridge, **params)
    except ValidationError as error:
        details = "; ".join(
            f"{'.'.join(map(str, item['loc']))}: {item['msg']}" for item in error.errors()[:3]
        )
        raise invalid(f"{tool} {action}: {details}") from None


def call(tool: str, action: str, **params: Any) -> Any:
    """Run one command over its own connection."""
    with Bridge() as bridge:
        return execute(bridge, tool, action, params)


def run_batch(bridge: Any, operations: list[dict]) -> dict:
    """Run operations in order, up to the first that fails."""
    results: list[dict] = []
    undo_steps = 0
    failed = None
    for index, operation in enumerate(operations):
        try:
            params = dict(operation)
            tool, action = params.pop("tool", None), params.pop("action", None)
            if not _find(tool, action).batch:
                raise invalid(f"{tool} {action} can't go in a batch")
            result = execute(bridge, tool, action, params)
        except BridgeError as error:
            failed = {"index": index, "code": error.code, "message": error.message}
            break
        undo_steps += result.get("undo_steps", 0)
        results.append(result)
    summary = {"completed": len(results), "undo_steps": undo_steps, "results": results}
    return summary | ({"failed": failed} if failed else {})


def build_tool(tool: str, intro: str) -> Callable:
    """A function for FastMCP that takes the action and every parameter its commands use."""
    actions = _COMMANDS[tool]
    merged: dict[str, inspect.Parameter] = {}
    for chosen in actions.values():
        for name, parameter in chosen.parameters.items():
            optional = parameter.replace(
                default=None,
                annotation=Optional[parameter.annotation],
                kind=inspect.Parameter.KEYWORD_ONLY,
            )
            if merged.setdefault(name, optional).annotation != optional.annotation:
                raise TypeError(f"{tool}: {name} has a different type in two actions")

    def run(action: str, **params: Any) -> Any:
        given = {name: value for name, value in params.items() if value is not None}
        return call(tool, action, **given)

    choice = inspect.Parameter(
        "action", inspect.Parameter.POSITIONAL_OR_KEYWORD, annotation=Literal[tuple(actions)]
    )
    run.__name__ = tool
    run.__doc__ = "\n".join(
        [intro, ""] + [_describe(name, chosen) for name, chosen in actions.items()]
    )
    run.__signature__ = inspect.Signature([choice, *merged.values()])
    run.__annotations__ = {"action": choice.annotation} | {
        name: parameter.annotation for name, parameter in merged.items()
    }
    return run


def _find(tool: Any, action: Any) -> Command:
    actions = _COMMANDS.get(tool) if isinstance(tool, str) else None
    if actions is None:
        raise invalid(f"there is no tool {tool!r}; use one of {', '.join(_COMMANDS)}")
    if not isinstance(action, str) or action not in actions:
        raise invalid(f"{tool} has no action {action!r}; use one of {', '.join(actions)}")
    return actions[action]


def _describe(action: str, chosen: Command) -> str:
    parameters = []
    for name, parameter in chosen.parameters.items():
        if parameter.default is inspect.Parameter.empty:
            parameters.append(name)
        elif parameter.default is None:
            parameters.append(f"{name}?")
        else:
            parameters.append(f"{name}={parameter.default!r}")
    return f"- {action}({', '.join(parameters)}): {chosen.summary}"
