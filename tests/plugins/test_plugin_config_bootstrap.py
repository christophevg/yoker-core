"""Integration tests for plugin config bootstrap (TODO 7.2).

End-to-end: plugin manifests declare ``config_class`` -> augmented schema
fields -> user TOML ``[tools.<plugin>.<tool>]`` -> typed ``ctx.config``.
Complements tests/plugins/test_plugin_config_bootstrap_mechanics.py (permanent spike regression).
"""

import sys
from pathlib import Path

import pytest
from clevis import _reset_factories

from yoker.config.plugin_bootstrap import reset_plugin_discovery

TESTS_DIR = Path(__file__).parent


@pytest.fixture(autouse=True)
def _isolate_plugin_discovery(tmp_path: Path, monkeypatch):
  """Isolate bootstrap discovery: reset memoization and redirect TOML files.

  The probe reads ~/.yoker.toml + ./yoker.toml via the Clevis cascade; tests
  write their own TOML into an isolated cwd/HOME. Factory resets re-register
  @configclass subcommand configs afterwards (the test-suite-wide pattern).
  """
  reset_plugin_discovery()
  monkeypatch.setenv("YOKER_DEV_MODE", "1")
  monkeypatch.setenv("HOME", str(tmp_path))
  monkeypatch.chdir(tmp_path)
  yield
  reset_plugin_discovery()
  _reset_factories()
  from importlib import reload

  import yoker.commands.config_cmd

  reload(yoker.commands.config_cmd)


def _write_toml(toml: str, tmp_path: Path) -> None:
  (tmp_path / "yoker.toml").write_text(toml, encoding="utf-8")


# Standard TOML prologue: enable plugins, configure the fixture plugin, trust it.
SYNTH_PLUGIN_TOML = (
  '[plugins]\nenabled = true\npackages = ["yoker_plugin_synthetic"]\n'
  "\n[plugins.trusted]\nyoker_plugin_synthetic = true\n"
)


def _synth_toml(tool_table: str, tmp_path: Path) -> None:
  """Write the standard fixture-plugin TOML plus an extra [tools.…] table."""
  _write_toml(SYNTH_PLUGIN_TOML + "\n" + tool_table, tmp_path)


class TestAugmentedSchema:
  """augmented_config_class builds plugin fields into the schema."""

  def test_no_plugins_returns_original_class(self, tmp_path: Path) -> None:
    """With no plugin config_class discovered, Config passes through unchanged."""
    from yoker.config import Config
    from yoker.config.plugin_bootstrap import augmented_config_class

    _write_toml("[plugins]\nenabled = true\npackages = []\n", tmp_path)

    assert augmented_config_class(Config) is Config

  def test_synthetic_plugin_field_added(self, tmp_path: Path) -> None:
    """Fixture plugin manifest config_class yields a typed tools field."""
    from dataclasses import fields

    from yoker_plugin_synthetic import SyntheticPluginConfig

    from yoker.config import Config
    from yoker.config.plugin_bootstrap import augmented_config_class

    _synth_toml("", tmp_path)

    augmented = augmented_config_class(Config)
    tools_field = next(f for f in fields(augmented) if f.name == "tools")
    plugin_field = next(f for f in fields(tools_field.type) if f.name == "yoker_plugin_synthetic")
    assert plugin_field.type is SyntheticPluginConfig

  def test_collision_skips_plugin(self, tmp_path: Path) -> None:
    """A plugin field name colliding with a built-in ToolsConfig field is skipped."""
    from unittest.mock import patch

    from yoker.config import ToolsConfig
    from yoker.config.plugin_bootstrap import _augmented_tools_config

    _synth_toml("", tmp_path)

    # Pretend the discovery returned a name that ToolsConfig already has.
    with patch(
      "yoker.config.plugin_bootstrap._discover_plugins",
      return_value=[("read", type("FakeToolConfig", (), {}))],
    ):
      assert _augmented_tools_config() is ToolsConfig


