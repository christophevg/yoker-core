"""The ``yoker`` command router.

Discovers :class:`~yoker.plugins.manifest.CommandSpec` entries from
installed packages' plugin manifests, merges them with the core's
built-in commands, and dispatches.

Design (DEC-21):

- **Namespaced by default.** A spec with ``namespace="cli"`` registers
  under ``yoker cli <name>``; a spec with an empty namespace coming from
  a package manifest is auto-namespaced from the dist name
  (``yoker-cli`` -> ``cli``). Explicit namespaces always win.
- ``version`` and ``help`` are built-in top-level commands.
- A bare ``yoker`` invocation runs the ``default=True`` command of the
  top level (set by the harness/router wiring, not by discovery).
- Unknown first-position arguments fall through to the legacy chat
  entry point (backward compatibility for 0.14.x — DEC-21's shortcut
  lifecycle); unknown *command names* produce a helpful message that
  lists what is available and which package provides missing known
  namespaces.

The router is intentionally small: argument *parsing* for manifest
commands arrives in 0.15.x via ``CommandSpec.config_class``; for now
handlers are zero-argument callables.
"""

from __future__ import annotations

import importlib
import sys
from dataclasses import dataclass, field
from typing import Any

from structlog import get_logger

from yoker.plugins.manifest import CommandSpec

#: ``namespace -> distribution name`` for first-party providers. Used
#: only to suggest install commands for *known but absent* namespaces
#: (DEC-21's graceful fallback). Unknown namespaces just fail normally.
KNOWN_PROVIDERS: dict[str, str] = {"cli": "yoker-cli"}

logger = get_logger(__name__)


@dataclass
class CommandRegistry:
  """The effective command tree, discovered at startup."""

  top_level: dict[str, CommandSpec] = field(default_factory=dict)
  groups: dict[str, dict[str, CommandSpec]] = field(default_factory=dict)
  group_defaults: dict[str, CommandSpec] = field(default_factory=dict)
  top_default: CommandSpec | None = None

  def register(self, spec: CommandSpec) -> None:
    if spec.namespace:
      group = self.groups.setdefault(spec.namespace, {})
      if spec.name in group:
        _warn_collision(spec, existing=group[spec.name])
        return
      group[spec.name] = spec
      if spec.default and spec.namespace not in self.group_defaults:
        self.group_defaults[spec.namespace] = spec
    else:
      if spec.name in self.top_level:
        _warn_collision(spec, existing=self.top_level[spec.name])
        return
      self.top_level[spec.name] = spec
      if spec.default and self.top_default is None:
        self.top_default = spec


def _warn_collision(spec: CommandSpec, *, existing: CommandSpec) -> None:
  logger.warning(
    "command_collision_ignored",
    command=spec.name,
    namespace=spec.namespace or "<top>",
    ignored_handler=getattr(spec.handler, "__module__", "?"),
    kept_handler=getattr(existing.handler, "__module__", "?"),
  )
  print(
    f"warning: duplicate command '{spec.name}'"
    f"{' in ' + spec.namespace if spec.namespace else ''} ignored"
    f" (provided by {getattr(spec.handler, '__module__', '?')})",
    file=sys.stderr,
  )


def _dist_to_namespace(dist_name: str) -> str:
  """``yoker-cli`` -> ``cli``; ``yoker-test`` -> ``test``."""
  return dist_name.removeprefix("yoker-")


def _iter_installed_specs() -> list[tuple[str, CommandSpec]]:
  """Yield ``(dist_name, spec)`` for every command in installed manifests.

  Mirrors :mod:`yoker.plugins.loader` discovery: a package qualifies
  when it exposes ``__YOKER_MANIFEST__``; import failures of unrelated
  packages never abort the scan — they are logged and skipped.
  """
  specs: list[tuple[str, CommandSpec]] = []
  for dist in _iter_yoker_packages():
    try:
      module = importlib.import_module(dist)
      manifest = getattr(module, "__YOKER_MANIFEST__", None)
      if manifest is None:
        continue
      for spec in getattr(manifest, "commands", []) or []:
        specs.append((dist, spec))
    except Exception as exc:  # noqa: BLE001 — a broken plugin must not kill the CLI
      logger.warning("command_discovery_failed", package=dist, error=str(exc))
  return specs


