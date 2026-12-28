"""Shared async command runner for CLI-backed built-in tools.

The four built-in tools that shell out (``git``, ``gh`` via the github tool,
``make``, ``osascript`` via notify) previously each hand-rolled the same
subprocess pattern, with drift between the copies (process-group kill, grace
reaping, decoding, timeout handling). This module is the single
best-of-breed base: **its job is execution policy**; each tool keeps the
parts that are genuinely its own — composing the argv and interpreting the
result.

Policy implemented here (best-of-breed across the existing copies, upgraded
where they were weaker):

- argv-list execution only — never a shell.
- Always-on timeout (notify previously had none and could hang forever).
- On timeout the child is killed platform-aware: on POSIX (with
  ``kill_group=True``) the whole process group — the child was spawned with
  ``start_new_session=True``, so the group contains the command and its
  descendants, never this process's own group; on win32 (or
  ``kill_group=False``) the child process itself.
- After the kill, a ``grace_seconds`` window reaps partial output instead of
  losing it (git's current ``proc.kill()`` path loses the output entirely).
- Output decoded ``utf-8`` with ``errors="replace"`` (notify used a bare
  ``decode()`` and could crash on non-UTF-8 tool output).
- Typed outcomes: :class:`CommandTimeout` (partial output preserved) and
  :class:`CommandNotFound`; every other spawn error propagates so each tool
  keeps its own error phrasing.
- ``exec_fn`` injection: the process-creation seam for tests, so runner tests
  deterministically verify the policy without monkeypatching asyncio.
"""

import asyncio
import os
import signal
import sys
from collections.abc import Awaitable, Callable, Mapping
from typing import Any, Protocol

from structlog import get_logger

logger = get_logger(__name__)

DEFAULT_TIMEOUT_SECONDS: float = 30.0
DEFAULT_GRACE_SECONDS: float = 5.0


# Platform-aware kill support: ``os.killpg``/``signal.SIGKILL`` do not exist
# on Windows (an unguarded reference would raise AttributeError at import
# time — this repo runs a Windows CI leg). Look them up defensively; on
# win32 the runner kills the child process directly instead.
_POSIX_KILLPG: Callable[[int, Any], None] | None = getattr(os, "killpg", None)
_KILL_SIGNAL: Any = getattr(signal, "SIGKILL", None)


class CommandNotFound(Exception):
  """The requested executable does not exist (``FileNotFoundError`` from spawn)."""


class CommandTimeout(Exception):
  """The command exceeded its timeout and was killed.

  Any output the child produced before the kill is preserved on ``stdout``
  / ``stderr`` (collected during the grace window).
  """

  def __init__(self, message: str, *, stdout: str = "", stderr: str = "") -> None:
    super().__init__(message)
    self.stdout = stdout
    self.stderr = stderr


class CommandProcess(Protocol):
  """Minimum process surface the runner consumes (asyncio subprocess shape)."""

  pid: int
  returncode: int | None

  async def communicate(self) -> tuple[bytes, bytes]: ...

  def kill(self) -> None: ...


ExecFn = Callable[..., Awaitable[CommandProcess]]