class TestConfigLoaders:
  """All four loaders populate typed plugin config instances (canary)."""

  def test_get_yoker_config_loads_synthetic_plugin_config(self, tmp_path: Path) -> None:
    """get_yoker_config: TOML [tools.yoker_plugin_synthetic.synth_tool] -> typed instance."""
    from yoker_plugin_synthetic import SyntheticPluginConfig, SynthToolConfig

    from yoker.config import get_yoker_config

    _synth_toml('[tools.yoker_plugin_synthetic.synth_tool]\nprefix = "Custom: "\n', tmp_path)

    config = get_yoker_config()

    plugin_config = config.tools.yoker_plugin_synthetic
    assert isinstance(plugin_config, SyntheticPluginConfig)
    assert isinstance(plugin_config.synth_tool, SynthToolConfig)
    assert plugin_config.synth_tool.prefix == "Custom: "

  def test_hermetic_mode_ignores_host_and_project_config(self, tmp_path: Path) -> None:
    """user=False + project=False: a present ./yoker.toml is ignored entirely.

    Pins the hermetic contract: no file discovery, no plugin bootstrap — the
    returned Config holds pure defaults. This keeps the test suite free of
    host-/repo-level yoker.toml interference (a dev-config plugin package
    used to leak into unrelated tests via config discovery).
    """
    from yoker.config import get_yoker_config

    _write_toml(
      '[harness]\nname = "host-marker"\n\n' + SYNTH_PLUGIN_TOML + "\n"
      '[tools.yoker_plugin_synthetic.synth_tool]\nprefix = "Host: "\n',
      tmp_path,
    )

    config = get_yoker_config(user=False, project=False)

    assert config.harness.name == "yoker"  # default — host marker not loaded
    assert not hasattr(config.tools, "yoker_plugin_synthetic")  # probe skipped

  def test_load_subcommand_config_loads_synthetic_plugin_config(self, tmp_path: Path) -> None:
    """load_subcommand_config: same TOML through the subcommand path (canary 2)."""
    import yoker.commands.config_cmd
    from yoker.config.loader import load_subcommand_config

    _synth_toml('[tools.yoker_plugin_synthetic.synth_tool]\nprefix = "Sub: "\n', tmp_path)
    # Pop contract: the umbrella already consumed the command token — the
    # loader sees token-less argv (bare @configclass parses root-level TOML).
    sys.argv = ["yoker"]

    config = load_subcommand_config(
      yoker.commands.config_cmd.ConfigCmdConfig,
    )

    plugin_config = config.tools.yoker_plugin_synthetic
    assert plugin_config.synth_tool.prefix == "Sub: "

  def test_load_subcommand_config_with_overrides_loads_synthetic_plugin_config(
    self, tmp_path: Path
  ) -> None:
    """load_subcommand_config(overrides=...): same TOML via C5 overrides (canary 3)."""
    import yoker.commands.config_cmd
    from yoker.config.loader import load_subcommand_config

    _synth_toml('[tools.yoker_plugin_synthetic.synth_tool]\nprefix = "Manifest: "\n', tmp_path)
    # Pop contract: the umbrella already consumed the command token.
    sys.argv = ["yoker"]

    config = load_subcommand_config(
      yoker.commands.config_cmd.ConfigCmdConfig,
      overrides={},
    )

    plugin_config = config.tools.yoker_plugin_synthetic
    assert plugin_config.synth_tool.prefix == "Manifest: "

  def test_get_yoker_config_with_manifest_loads_synthetic_plugin_config(
    self, tmp_path: Path
  ) -> None:
    """get_yoker_config_with_manifest: same TOML through the manifest cascade (canary 4)."""
    import yoker.config
    from yoker.plugins.file_manifest import load_file_manifest

    _synth_toml('[tools.yoker_plugin_synthetic.synth_tool]\nprefix = "Run: "\n', tmp_path)
    manifest_path = tmp_path / "agent.toml"
    manifest_path.write_text('[run]\nprompt = "hello"\n', encoding="utf-8")

    config, run_config, plugin_config = yoker.config.get_yoker_config_with_manifest(manifest_path)

    loaded = load_file_manifest(manifest_path)
    assert loaded is not None and run_config.prompt == "hello"
    tools_cfg = config.tools.yoker_plugin_synthetic
    assert tools_cfg.synth_tool.prefix == "Run: "

  def test_bad_typed_toml_value_raises_clear_error(self, tmp_path: Path) -> None:
    """A wrong-typed TOML value fails the load with a ConfigError, not silence."""
    from clevis import ConfigError

    from yoker.config import get_yoker_config

    _synth_toml("[tools.yoker_plugin_synthetic.synth_tool]\nprefix = 42\n", tmp_path)

    with pytest.raises(ConfigError):
      get_yoker_config()


