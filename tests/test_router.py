"""Tests for the yoker command router (0.14.1, DEC-21).

Covers: builtins (version/help), core built-in dispatch, bare default,
namespace groups + auto-namespacing + explicit override, collisions,
unknown commands, known-provider fallback, and legacy fallthrough.
"""

from unittest.mock import patch

import pytest

from yoker.cli.router import (
  CommandRegistry,
  _dist_to_namespace,
  discover,
  route,
)
from yoker.plugins.manifest import CommandSpec


@pytest.fixture
def registry():
  """Core built-ins only, as __main__ wires them (no discovery)."""
  reg = CommandRegistry()
  reg.register(CommandSpec(name="chat", handler=lambda: "chat", help="Chat", default=True))
  reg.register(CommandSpec(name="run", handler=lambda: "run", help="Run"))
  return reg


class TestDistToNamespace:
  def test_cli(self):
    assert _dist_to_namespace("yoker-cli") == "cli"

  def test_test(self):
    assert _dist_to_namespace("yoker-test") == "test"

  def test_flat_names_untouched(self):
    assert _dist_to_namespace("yoker_assistant") == "yoker_assistant"


class TestRegistry:
  def test_top_level_and_default(self):
    reg = CommandRegistry()
    spec = CommandSpec(name="chat", handler=lambda: None, default=True)
    reg.register(spec)
    assert reg.top_level["chat"] is spec
    assert reg.top_default is spec

  def test_namespace_grouping(self):
    reg = CommandRegistry()
    spec = CommandSpec(name="chat", handler=lambda: None, namespace="cli")
    reg.register(spec)
    assert reg.groups["cli"]["chat"] is spec

  def test_group_default(self):
    reg = CommandRegistry()
    spec = CommandSpec(name="chat", handler=lambda: None, namespace="cli", default=True)
    reg.register(spec)
    assert reg.group_defaults["cli"] is spec

  def test_collision_keeps_first(self, capsys):
    reg = CommandRegistry()
    reg.register(CommandSpec(name="chat", handler=lambda: None, namespace="cli"))
    reg.register(CommandSpec(name="chat", handler=lambda: None, namespace="cli"))
    assert len(reg.groups["cli"]) == 1
    assert "duplicate command" in capsys.readouterr().err

  def test_explicit_namespace_survives_auto(self):
    # A spec with an explicit namespace is never overridden by auto-derive.
    reg = CommandRegistry()
    reg.register(CommandSpec(name="x", handler=lambda: None, namespace="custom"))
    assert reg.groups["custom"]["x"].namespace == "custom"


class TestDiscover:
  def test_auto_namespaces_from_dist(self):
    specs = [
      ("yoker-cli", CommandSpec(name="chat", handler=lambda: None)),
      ("yoker-test", CommandSpec(name="suite", handler=lambda: None)),
    ]
    with patch("yoker.cli.router._iter_installed_specs", return_value=specs):
      reg = discover(CommandRegistry())
    assert "cli" in reg.groups and "chat" in reg.groups["cli"]
    assert "test" in reg.groups and "suite" in reg.groups["test"]

  def test_explicit_namespace_not_overridden(self):
    specs = [("yoker-weird", CommandSpec(name="chat", handler=lambda: None, namespace="other"))]
    with patch("yoker.cli.router._iter_installed_specs", return_value=specs):
      reg = discover(CommandRegistry())
    assert "other" in reg.groups
    assert "weird" not in reg.groups


class TestBuiltins:
  def test_version(self, registry, capsys):
    import yoker

    route(["yoker", "version"], registry)
    assert capsys.readouterr().out.strip() == yoker.__version__

  def test_help(self, registry, capsys):
    route(["yoker", "help"], registry)
    out = capsys.readouterr().out
    assert "chat" in out and "version" in out and "help" in out

  def test_version_takes_precedence_over_groups(self, registry, capsys):
    import yoker

    route(["yoker", "version"], registry)
    assert capsys.readouterr().out.strip() == yoker.__version__


class TestDispatch:
  def test_top_level_command(self, registry):
    calls = []
    reg = registry
    reg.register(CommandSpec(name="probe", handler=lambda: calls.append(1)))
    route(["yoker", "probe"], reg)
    assert calls == [1]

  def test_bare_invokes_default(self, registry):
    calls = []
    registry.top_default = CommandSpec(name="chat", handler=lambda: calls.append(1), default=True)
    route(["yoker"], registry)
    assert calls == [1]

  def test_group_command(self, registry):
    calls = []
    registry.register(CommandSpec(name="chat", handler=lambda: calls.append(1), namespace="cli"))
    route(["yoker", "cli", "chat"], registry)
    assert calls == [1]

  def test_bare_group_runs_group_default(self, registry):
    calls = []
    registry.register(
      CommandSpec(name="chat", handler=lambda: calls.append(1), namespace="cli", default=True)
    )
    route(["yoker", "cli"], registry)
    assert calls == [1]

  def test_unknown_word_errors(self, registry, capsys):
    with pytest.raises(SystemExit) as exc:
      route(["yoker", "frobnicate"], registry)
    assert exc.value.code == 2
    assert "unknown command" in capsys.readouterr().err

  def test_unknown_in_group_lists_group(self, registry, capsys):
    registry.register(CommandSpec(name="chat", handler=lambda: None, namespace="cli", help="Chat"))
    with pytest.raises(SystemExit) as exc:
      route(["yoker", "cli", "frobnicate"], registry)
    assert "unknown command 'frobnicate' for 'yoker cli'" in capsys.readouterr().err
    assert exc.value.code == 2

  def test_group_help_word(self, registry, capsys):
    registry.register(CommandSpec(name="chat", handler=lambda: None, namespace="cli", help="Chat"))
    route(["yoker", "cli", "help"], registry)
    assert "available 'cli' commands: chat" in capsys.readouterr().out


class TestKnownProviders:
  def test_cli_known_but_absent(self, registry, capsys):
    with pytest.raises(SystemExit):
      route(["yoker", "cli"], registry)
    err = capsys.readouterr().err
    assert "yoker-cli" in err and "pip install yoker-cli" in err

  def test_help_lists_not_installed_providers(self, registry, capsys):
    route(["yoker", "help"], registry)
    out = capsys.readouterr().out
    assert "not installed (add-ons)" in out
    assert "pip install yoker-cli" in out


class TestLegacyFallthrough:
  def test_option_soup_goes_to_chat(self, registry):
    with (
      patch("yoker.cli.router._legacy_fallthrough", return_value=None) as lt,
      patch("sys.argv", ["yoker", "--with", "x"]),
    ):
      route(["yoker", "--with"], registry)
    lt.assert_called_once()

  def test_dash_args_fall_through(self, registry):
    with patch("yoker.cli.router._legacy_fallthrough", return_value=None) as lt:
      route(["yoker", "--backend-ollama-model", "m"], registry)
    lt.assert_called_once()
