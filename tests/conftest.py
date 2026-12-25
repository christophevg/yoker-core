"""Pytest configuration and fixtures.

Environments are built exclusively by `make env-dev` (which installs this
project plus the demo-plugin workspace member) and by tox (`uv sync` per
leg). pytest itself installs nothing at runtime.
"""

import os

import pytest


def pytest_configure(config):
  """Configure environment variables for the test run."""
  # Set YOKER_ALLOW_CUSTOM_BASE_URL to allow custom base URLs during tests
  # This prevents TrustBoundaryError when tests run in batch mode
  os.environ["YOKER_ALLOW_CUSTOM_BASE_URL"] = "1"


def pytest_collection_modifyitems(config, items):
  """Fail fast with a clear message when the environment is incomplete.

  yoker-plugin-demo is a workspace member installed by `make env-dev` (and
  by tox's uv sync per leg). A bare `pytest` in a fresh clone without it
  aborts here, pointing at the documented setup step.
  """
  try:
    import yoker_plugin_demo  # noqa: F401
  except ModuleNotFoundError:
    raise pytest.UsageError(
      "yoker-plugin-demo is not installed. Run `make env-dev` first "
      "(tests require the demo plugin workspace member)."
    ) from None