class TestRuntimeResolution:
  """_build_tool_context resolves plugin tool config via ctx (TODO 7.2 STEP 5)."""

  def test_agent_invokes_synth_tool_with_custom_prefix(self, tmp_path: Path) -> None:
    """End-to-end: Agent + fixture tool -> ctx.config is the plugin-top config."""
    from yoker_plugin_synthetic import SyntheticPluginConfig

    from yoker.config import get_yoker_config
    from yoker.core import Agent
    from yoker.core._processing import _build_tool_context

    _synth_toml('[tools.yoker_plugin_synthetic.synth_tool]\nprefix = "Custom: "\n', tmp_path)

    config = get_yoker_config()
    agent = Agent(config=config)

    spec = agent.tools.get("yoker_plugin_synthetic:synth_tool")
    assert spec is not None

    # Build the synth tool's ToolContext and execute the tool through it.
    # ctx.config is the plugin's TOP-LEVEL instance; the tool navigates
    # its own hierarchy (no harness field-naming convention).
    ctx = _build_tool_context(agent, spec)
    assert isinstance(ctx.config, SyntheticPluginConfig)
    result = spec.execute(text="Hi", ctx=ctx)
    assert result == "Custom: Hi"

  def test_built_in_tool_config_unchanged(self, tmp_path: Path) -> None:
    """Built-in regression: flat lookup still resolves built-in tool configs."""
    from yoker.config import ReadToolConfig, get_yoker_config
    from yoker.core import Agent
    from yoker.core._processing import _build_tool_context

    _write_toml(
      "[tools.read]\nmax_file_size_kb = 42\n",
      tmp_path,
    )

    config = get_yoker_config()
    agent = Agent(config=config)

    spec = agent.tools.get("yoker:read")
    assert spec is not None
    ctx = _build_tool_context(agent, spec)
    assert isinstance(ctx.config, ReadToolConfig)
    assert ctx.config.max_file_size_kb == 42


