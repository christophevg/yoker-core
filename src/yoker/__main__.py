"""Entry point for running Yoker as a module.

The ``yoker`` console script and ``python -m yoker`` both land here.
Since 0.14.1 this module is a thin shim over :mod:`yoker.cli.router`
(DEC-21): the router discovers command providers and dispatches, while
this module wires the core's built-in commands (the pre-extraction
monolith handlers) into the router.

Dispatch table (0.14.x, pre-extraction monolith):

  bare / chat / run / loop    → legacy handlers in :mod:`yoker.cli`
  inspect / init / config /
  container                   → legacy handlers in :mod:`yoker.cli`
  version / help              → router builtins
  ``<namespace> <command>``   → discovered manifest commands

Legacy option soup (e.g. ``yoker --backend-ollama-model m`` with no
subcommand) falls through to the chat entry, as before.
"""

import sys

from yoker.cli.chat import run_chat
from yoker.cli.config_cmd import run_config_cmd
from yoker.cli.container import run_container
from yoker.cli.init import run_init
from yoker.cli.inspect import run_inspect
from yoker.cli.loop import run_loop
from yoker.cli.router import CommandRegistry, route
from yoker.cli.run import run_run
from yoker.cli.shared import abort
from yoker.plugins.manifest import CommandSpec


def main() -> None:  # noqa: C901 — 0.14.x monolith wiring; extraction comes at W3
  """Run Yoker through the command router.

  ``--with`` plugin args are extracted from ``sys.argv`` once, up front
  (Clevis cannot parse them), and closed over by the chat/run/loop
  handlers; the cleaned argv routes on.
  """
  plugin_packages, sys.argv = _parse_plugin_args()

  registry = CommandRegistry()
  # Core built-ins (the 0.14.x monolith command set). chat is the bare
  # `yoker` default — the DEC-21 shortcut stands until 0.15.0.
  registry.register(
    CommandSpec(
      name="chat",
      handler=lambda: run_chat(plugin_packages),
      help="Start the interactive REPL (default)",
      default=True,
    )
  )
  registry.register(
    CommandSpec(
      name="run",
      handler=lambda: run_run(plugin_packages),
      help="Run an agentic package non-interactively",
    )
  )
  registry.register(
    CommandSpec(
      name="loop",
      handler=lambda: run_loop(plugin_packages),
      help="Run an agentic package at intervals",
    )
  )
  registry.register(
    CommandSpec(name="inspect", handler=run_inspect, help="Dump a report about a source")
  )
  registry.register(
    CommandSpec(name="init", handler=run_init, help="Generate a default configuration file")
  )
  registry.register(
    CommandSpec(name="config", handler=run_config_cmd, help="Display the effective configuration")
  )
  registry.register(
    CommandSpec(
      name="container",
      handler=run_container,
      help="Generate container setup for a package",
    )
  )

  route(sys.argv, registry)


def _parse_plugin_args(argv: list[str] | None = None) -> tuple[list[str], list[str]]:
  """Extract --with plugin arguments before standard parsing."""
  plugin_packages: list[str] = []
  args_to_remove: list[int] = []
  i = 1
  if argv is None:
    argv = sys.argv
  while i < len(argv):
    arg = argv[i]
    if arg == "--with":
      if i + 1 < len(argv):
        plugin_packages.append(argv[i + 1])
        args_to_remove.extend([i, i + 1])
        i += 2
      else:
        abort("Error: --with requires a package name\n", 1)
    else:
      i += 1

  cleaned = list(argv)
  for idx in sorted(args_to_remove, reverse=True):
    cleaned.pop(idx)

  return plugin_packages, cleaned


if __name__ == "__main__":
  main()
