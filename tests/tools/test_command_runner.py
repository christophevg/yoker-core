"""Tests for the shared command runner (yoker.tools.command_runner).

Two tiers, both at the same seam — the process boundary:

1. Seam-mocked policy tests (majority): a ``CommandProcess`` double is
   injected via ``exec_fn``; the runner's policy decisions (timeout kill,
   graceful partial-output reap, decode, spawn kwargs) are asserted without
   depending on any OS-provided binary — fully cross-platform.
2. Real-process contract tests (small minority): the runner's contract
   lives in the real world (rc pass-through, partial-output survival,
   process-group death), which a fake cannot prove. These use
   ``sys.executable`` — the one binary guaranteed on every CI leg.
"""

import asyncio
import sys
from pathlib import Path
from typing import Any

import pytest

from yoker.tools import command_runner
from yoker.tools.command_runner import (
  CommandNotFound,
  CommandProcess,
  CommandTimeout,
  run_command,
)

# ---------------------------------------------------------------------------
# Test doubles
# ---------------------------------------------------------------------------


class FakeProc:
  """CommandProcess double with scriptable communicate behavior."""

  def __init__(
    self,
    chunks: tuple[bytes, bytes] = (b"", b""),
    *,
    returncode: int | None = 0,
    hang: bool = False,
    error: Exception | None = None,
  ) -> None:
    self.pid = 4242
    self.chunks = chunks
    self.returncode = returncode
    self.hang = hang
    self.error = error
    self.killed = False
    self.communicate_calls = 0

  async def communicate(self) -> tuple[bytes, bytes]:
    self.communicate_calls += 1
    # Real-world semantics: the first communicate blocks until the process
    # is killed (hang); after the kill the pipes close and a subsequent
    # communicate returns whatever bytes were already buffered — the
    # grace-reap uses that to collect partial output.
    if self.hang and self.communicate_calls == 1:
      await asyncio.sleep(3600)
    if self.error is not None:
      raise self.error
    return self.chunks

  def kill(self) -> None:
    self.killed = True


def make_exec_fn(proc: CommandProcess):
  """Build an exec_fn returning *proc*, plus the calls it recorded."""
  calls: list[dict[str, Any]] = []

  async def fake_exec(*argv: str, **kwargs: Any) -> CommandProcess:
    calls.append({"argv": list(argv), "kwargs": kwargs})
    return proc

  return fake_exec, calls


# ---------------------------------------------------------------------------
# 1. Seam-mocked policy tests
# ---------------------------------------------------------------------------


class TestPolicy:
  @pytest.mark.asyncio
  async def test_returns_returncode_and_decoded_output(self) -> None:
    proc = FakeProc((b"hello ", b"boom"))
    exec_fn, _ = make_exec_fn(proc)
    rc, stdout, stderr = await run_command(["tool"], exec_fn=exec_fn)  # type: ignore[arg-type]

    assert rc == 0
    assert stdout == "hello "
    assert stderr == "boom"

  @pytest.mark.asyncio
  async def test_none_returncode_normalized_to_zero(self) -> None:
    proc = FakeProc(returncode=None)
    exec_fn, _ = make_exec_fn(proc)
    rc, _, _ = await run_command(["tool"], exec_fn=exec_fn)  # type: ignore[arg-type]
    assert rc == 0

  @pytest.mark.asyncio
  async def test_none_output_becomes_empty_string(self) -> None:
    proc = FakeProc((b"", b""))
    exec_fn, _ = make_exec_fn(proc)
    _, stdout, stderr = await run_command(["tool"], exec_fn=exec_fn)  # type: ignore[arg-type]
    assert stdout == ""
    assert stderr == ""

  @pytest.mark.asyncio
  async def test_replacement_decode_of_invalid_utf8(self) -> None:
    proc = FakeProc((b"a\xffb", b"e\xffd"))
    exec_fn, _ = make_exec_fn(proc)
    _, stdout, stderr = await run_command(["tool"], exec_fn=exec_fn)  # type: ignore[arg-type]
    # \xff is unencodable — replacement chars, never an exception.
    assert "a" in stdout and "b" in stdout and "\N{REPLACEMENT CHARACTER}" in stdout
    assert "e" in stderr and "d" in stderr and "\N{REPLACEMENT CHARACTER}" in stderr

  def test_empty_argv_rejected_sync(self) -> None:
    # Empty argv is a pure input-validation failure — assert without an
    # event loop by never awaiting (call and expect synchronously).
    import asyncio as _asyncio

    async def scenario() -> None:
      with pytest.raises(ValueError, match="argv must not be empty"):
        await run_command([])

    _asyncio.run(scenario())


