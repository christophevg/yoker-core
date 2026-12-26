"""Tests for yoker.__main__ (0.14.1 router wiring, DEC-21).

0.14.1 replaces the Clevis ``get_cmd`` dispatch with the command router
(:mod:`yoker.cli.router`). These tests verify the 0.14.x wiring: core
built-ins dispatch (with ``--with`` reaching run/loop), router builtins,
and unknown-command handling.
"""

from unittest.mock import patch

import pytest

from yoker.__main__ import _parse_plugin_args, main


class TestMainDispatch:
  """``main()`` dispatches core built-ins via the router."""

  def test_main_routes_to_chat(self):
    with (
      patch("yoker.__main__._parse_plugin_args", return_value=([], ["yoker", "chat"])),
      patch("yoker.__main__.run_chat") as m_chat,
      patch("sys.argv", ["yoker", "chat"]),
    ):
      main()
    m_chat.assert_called_once()

  def test_main_routes_to_run(self):
    with (
      patch("yoker.__main__._parse_plugin_args", return_value=([], ["yoker", "run"])),
      patch("yoker.__main__.run_run") as m_run,
      patch("sys.argv", ["yoker", "run"]),
    ):
      main()
    m_run.assert_called_once()

  def test_main_routes_to_loop(self):
    with (
      patch(
        "yoker.__main__._parse_plugin_args", return_value=([], ["yoker", "loop"])
      ),
      patch("yoker.__main__.run_loop") as m_loop,
      patch("sys.argv", ["yoker", "loop"]),
    ):
      main()
    m_loop.assert_called_once()

  def test_main_routes_to_inspect(self):
    with (
      patch("yoker.__main__._parse_plugin_args", return_value=([], ["yoker", "inspect"])),
      patch("yoker.__main__.run_inspect") as m_inspect,
      patch("sys.argv", ["yoker", "inspect"]),
    ):
      main()
    m_inspect.assert_called_once()

  def test_main_routes_to_init(self):
    with (
      patch("yoker.__main__._parse_plugin_args", return_value=([], ["yoker", "init"])),
      patch("yoker.__main__.run_init") as m_init,
      patch("sys.argv", ["yoker", "init"]),
    ):
      main()
    m_init.assert_called_once()

  def test_main_routes_to_config(self):
    with (
      patch("yoker.__main__._parse_plugin_args", return_value=([], ["yoker", "config"])),
      patch("yoker.__main__.run_config_cmd") as m_config,
      patch("sys.argv", ["yoker", "config"]),
    ):
      main()
    m_config.assert_called_once()

  def test_main_routes_to_container(self):
    with (
      patch("yoker.__main__._parse_plugin_args", return_value=([], ["yoker", "container"])),
      patch("yoker.__main__.run_container") as m_container,
      patch("sys.argv", ["yoker", "container"]),
    ):
      main()
    m_container.assert_called_once()

  def test_main_passes_plugin_packages_to_run(self):
    """--with is stripped once, up front; run() receives the packages."""
    with (
      patch("yoker.__main__._parse_plugin_args", return_value=(["pkg"], ["yoker", "run"])),
      patch("yoker.__main__.run_run") as m_run,
      patch("sys.argv", ["yoker", "--with", "pkg", "run"]),
    ):
      main()
    m_run.assert_called_once_with(["pkg"])

  def test_main_passes_plugin_packages_to_chat(self):
    with (
      patch("yoker.__main__._parse_plugin_args", return_value=(["pkg"], ["yoker", "chat"])),
      patch("yoker.__main__.run_chat") as m_chat,
      patch("sys.argv", ["yoker", "--with", "pkg", "chat"]),
    ):
      main()
    m_chat.assert_called_once()

  def test_main_unknown_cmd_is_routed_safely(self, capsys):
    """Unknown commands produce a router error, not a crash."""
    with patch("sys.argv", ["yoker", "bogus"]):
      with pytest.raises(SystemExit):
        main()
    assert "unknown command" in capsys.readouterr().err


class TestRouterBuiltins:
  def test_bare_yoker_runs_chat_default(self):
    with (
      patch("yoker.__main__.run_chat") as m_chat,
      patch("sys.argv", ["yoker"]),
    ):
      main()
    m_chat.assert_called_once()

  def test_version_prints_version(self, capsys):
    import yoker

    with patch("sys.argv", ["yoker", "version"]):
      main()
    assert capsys.readouterr().out.strip() == yoker.__version__

  def test_help_lists_commands(self, capsys):
    with patch("sys.argv", ["yoker", "help"]):
      main()
    out = capsys.readouterr().out
    for name in ("chat", "run", "loop", "inspect", "init", "config", "container"):
      assert name in out


class TestWithExtraction:
  """--with parsing behavior is intact."""

  def test_with_extraction_basic(self):
    plugins, cleaned = _parse_plugin_args(["yoker", "--with", "pkg", "chat"])
    assert plugins == ["pkg"]
    assert cleaned == ["yoker", "chat"]

  def test_with_extraction_multiple(self):
    plugins, cleaned = _parse_plugin_args(
      ["yoker", "--with", "a", "--with", "b", "run"]
    )
    assert plugins == ["a", "b"]
    assert cleaned == ["yoker", "run"]

  def test_with_requires_value(self, capsys):
    with pytest.raises(SystemExit):
      _parse_plugin_args(["yoker", "--with"])