class TestPluginEnabledGating:
  """Plugin tools are gated by the plugin config's enabled flags."""

  def test_plugin_root_enabled_false_drops_tools(self, tmp_path: Path) -> None:
    """[tools.<plugin>] enabled = false drops ALL of the plugin's tools."""
    from yoker.config import get_yoker_config
    from yoker.core import Agent

    _synth_toml("[tools.yoker_plugin_synthetic]\nenabled = false\n", tmp_path)

    config = get_yoker_config()
    agent = Agent(config=config)

    assert agent.tools.get("yoker_plugin_synthetic:synth_tool") is None

  def test_per_tool_enabled_false_drops_that_tool(self, tmp_path: Path) -> None:
    """[tools.<plugin>.<tool>] enabled = false drops only that tool."""
    from yoker.config import get_yoker_config
    from yoker.core import Agent

    _synth_toml("[tools.yoker_plugin_synthetic.synth_tool]\nenabled = false\n", tmp_path)

    config = get_yoker_config()
    agent = Agent(config=config)

    assert agent.tools.get("yoker_plugin_synthetic:synth_tool") is None

  def test_plugin_enabled_true_keeps_tools(self, tmp_path: Path) -> None:
    """Explicit enabled = true keeps plugin tools registered."""
    from yoker.config import get_yoker_config
    from yoker.core import Agent

    _synth_toml("[tools.yoker_plugin_synthetic]\nenabled = true\n", tmp_path)

    config = get_yoker_config()
    agent = Agent(config=config)

    assert agent.tools.get("yoker_plugin_synthetic:synth_tool") is not None

  def test_filter_plugin_tools_direct(self, tmp_path: Path) -> None:
    """Direct gating tests for _filter_plugin_tools with a fake augmented config."""
    from dataclasses import dataclass as dc
    from dataclasses import field as dc_field

    from yoker.config import Config, ToolConfig, ToolsConfig
    from yoker.tools.registry import _filter_enabled_tools
    from yoker.tools.schema import build_tool_spec

    @dc
    class FakeEchoConfig(ToolConfig):
      pass

    @dc
    class FakePluginConfig(ToolConfig):
      echo: FakeEchoConfig = dc_field(default_factory=FakeEchoConfig)
      gone: ToolConfig = dc_field(default_factory=lambda: ToolConfig(enabled=False))

    @dc
    class AugTools(ToolsConfig):
      fake_plugin: FakePluginConfig = dc_field(default_factory=FakePluginConfig)

    config = Config()
    config.tools = AugTools()

    def echo() -> str:
      """Fake echo tool (spec building only)."""
      return "x"

    def gone() -> str:
      """Fake disabled tool (spec building only)."""
      return "x"

    specs = [
      build_tool_spec(echo, namespace="fake_plugin"),
      build_tool_spec(gone, namespace="fake_plugin"),
    ]

    kept = _filter_enabled_tools(specs, config, "fake_plugin")

    assert [s.simple_name for s in kept] == ["echo"]

  def test_two_plugins_same_tool_name_resolve_via_namespace(self, tmp_path: Path) -> None:
    """Two plugins declaring the same tool simple_name resolve independently."""
    from dataclasses import dataclass as dc
    from dataclasses import field as dc_field

    from yoker.config import Config, ToolConfig, ToolsConfig
    from yoker.core._processing import _resolve_tool_config

    @dc
    class AlphaConfig(ToolConfig):
      echo: ToolConfig = dc_field(default_factory=ToolConfig)

    @dc
    class BetaConfig(ToolConfig):
      echo: ToolConfig = dc_field(default_factory=ToolConfig)

    @dc
    class AugTools(ToolsConfig):
      alpha: AlphaConfig = dc_field(default_factory=AlphaConfig)
      beta: BetaConfig = dc_field(default_factory=BetaConfig)

    config = Config()
    config.tools = AugTools()
    agent = type("FakeAgent", (), {"config": config})()

    # Plugin tools receive their plugin's TOP-LEVEL config instance —
    # resolution keys on the plugin namespace (package name), not the
    # tool name, so same-named tools never cross wires.
    resolved_alpha = _resolve_tool_config(agent, "echo", "alpha")
    resolved_beta = _resolve_tool_config(agent, "echo", "beta")

    assert resolved_alpha is config.tools.alpha
    assert resolved_beta is config.tools.beta

  def test_no_matching_config_returns_default(self, tmp_path: Path) -> None:
    """A tool name matching nothing resolves to a default ToolConfig (no crash)."""
    from yoker.config import Config, ToolConfig
    from yoker.core._processing import _resolve_tool_config

    config = Config()
    agent = type("FakeAgent", (), {"config": config})()

    resolved = _resolve_tool_config(agent, "nonexistent_tool", "no_such_plugin")

    assert isinstance(resolved, ToolConfig)
    assert resolved.enabled is True
