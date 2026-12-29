"""Shared fixtures for the tool test suite.

``mock_run_command`` patches a tool module's ``run_command`` import so
tests can assert on the argv a tool composes instead of running the real
executable — the pattern ``test_git.py`` already used via
``mocker.patch("yoker.builtin.git.run_command", ...)``.

Usage:

  run = mock_run_command(mocker, stdout="M src/main.py")
  ...
  result = await spec.execute(operation="status", path=..., ctx=ctx)
  argv = run.call_args.args[0]

Plain (non-fixture) helpers shared across these test modules live in
``tests/tools/helpers.py`` (``make_spec`` / ``make_ctx`` /
``write_makefile``); modules keep ``functools.partial`` aliases bound to
their own tool so call sites read as before.
"""

from typing import Any

import pytest
from pytest_mock import MockerFixture


@pytest.fixture
def mock_run_command(mocker: MockerFixture) -> Any:
  """Patch a tool module's ``run_command``; return the mock for assertions.

  Args:
    mocker: pytest-mock fixture.
    target: dotted module path whose ``run_command`` import is patched.
      Defaults to the git tool. Pass a different target for other
      CLI-backed tools (github, make, ...).
    returncode: return code the mocked runner reports.
    stdout: stdout the mocked runner reports.
    stderr: stderr the mocked runner reports.
  """

  def _patch(
    target: str = "yoker.builtin.git", *, returncode: int = 0, stdout: str = "", stderr: str = ""
  ) -> Any:
    return mocker.patch(
      f"{target}.run_command",
      new=mocker.AsyncMock(return_value=(returncode, stdout, stderr)),
    )

  return _patch
