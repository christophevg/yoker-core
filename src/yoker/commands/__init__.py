"""Yoker's built-in command surface.

Each module here is a single-command namespace on the ``yoker`` entry surface:
registered in ``pyproject.toml`` under ``[project.entry-points."yoker.commands"]``
(installation IS registration — DEC-22) and exposing a ``main()`` entered
post-pop, i.e. with the command token ALREADY consumed by the umbrella
(``yoker inspect ...`` pops ``inspect`` before calling ``inspect.main()``).

The config classes are therefore bare ``@configclass`` registrations (no
``cmd=``): nothing registers a subcommand anywhere, nothing touches argv
token logic — the loader reads root-level TOML plus token-less CLI args.
"""

from __future__ import annotations

import sys


def abort(msg: str, code: int) -> None:
  """Write ``msg`` to stderr and exit with ``code``.

  Shared by all built-in command handlers for consistent error-exit behaviour.
  """
  sys.stderr.write(msg)
  sys.exit(code)


__all__ = ["abort"]
