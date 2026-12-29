"""Tests enforcing the builtin-tool annotation standard.

Cleanup finding: the builtin `notify`, `search`, `sleep`, and `webfetch`
tools declared plain ``str`` parameters without ``Annotated[..., Text()]``
markers. Consequences:

  - every yoker session logged a ``tool_parameter_missing_yoker_type``
    warning per un-annotated string parameter at registration time,
  - those parameters reached the model with NO schema description (the
    parameter guidance lived only in docstrings, which the model never
    sees).

These tests pin the convention for ALL builtin tools: every ``str``
parameter of every builtin tool carries a Text-family marker. A new
builtin string parameter without one fails here before it can warn in
the wild.
"""

import inspect
from collections.abc import Callable
from typing import Annotated, get_args, get_origin

import pytest

from yoker.builtin import __YOKER_MANIFEST__
from yoker.tools.annotations import Text
from yoker.tools.schema import build_tool_spec


def _builtin_tools() -> list[Callable[..., object]]:
  """Return the callable tools declared in the builtin manifest."""
  return [tool for tool in __YOKER_MANIFEST__.tools if callable(tool)]


def _unannotated_string_params(tool: Callable[..., object]) -> list[str]:
  """Return the ``str`` parameters of ``tool`` lacking a Text-family marker."""
  unannotated: list[str] = []
  for param_name, param in inspect.signature(tool).parameters.items():
    if param_name == "ctx":  # harness-injected ToolContext — exempt
      continue
    annotation = param.annotation
    if get_origin(annotation) is Annotated:
      base, *metadata = get_args(annotation)
      if any(isinstance(meta, Text) for meta in metadata):
        continue
      unannotated.append(param_name)
    elif base_is_str(annotation):
      unannotated.append(param_name)
  return unannotated


def base_is_str(annotation: object) -> bool:
  """True for exactly ``str`` (optional-union strings are flagged too)."""
  if annotation is str:
    return True
  origin = get_origin(annotation)
  if origin is not None and annotation.__class__ is not Annotated:
    args = [a for a in get_args(annotation) if a is not type(None)]
    return len(args) == 1 and args[0] is str
  return False


class TestBuiltinAnnotationStandard:
  """Every builtin str parameter carries a Text-family annotation."""

  @pytest.mark.parametrize("tool", _builtin_tools(), ids=lambda t: t.__name__)
  def test_all_string_params_annotated(self, tool: Callable[..., object]) -> None:
    unannotated = _unannotated_string_params(tool)
    assert not unannotated, (
      f"{tool.__name__}: str parameters without Text-family annotation: "
      f"{unannotated} — add Annotated[str, Text(description)] (schema.py "
      "warns tool_parameter_missing_yoker_type and the model gets no "
      "parameter description)."
    )

  def test_manifest_tools_build_specs(self) -> None:
    """Every manifest tool builds a ToolSpec with the expected schema name."""
    for tool in _builtin_tools():
      spec = build_tool_spec(tool, namespace="yoker")
      assert spec.simple_name == tool.__name__
      assert spec.schema["function"]["name"] == f"yoker__{tool.__name__}"