async def run_command(
  argv: list[str],
  *,
  cwd: str | os.PathLike[str] | None = None,
  env: Mapping[str, str] | None = None,
  timeout_seconds: float = DEFAULT_TIMEOUT_SECONDS,
  grace_seconds: float = DEFAULT_GRACE_SECONDS,
  kill_group: bool = True,
  exec_fn: ExecFn | None = None,
) -> tuple[int, str, str]:
  """Run *argv* and return ``(returncode, stdout, stderr)``.

  Args:
    argv: Command and arguments — argv-style, never a shell. Must be
      non-empty.
    cwd: Working directory (``None`` inherits this process's cwd).
    env: Environment (``None`` inherits this process's environment).
    timeout_seconds: Always-on timeout; must be greater than 0.
    grace_seconds: Bounded window to collect partial output after the
      timeout kill.
    kill_group: On POSIX, spawn the child in its own process group and kill
      the whole group on timeout (children included). On win32 and with
      ``kill_group=False``, only the child is killed.
    exec_fn: Process-creation seam for tests (doubles are injected here).
      ``None`` uses :func:`asyncio.create_subprocess_exec`. The runner
      forwards ``cwd``, ``env``, ``stdout``/``stderr`` pipes and
      ``start_new_session`` (POSIX + ``kill_group`` only) to it.

  Returns:
    ``(returncode, stdout, stderr)`` — decoded ``utf-8`` with
    ``errors="replace"``; empty output becomes ``""``. A ``None`` return
    code is normalized to 0.

  Raises:
    ValueError: empty ``argv``.
    CommandNotFound: the executable does not exist.
    CommandTimeout: timed out and was killed — partial output is available
      on the exception's ``stdout`` / ``stderr`` attributes.
  """
  if not argv:
    raise ValueError("argv must not be empty")

  if exec_fn is not None:
    spawn: ExecFn = exec_fn
  else:
    spawn = asyncio.create_subprocess_exec  # type: ignore[assignment]
  spawn_kwargs: dict[str, Any] = {}
  if kill_group and sys.platform != "win32":
    # start_new_session is POSIX-only; on win32 the child is killed directly.
    spawn_kwargs["start_new_session"] = True

  try:
    proc = await spawn(
      *argv,
      cwd=str(cwd) if cwd is not None else None,
      env=dict(env) if env is not None else None,
      stdout=asyncio.subprocess.PIPE,
      stderr=asyncio.subprocess.PIPE,
      **spawn_kwargs,
    )
  except FileNotFoundError as exc:
    raise CommandNotFound(f"Executable not found: {argv[0]}") from exc

  try:
    stdout_b, stderr_b = await asyncio.wait_for(proc.communicate(), timeout=timeout_seconds)
  except TimeoutError:
    _terminate(proc, kill_group=kill_group)
    partial_stdout, partial_stderr = await _reap_partial(proc, grace_seconds)
    logger.warning(
      "command_runner_timeout",
      binary=argv[0],
      pid=proc.pid,
      timeout_seconds=timeout_seconds,
    )
    raise CommandTimeout(
      f"Command timed out after {timeout_seconds} seconds: {argv[0]}",
      stdout=partial_stdout,
      stderr=partial_stderr,
    ) from None

  return (
    proc.returncode if proc.returncode is not None else 0,
    _decode(stdout_b),
    _decode(stderr_b),
  )


def _terminate(proc: CommandProcess, *, kill_group: bool) -> None:
  """Kill a timed-out process (platform-aware, best-effort)."""
  try:
    if kill_group and _POSIX_KILLPG is not None and _KILL_SIGNAL is not None:
      try:
        _POSIX_KILLPG(proc.pid, _KILL_SIGNAL)
      except (ProcessLookupError, PermissionError, OSError):
        # Already gone since the timeout fired, or killpg refused — fall
        # back to killing the child itself.
        proc.kill()
    else:
      proc.kill()
  except (ProcessLookupError, PermissionError, OSError):
    logger.warning("command_runner_kill_failed", pid=proc.pid)


async def _reap_partial(proc: CommandProcess, grace_seconds: float) -> tuple[str, str]:
  """Collect output produced around the kill (best-effort, bounded)."""
  try:
    stdout_b, stderr_b = await asyncio.wait_for(proc.communicate(), timeout=grace_seconds)
  except TimeoutError:
    return "", ""
  return _decode(stdout_b), _decode(stderr_b)


def _decode(data: bytes | None) -> str:
  return data.decode("utf-8", errors="replace") if data else ""


__all__ = [
  "DEFAULT_GRACE_SECONDS",
  "DEFAULT_TIMEOUT_SECONDS",
  "CommandNotFound",
  "CommandProcess",
  "CommandTimeout",
  "ExecFn",
  "run_command",
]
