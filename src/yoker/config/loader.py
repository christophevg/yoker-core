"""Subcommand config loading for yoker's command modules.

Centralizes the Clevis-based loader and the dev/test security bypass used by
every command module in :mod:`yoker.commands`.
"""

from __future__ import annotations

import os
import sys
from typing import TYPE_CHECKING, Any, TypeVar

from clevis import SecurityAction, SecurityConfig, get_config

if TYPE_CHECKING:
  from yoker.config import Config

T = TypeVar("T")


def get_security_config() -> SecurityConfig | None:
  """Build a SecurityConfig with dev/test bypass when appropriate.

  Mirrors the logic in :func:`yoker.config.get_yoker_config`: relax file/directory
  permission checks (log instead of reject) when ``YOKER_DEV_MODE=1`` is set or
  when running under pytest (``PYTEST_CURRENT_TEST`` present).
  """
  if os.environ.get("YOKER_DEV_MODE") == "1" or os.environ.get("PYTEST_CURRENT_TEST"):
    return SecurityConfig(
      file_permissions=SecurityAction.LOG,
      directory_permissions=SecurityAction.LOG,
    )
  return None


def load_subcommand_config(
  config_class: type[T],
  overrides: dict[str, Any] | None = None,
) -> T:
  """Load a subcommand config class via Clevis with yoker's security policy.

  Each command's ``main()`` calls this with its own ``@configclass`` config
  class. Clevis parses the command's CLI args and merges TOML layers
  (user → project → subcommand section extraction → CLI → overrides) into
  the returned instance. The class is bootstrap-augmented with plugin config
  fields first (TODO 7.2) — the demo plugin's TOML table parses into a typed
  instance through this loader as well.

  The bootstrap import is deferred into the call body: importing it at module
  load creates a circular import (plugin_bootstrap imports the classes it
  augments from the partially-initialized ``yoker.config`` package, because
  ``config/__init__`` imports this loader at its line ~77 while the classes
  only appear near its line ~1240).

  Args:
    config_class: A ``@configclass`` command config class.
    overrides: Program-provided config overrides (clevis C5) applied above
      TOML sections and below CLI args.
  """
  from yoker.config.plugin_bootstrap import augmented_config_class

  return get_config(
    augmented_config_class(config_class),  # ty: ignore[invalid-argument-type]
    name="yoker",
    cli=True,
    security=get_security_config(),
    overrides=overrides,
  )


def check_enabled(config: Config) -> None:
  """Abort when plugins are not globally enabled (non-dev mode).

  Moved from ``yoker.cli.shared`` (DEC-22: the cli tree is gone); the enabled
  gate is config-layer responsibility. Bypasses: ``YOKER_DEV_MODE=1`` or
  running under pytest (``PYTEST_CURRENT_TEST`` present).
  """
  if os.environ.get("YOKER_DEV_MODE") == "1" or os.environ.get("PYTEST_CURRENT_TEST"):
    return
  if not getattr(config, "enabled", False):
    sys.stderr.write(
      "Error: plugins are disabled. Enable them in your config:\n\n"
      "  [plugins]\n"
      "  enabled = true\n\n"
    )
    raise SystemExit(1)


__all__ = ["get_security_config", "check_enabled", "load_subcommand_config"]