def _iter_yoker_packages() -> list[str]:
  """Names of installed packages that may carry a yoker manifest.

  Uses :mod:`importlib.metadata` package discovery: every installed
  distribution whose top-level import name starts with ``yoker`` (the
  ecosystem convention, incl. the flat plugin names) is a candidate.
  The core's own ``yoker`` package is included and simply reports no
  manifest commands.
  """
  import importlib.metadata as md

  names: set[str] = set()
  for dist_info in md.distributions():
    try:
      name = (dist_info.metadata["Name"] or "").lower()
    except (KeyError, TypeError):
      continue
    if not name or not (name == "yoker" or name.startswith("yoker-")):
      continue
    # Top-level import name: flat naming convention (yoker_assistant /
    # yoker_plugin_demo / yoker_cli …). Files listing keeps it robust
    # for dists whose import name differs from the dist name.
    top_level = {
      str(f).split("/")[0].removesuffix(".py")
      for f in (dist_info.files or [])
      if str(f).endswith(".py") or "/" in str(f)
    }
    for candidate in sorted(top_level):
      # Import-name conventions only: the core package itself, or flat
      # underscore names (yoker_assistant, yoker_plugin_demo). Hyphens
      # (dist-info dirs like `yoker_core-0.14.1.dist-info`) are not
      # import names and would fail to import.
      if (candidate == "yoker" or candidate.startswith("yoker_")) and "-" not in candidate:
        names.add(candidate)
  # The core always participates (it is the router's home). Flat
  # underscore names map directly to import names.
  names.add("yoker")
  return sorted(names)


def discover(registry: CommandRegistry) -> CommandRegistry:
  """Populate the registry from installed package manifests."""
  for dist, spec in _iter_installed_specs():
    if not spec.namespace:
      spec = CommandSpec(**{**spec.__dict__, "namespace": _dist_to_namespace(dist)})
    registry.register(spec)
  return registry


def _build_group_parser(group_name: str, commands: dict[str, CommandSpec]) -> Any:
  """Register ``yoker <group> <name>`` subcommands on a fresh subparser."""
  import argparse

  parser = argparse.ArgumentParser(prog=f"yoker {group_name}")
  sub = parser.add_subparsers(dest=f"{group_name}_command")
  for name, spec in sorted(commands.items()):
    sub.add_parser(name, help=spec.help or None)
  return parser


def route(argv: list[str], registry: CommandRegistry | None = None) -> None:
  """Route ``yoker [...]`` to the right handler.

  Called from :mod:`yoker.__main__` with the core's built-in registry;
  ``registry=None`` discovers everything (test/CLI convenience).
  """
  if registry is None:
    registry = discover(CommandRegistry())
  else:
    discover(registry)  # installed manifests merge into the wired registry

  rest = argv[1:]

  # Builtins first — they exist precisely to be stable surfaces (DEC-21).
  if rest and rest[0] == "version":
    from yoker import __version__

    print(__version__)
    return
  if rest and rest[0] == "help":
    _print_help(registry)
    return

  if not rest:
    if registry.top_default is not None:
      return _invoke(registry.top_default)
    return _legacy_fallthrough()

  first = rest[0]
  if first == "--help" or first == "-h":
    _print_help(registry)
    return

  if first in registry.top_level:
    return _invoke(registry.top_level[first], rest[1:])

  if first in registry.groups:
    commands = registry.groups[first]
    group_args = rest[1:]
    if not group_args:
      default = registry.group_defaults.get(first)
      if default is not None:
        return _invoke(default)
      return _group_help_or_hint(first, commands)
    name = group_args[0]
    if name in ("--help", "-h", "help"):
      return _group_help_or_hint(first, commands)
    if name in commands:
      return _invoke(commands[name], group_args[1:])
    return _group_help_or_hint(first, commands, unknown=name)

  # A known-but-absent namespace gets the provider hint, not a bare
  # unknown-command error (DEC-21 graceful fallback).
  if first in KNOWN_PROVIDERS:
    print(f"the '{first}' commands come from the '{KNOWN_PROVIDERS[first]}' package.", file=sys.stderr)
    print(f"install it with:  pip install {KNOWN_PROVIDERS[first]}", file=sys.stderr)
    raise SystemExit(2)

  # Not a builtin, not a registered command, not a known group.
  # Legacy fallthrough keeps 0.14.x shortcuts alive (DEC-21): anything
  # that looks like legacy option soup (--backend-…, --with pkg chat…)
  # goes to the chat entry point exactly as before the router existed.
  if first.startswith("-"):
    return _legacy_fallthrough()

  # A bare unknown word: nice error listing what exists.
  return _unknown_command(first, registry)


