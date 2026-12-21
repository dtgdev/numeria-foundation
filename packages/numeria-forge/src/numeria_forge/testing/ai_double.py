"""A local stand-in for the Anthropic client (Canon Write Access Hardening C4).

Installed as the ``anthropic`` module for the whole test run (see the
backend's ``conftest.py``), so every ``import anthropic`` in the Studio's
AI services gets this module instead of the real SDK -- whether or not
the SDK is installed. It never opens a connection: ``messages.create()``
records the call and answers from the request itself:

* with a forced tool (``tool_choice={"type": "tool", ...}``), a
  ``tool_use`` block whose ``input`` satisfies that tool's JSON schema
  (enums, minimum lengths and item counts respected);
* otherwise a short ``text`` block.

The client refuses any API key except :data:`TEST_DOUBLE_KEY`, so a real
key can't be used with it either. Tests that exercise AI routes set
``ANTHROPIC_API_KEY`` to that sentinel, which the no-spend key check
(``no_spend.refuse_real_provider_keys``) recognises as not a real key.
"""

from __future__ import annotations

import sys
import types
from dataclasses import dataclass, field
from typing import Any

TEST_DOUBLE_KEY = "numeria-test-double-not-a-real-key"


@dataclass
class _Block:
    type: str
    text: str | None = None
    name: str | None = None
    input: dict[str, Any] | None = None
    id: str = "toolu_fix_double"


@dataclass
class _Response:
    content: list[_Block]
    model: str = "fix-test-double"
    stop_reason: str = "end_turn"
    usage: dict[str, int] = field(default_factory=lambda: {"input_tokens": 0, "output_tokens": 0})


CALLS: list[dict[str, Any]] = []

#: Per-tool field values a test needs to be real Canon IDs (for example a
#: blueprint's ``primary_concept_id``): ``{tool_name: {field: value}}``.
OVERRIDES: dict[str, dict[str, Any]] = {}


def _resolve(schema: dict[str, Any], root: dict[str, Any]) -> dict[str, Any]:
    ref = schema.get("$ref")
    if isinstance(ref, str) and ref.startswith("#/"):
        node: Any = root
        for part in ref[2:].split("/"):
            node = node[part]
        return _resolve(node, root)
    for key in ("anyOf", "oneOf", "allOf"):
        options = schema.get(key)
        if options:
            usable = [o for o in options if o.get("type") != "null"] or options
            return _resolve(usable[0], root)
    return schema


def value_for(schema: dict[str, Any], root: dict[str, Any] | None = None, name: str = "value") -> Any:
    """A synthetic value that satisfies ``schema``."""

    root = root if root is not None else schema
    schema = _resolve(schema, root)
    if "enum" in schema and schema["enum"]:
        return schema["enum"][0]
    if "const" in schema:
        return schema["const"]
    kind = schema.get("type")
    if isinstance(kind, list):
        kind = next((k for k in kind if k != "null"), "string")
    if kind == "object" or "properties" in schema:
        props = schema.get("properties", {})
        required = schema.get("required", list(props))
        return {key: value_for(props[key], root, key) for key in required if key in props}
    if kind == "array":
        count = max(int(schema.get("minItems", 1)), 1)
        items = schema.get("items", {"type": "string"})
        return [value_for(items, root, f"{name}-{index + 1}") for index in range(count)]
    if kind == "integer":
        return int(schema.get("minimum", schema.get("exclusiveMinimum", 0) + 1 if "exclusiveMinimum" in schema else 1))
    if kind == "number":
        return float(schema.get("minimum", 1))
    if kind == "boolean":
        return False
    text = f"FIX synthetic {name.replace('_', ' ')} from the AI test double."
    minimum = int(schema.get("minLength", 0))
    if len(text) < minimum:
        text = (text + " ") * (minimum // len(text) + 1)
    maximum = schema.get("maxLength")
    return text[: int(maximum)] if maximum else text


class _Messages:
    def __init__(self, client: "Anthropic") -> None:
        self._client = client

    def create(self, **kwargs: Any) -> _Response:
        CALLS.append(kwargs)
        choice = kwargs.get("tool_choice") or {}
        tools = {tool.get("name"): tool for tool in kwargs.get("tools") or []}
        if choice.get("type") == "tool" and choice.get("name") in tools:
            tool = tools[choice["name"]]
            schema = tool.get("input_schema", {})
            data = value_for(schema)
            if isinstance(data, dict):
                data.update(OVERRIDES.get(tool["name"], {}))
            return _Response(content=[_Block(type="tool_use", name=tool["name"], input=data)])
        return _Response(content=[_Block(type="text", text="FIX synthetic answer from the AI test double.")])


class Anthropic:
    """Accepts only :data:`TEST_DOUBLE_KEY`; never touches the network."""

    def __init__(self, api_key: str | None = None, **_: Any) -> None:
        if api_key != TEST_DOUBLE_KEY:
            raise RuntimeError("The AI test double only accepts the test-double key; refusing a real key.")
        self.messages = _Messages(self)


Client = Anthropic


class APIError(Exception):
    pass


def install() -> types.ModuleType:
    """Make ``import anthropic`` return this stand-in for the whole process."""

    module = types.ModuleType("anthropic")
    module.Anthropic = Anthropic
    module.Client = Client
    module.APIError = APIError
    module.__numeria_test_double__ = True
    module.__doc__ = __doc__
    sys.modules["anthropic"] = module
    return module


__all__ = ["CALLS", "OVERRIDES", "TEST_DOUBLE_KEY", "Anthropic", "install", "value_for"]
