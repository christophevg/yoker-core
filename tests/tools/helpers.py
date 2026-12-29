"""Shared helpers for the tool test suite (issue #1 P3 consolidation).

``make_spec`` centralizes ToolRegistry construction + registration;
``make_ctx`` builds the uniform built-in-tool ToolContext
(``config.tools.<attr>`` + ``config.tools_shared`` + no backends);
``write_makefile`` is the shared Makefile scratch-file writer.

Per-file copies that lived in ``tests/tools/*.py`` were consolidated onto
these factories. Modules keep thin ``functools.partial`` aliases bound to
their tool/attribute so existing call sites stay stable.
"""

from __future__ import annotations

from pathlib import Path
from typing import Any

from yoker.builtin import make_skill_tool
from yoker.config import Config
from yoker.tools import ToolRegistry
from yoker.tools.context import ToolContext


def make_spec(tool: Any, name: str | None = None) -> Any:
  """Register *tool* in a fresh ToolRegistry and return its spec.

  Pass ``name`` to register under an explicit tool name (mirrors
  ``registry.register(tool, name=...)``); omit it for the registry's
  auto-name path (``registry.register(tool)``).
  """
  registry = ToolRegistry()
  if name is None:
    return registry.register(tool)
  return registry.register(tool, name=name)


def make_ctx(tool_attr: str = "update", config: Config | None = None) -> ToolContext:
  """Build the uniform built-in-tool ToolContext for ``config.tools.<tool_attr>``.

  Default ``tool_attr="update"`` mirrors the old ``make_ctx()`` no-arg
  contract in test_result_diff.py; ``tools.<tool_attr>`` + shared config
  + no backends.
  """
  if config is None:
    config = Config()
  return ToolContext(
    config=getattr(config.tools, tool_attr),
    shared=config.tools_shared,
    backends={},
  )


def write_makefile(dir_path: Path, body: str) -> None:
  """Write a Makefile with *body* into *dir_path*."""
  (dir_path / "Makefile").write_text(body)


def make_skill_spec(skill_registry) -> Any:
  """Register the skill tool built from *skill_registry*; return its spec.

  Shared by the skill-tool test modules — ``make_spec`` is not usable
  here because its bound-factory + positional-name contract does not
  match ``_skill_spec(skill_registry)``'s argument-taking call shape.
  """
  registry = ToolRegistry()
  return registry.register(make_skill_tool(skill_registry))