def _invoke(spec: CommandSpec, argv_rest: list[str] | None = None) -> None:
  """Run a spec's handler. Zero-argument callables in 0.14.x."""
  try:
    spec.handler()
  except TypeError as exc:
    # Handler signatures with args arrive with 0.15.x argument parsing;
    # until then a mismatching handler is a programming error.
    logger.error("command_handler_error", command=spec.name, error=str(exc))
    print(f"error: command '{spec.name}' failed: {exc}", file=sys.stderr)
    raise SystemExit(1) from exc


def _legacy_fallthrough() -> None:
  """Dispatch to the core's built-in chat entry point (0.14.x monolith).

  argv is already ``--with``-stripped by :mod:`yoker.__main__` before
  routing; the chat path re-parses ``sys.argv`` (Clevis), exactly as it
  did before the router existed.
  """
  from yoker.cli.chat import run_chat

  run_chat([])


def _print_help(registry: CommandRegistry) -> None:
  import yoker

  print(f"yoker {yoker.__version__} — command router\n")
  print("usage: yoker [COMMAND] [OPTIONS]\n")
  print("core commands:")
  print("  help              Show this help")
  print("  version           Print the installed yoker version")
  for name, spec in sorted(registry.top_level.items()):
    print(f"  {name:<17} {spec.help}")
  if registry.groups:
    print("\nprovider command groups (installed):")
    for group, commands in sorted(registry.groups.items()):
      names = ", ".join(sorted(commands)) or "-"
      hint = (
        f" [default: {registry.group_defaults[group].name}]"
        if group in registry.group_defaults
        else ""
      )
      print(f"  {group:<17} {names}{hint}")
  if KNOWN_PROVIDERS:
    missing = {ns: dist for ns, dist in KNOWN_PROVIDERS.items() if ns not in registry.groups}
    if missing:
      print("\nnot installed (add-ons):")
      for ns, dist in sorted(missing.items()):
        print(f"  {ns:<17} pip install {dist}")


def _group_help_or_hint(
  group: str, commands: dict[str, CommandSpec], *, unknown: str | None = None
) -> None:
  if commands:
    if unknown:
      print(f"error: unknown command '{unknown}' for 'yoker {group}'", file=sys.stderr)
      raise SystemExit(2)
    print(f"\navailable '{group}' commands: {', '.join(sorted(commands))}")
    for name, spec in sorted(commands.items()):
      print(f"  {name:<17} {spec.help}")
    return
  dist = KNOWN_PROVIDERS.get(group)
  if dist:
    print(f"the '{group}' commands come from the '{dist}' package.", file=sys.stderr)
    print(f"install it with:  pip install {dist}", file=sys.stderr)
  else:
    print(f"no commands are registered under 'yoker {group}'.", file=sys.stderr)
  if unknown:
    raise SystemExit(2)


def _unknown_command(name: str, registry: CommandRegistry) -> None:
  print(f"error: unknown command: {name}", file=sys.stderr)
  _print_help(registry)
  raise SystemExit(2)