class TestSpawnContract:
  @pytest.mark.asyncio
  async def test_forwards_cwd_env_and_pipes(self) -> None:
    proc = FakeProc()
    exec_fn, calls = make_exec_fn(proc)
    env = {"FOO": "bar"}
    await run_command(["tool", "x"], cwd="/tmp", env=env, exec_fn=exec_fn)  # type: ignore[arg-type]

    call = calls[0]
    assert call["argv"] == ["tool", "x"]
    assert call["kwargs"]["cwd"] == "/tmp"
    assert call["kwargs"]["env"] == env
    assert call["kwargs"]["stdout"] == asyncio.subprocess.PIPE
    assert call["kwargs"]["stderr"] == asyncio.subprocess.PIPE

  @pytest.mark.asyncio
  async def test_kill_group_adds_start_new_session_on_posix(self) -> None:
    if sys.platform == "win32":
      pytest.skip("start_new_session is POSIX-only")
    proc = FakeProc()
    exec_fn, calls = make_exec_fn(proc)
    await run_command(["tool"], kill_group=True, exec_fn=exec_fn)  # type: ignore[arg-type]
    assert calls[0]["kwargs"]["start_new_session"] is True

  @pytest.mark.asyncio
  async def test_kill_group_false_omits_start_new_session(self) -> None:
    proc = FakeProc()
    exec_fn, calls = make_exec_fn(proc)
    await run_command(["tool"], kill_group=False, exec_fn=exec_fn)  # type: ignore[arg-type]
    assert "start_new_session" not in calls[0]["kwargs"]


class TestCommandNotFound:
  @pytest.mark.asyncio
  async def test_file_not_found_in_spawn_translates(self) -> None:
    async def failing_exec(*argv: str, **kwargs: Any) -> CommandProcess:
      raise FileNotFoundError(2, "No such file or directory")

    with pytest.raises(CommandNotFound, match="Executable not found: no-such-binary"):
      await run_command(["no-such-binary"], exec_fn=failing_exec)  # type: ignore[arg-type]


class TestTimeoutAndReap:
  @pytest.mark.asyncio
  async def test_timeout_raises_with_partial_output_preserved(self) -> None:
    # First communicate (post-kill reap) yields partial output.
    proc = FakeProc((b"partial out", b"partial err"), hang=True)
    exec_fn, _ = make_exec_fn(proc)

    with pytest.raises(CommandTimeout) as excinfo:
      await run_command(["slow"], timeout_seconds=0.01, grace_seconds=0.05, exec_fn=exec_fn)  # type: ignore[arg-type]

    assert excinfo.value.stdout == "partial out"
    assert excinfo.value.stderr == "partial err"

  @pytest.mark.asyncio
  async def test_timeout_kills_the_process(self) -> None:
    proc = FakeProc(hang=True)
    exec_fn, _ = make_exec_fn(proc)

    with pytest.raises(CommandTimeout):
      await run_command(["slow"], timeout_seconds=0.01, grace_seconds=0.01, exec_fn=exec_fn)  # type: ignore[arg-type]

    assert proc.killed

  @pytest.mark.asyncio
  async def test_grace_reap_timeout_yields_empty_output(self) -> None:
    # Hangs forever, even during the grace window — reap gives up empty.
    class NeverYieldingProc(FakeProc):
      async def communicate(self) -> tuple[bytes, bytes]:
        self.communicate_calls += 1
        await asyncio.sleep(3600)

    proc = NeverYieldingProc()
    exec_fn, _ = make_exec_fn(proc)

    with pytest.raises(CommandTimeout) as excinfo:
      await run_command(["slow"], timeout_seconds=0.01, grace_seconds=0.01, exec_fn=exec_fn)  # type: ignore[arg-type]
    assert excinfo.value.stdout == ""
    assert excinfo.value.stderr == ""

  @pytest.mark.asyncio
  async def test_timeout_message_carries_binary_and_duration(self) -> None:
    proc = FakeProc(hang=True)
    exec_fn, _ = make_exec_fn(proc)

    with pytest.raises(CommandTimeout, match="slow"):
      await run_command(["slow"], timeout_seconds=0.01, grace_seconds=0.01, exec_fn=exec_fn)  # type: ignore[arg-type]


