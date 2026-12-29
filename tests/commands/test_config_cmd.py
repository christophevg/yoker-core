"""Tests for the ``yoker config`` command handler (rehomed per DEC-22)."""

from __future__ import annotations

import json
from unittest.mock import patch

from yoker.commands.config_cmd import (
  ConfigCmdConfig,
  _dataclass_to_dict,
  _mask_value,
  main,
)
from yoker.config import Config


def _make_config_cmd(**kwargs) -> ConfigCmdConfig:
  """Build a ConfigCmdConfig with defaults, overriding given kwargs."""
  defaults = {"json": False, "show_path": False, "reveal": False}
  defaults.update(kwargs)
  return ConfigCmdConfig(**defaults)


class TestMaskValue:
  """Test API key masking for display."""

  def test_short_key_fully_masked(self):
    assert _mask_value("abc") == "***"

  def test_long_key_shows_last_four(self):
    assert _mask_value("sk-abcdef1234") == "***...1234"

  def test_empty_string_masked(self):
    assert _mask_value("") == "***"


class TestDataclassToDict:
  """Test JSON serialization helper."""

  def test_simple_config_converts(self):
    """A default Config converts to a dict without errors."""
    config = Config()
    result = _dataclass_to_dict(config)
    assert isinstance(result, dict)
    assert "backend" in result
    assert isinstance(result["backend"], dict)

  def test_none_values_omitted(self):
    """None values are omitted from the dict."""
    config = Config()
    result = _dataclass_to_dict(config)
    # agent is now an AgentConfig dataclass (never None) — it should
    # be present as a dict with name and timeout_seconds.
    assert isinstance(result["agent"], dict)
    assert "name" in result["agent"]
    assert "timeout_seconds" in result["agent"]


class TestRunConfigCmd:
  """Test the top-level main dispatch."""

  def test_outputs_toml_by_default(self, capsys):
    """main prints TOML by default."""
    config = _make_config_cmd()
    with patch("yoker.commands.config_cmd.load_subcommand_config", return_value=config):
      with patch(
        "yoker.commands.config_cmd.render_config_toml",
        return_value='[backend]\nprovider = "ollama"\n',
      ):
        main()

    captured = capsys.readouterr()
    assert "backend" in captured.out
    assert "ollama" in captured.out

  def test_outputs_json_with_flag(self, capsys):
    """main --json prints JSON."""
    config = _make_config_cmd(json=True)
    with patch("yoker.commands.config_cmd.load_subcommand_config", return_value=config):
      main()

    captured = capsys.readouterr()
    parsed = json.loads(captured.out)
    assert isinstance(parsed, dict)
    assert "backend" in parsed

  def test_show_path_prints_paths(self, capsys, tmp_path, monkeypatch):
    """--show-path prints the config file paths that exist."""
    fake_home = tmp_path / "home"
    fake_home.mkdir()
    user_config = fake_home / ".yoker.toml"
    user_config.write_text('[backend]\nprovider = "ollama"\n')

    monkeypatch.setattr("yoker.commands.config_cmd.Path.home", lambda: fake_home)
    monkeypatch.setattr("yoker.commands.config_cmd.Path.cwd", lambda: tmp_path)

    config = _make_config_cmd(show_path=True)
    with patch("yoker.commands.config_cmd.load_subcommand_config", return_value=config):
      with patch("yoker.commands.config_cmd.render_config_toml", return_value="dummy\n"):
        main()

    captured = capsys.readouterr()
    assert "user:" in captured.out
    assert str(user_config) in captured.out

  def test_show_path_no_files_found(self, capsys, tmp_path, monkeypatch):
    """--show-path with no config files prints a 'not found' message."""
    fake_home = tmp_path / "home"
    fake_home.mkdir()
    monkeypatch.setattr("yoker.commands.config_cmd.Path.home", lambda: fake_home)
    monkeypatch.setattr("yoker.commands.config_cmd.Path.cwd", lambda: tmp_path)

    config = _make_config_cmd(show_path=True)
    with patch("yoker.commands.config_cmd.load_subcommand_config", return_value=config):
      with patch("yoker.commands.config_cmd.render_config_toml", return_value="dummy\n"):
        main()

    captured = capsys.readouterr()
    assert "No config files found" in captured.out

  def test_api_key_masked_in_toml_output(self, capsys):
    """API keys are masked in TOML output by default."""
    config = _make_config_cmd(reveal=False)
    config.backend.ollama.api_key = "sk-secret-key-1234"
    with patch("yoker.commands.config_cmd.load_subcommand_config", return_value=config):
      main()

    captured = capsys.readouterr()
    assert "sk-secret-key-1234" not in captured.out
    assert "***...1234" in captured.out

  def test_api_key_revealed_with_flag(self, capsys):
    """API keys are shown in full with --reveal."""
    config = _make_config_cmd(reveal=True)
    config.backend.ollama.api_key = "sk-secret-key-1234"
    with patch("yoker.commands.config_cmd.load_subcommand_config", return_value=config):
      main()

    captured = capsys.readouterr()
    assert "sk-secret-key-1234" in captured.out