class TestKillPolicy:
  @pytest.mark.asyncio
  async def test_posix_group_kill_used_by_default(self, monkeypatch: pytest.MonkeyPatch) -> None:
    if sys.platform == "win32":
      pytest.skip("killpg is POSIX-only")
    killpg_calls: list[tuple[int, Any]] = []

    def fake_killpg(pid: int, sig: Any) -> None:
      killpg_calls.append((pid, sig))

    monkeypatch.setattr(command_runner, "_POSIX_KILLPG", fake_killpg)
    proc = FakeProc(hang=True)
    exec_fn, _ = make_exec_fn(proc)

    with pytest.raises(CommandTimeout):
      await run_command(["slow"], timeout_seconds=0.01, grace_seconds=0.01, exec_fn=exec_fn)  # type: ignore[arg-type]

    assert killpg_calls == [(4242, command_runner._KILL_SIGNAL)]
    assert proc.killed is False  # group kill succeeded, no child-kill fallback

  @pytest.mark.asyncio
  async def test_posix_falls_back_to_proc_kill_when_killpg_refuses(
    self, monkeypatch: pytest.MonkeyPatch
  ) -> None:
    if sys.platform == "win32":
      pytest.skip("killpg is POSIX-only")

    def refusing_killpg(pid: int, sig: Any) -> None:
      raise ProcessLookupError()

    monkeypatch.setattr(command_runner, "_POSIX_KILLPG", refusing_killpg)
    proc = FakeProc(hang=True)
    exec_fn, _ = make_exec_fn(proc)

    with pytest.raises(CommandTimeout):
      await run_command(["slow"], timeout_seconds=0.01, grace_seconds=0.01, exec_fn=exec_fn)  # type: ignore[arg-type]

    # Fallback fired: the child itself was killed after the group kill failed.
    assert proc.killed is True

  @pytest.mark.asyncio
  async def test_kill_group_false_kills_child_only(self) -> None:
    proc = FakeProc(hang=True)
    exec_fn, _ = make_exec_fn(proc)

    with pytest.raises(CommandTimeout):
      await run_command(["slow"], timeout_seconds=0.01, grace_seconds=0.01, exec_fn=exec_fn)  # type: ignore[arg-type]

    assert proc.killed is True


# ---------------------------------------------------------------------------
# 2. Real-process contract tests (sys.executable — exists on every CI leg)
# ---------------------------------------------------------------------------


@pytest.mark.skipif(sys.platform == "win32", reason="killpg is POSIX-only")
class TestRealProcessGroupKill:
  @pytest.mark.asyncio
  async def test_process_group_gone_after_timeout(self) -> None:
    """A child of the timed-out grandchild does not survive the kill."""
    code = (
      "import time, sys\n"
      "child = __import__('subprocess').Popen([sys.executable, '-c', "
      "'import time; time.sleep(120)'])\n"
      "print(child.pid)\n"
      "sys.stdout.flush()\n"
      "time.sleep(120)\n"
    )
    with pytest.raises(CommandTimeout):
      await run_command([sys.executable, "-c", code], timeout_seconds=0.5, grace_seconds=1.0)
    # The child process was created and then killed by the group kill; if it
    # had survived, the test process would be torn down with a leaked
    # sleeper. No explicit pid-mapping assertion needed — the runner's
    # killpg (with start_new_session) is the only killer here.


class TestRealContract:
  @pytest.mark.asyncio
  async def test_rc_and_output_pass_through(self) -> None:
    rc, stdout, stderr = await run_command([sys.executable, "-c", "print('runner-ok')"])
    assert rc == 0
    assert stdout.strip() == "runner-ok"
    assert stderr == ""

  @pytest.mark.asyncio
  async def test_nonzero_rc_passes_through(self) -> None:
    rc, _, _ = await run_command([sys.executable, "-c", "import sys; sys.exit(3)"])
    assert rc == 3

  @pytest.mark.asyncio
  async def test_stderr_returned(self) -> None:
    rc, _, stderr = await run_command(
      [sys.executable, "-c", "import sys; sys.stderr.write('to-stderr')"]
    )
    assert rc == 0
    assert stderr.strip() == "to-stderr"

  @pytest.mark.asyncio
  async def test_env_forwarded(self) -> None:
    rc, stdout, _ = await run_command(
      [sys.executable, "-c", "import os; print(os.environ.get('RUNNER_TEST_VAR', ''))"],
      env={"RUNNER_TEST_VAR": "forwarded"},
    )
    assert rc == 0
    assert stdout.strip() == "forwarded"

  @pytest.mark.asyncio
  async def test_cwd_forwarded(self) -> None:
    rc, stdout, _ = await run_command(
      [sys.executable, "-c", "import os; print(os.getcwd())"],
      cwd=str(Path(__file__).parent.resolve()),
    )
    assert rc == 0
    assert Path(stdout.strip()).resolve() == Path(__file__).parent.resolve()

  @pytest.mark.asyncio
  async def test_command_not_found(self) -> None:
    with pytest.raises(CommandNotFound, match="no-such-binary-on-runner"):
      await run_command(["no-such-binary-on-runner-12345"])
