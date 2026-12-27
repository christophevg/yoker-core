"""Plugin-machinery tests on the synthetic fixture plugin (DEC-23).

The demo plugin moved to its own repo (yoker-plugin-demo) and is no longer
a test subject here. Everything that tests the FRAMEWORK (discovery,
manifest shape, tool spec building, loading, registration) runs against
the synthetic fixture plugin in tests/fixtures/plugins/synthetic/.
"""

import pytest

from yoker.config import ToolConfig
from yoker.tools.schema import build_tool_spec


class TestFixtureDiscovery:
  """Test plugin discovery."""

  def test_fixture_plugin_can_be_imported(self) -> None:
    """Fixture plugin package should be importable with a manifest."""
    import yoker_plugin_synthetic

    assert hasattr(yoker_plugin_synthetic, "__YOKER_MANIFEST__")

  def test_fixture_plugin_exports_tool(self) -> None:
    """Fixture plugin exposes its tool callable."""
    import yoker_plugin_synthetic

    assert callable(yoker_plugin_synthetic.synth_tool)


class TestFixtureManifest:
  """Test manifest declaration surface (via the fixture)."""

  def test_manifest_has_tool(self) -> None:
    """Manifest should declare the tool callable."""
    from yoker_plugin_synthetic import __YOKER_MANIFEST__

    assert len(__YOKER_MANIFEST__.tools) == 1
    tool = __YOKER_MANIFEST__.tools[0]
    spec = build_tool_spec(tool)
    assert spec.name == "synth_tool"

  def test_manifest_declares_skills_dir(self) -> None:
    """Manifest should declare skills directory."""
    from yoker_plugin_synthetic import __YOKER_MANIFEST__

    assert __YOKER_MANIFEST__.skills_dir == "skills"

  def test_manifest_declares_agents_dir(self) -> None:
    """Manifest should declare agents directory."""
    from yoker_plugin_synthetic import __YOKER_MANIFEST__

    assert __YOKER_MANIFEST__.agents_dir == "agents"

  def test_manifest_declares_config_class(self) -> None:
    """Manifest should declare the plugin's typed tool config class."""
    from yoker_plugin_synthetic import __YOKER_MANIFEST__, SyntheticPluginConfig

    assert __YOKER_MANIFEST__.config_class is SyntheticPluginConfig
    assert issubclass(SyntheticPluginConfig, ToolConfig)
    # Per-tool configs are nested on the plugin root class (owner shape).
    assert hasattr(SyntheticPluginConfig(), "synth_tool")

  def test_hook_factories_declared(self) -> None:
    """The manifest registers the fixture's hook factory."""
    from yoker_plugin_synthetic import __YOKER_MANIFEST__, make_synthetic_hook

    assert __YOKER_MANIFEST__.hooks == [make_synthetic_hook]


class TestFixtureToolExecution:
  """Tool spec build + config navigation (via the fixture tool)."""

  @pytest.fixture
  def spec(self):
    """Build a ToolSpec for the fixture tool function."""
    from yoker_plugin_synthetic import synth_tool

    return build_tool_spec(synth_tool)

  @pytest.fixture
  def ctx(self):
    """Build a minimal ToolContext with the fixture plugin-root config."""
    from yoker_plugin_synthetic import SyntheticPluginConfig

    from yoker.config import ToolsSharedConfig
    from yoker.tools.context import ToolContext

    return ToolContext(config=SyntheticPluginConfig(), shared=ToolsSharedConfig(), backends={})

  def test_spec_name(self, spec) -> None:
    """Tool gets its function name."""
    assert spec.name == "synth_tool"

  def test_spec_description(self, spec) -> None:
    """Docstring becomes the description."""
    assert spec.description != ""

  def test_spec_valid_schema(self, spec) -> None:
    """Valid OpenAI function schema."""
    schema = spec.schema
    assert schema["type"] == "function"
    assert schema["function"]["name"] == "synth_tool"
    assert "text" in schema["function"]["parameters"]["properties"]
    assert "text" in schema["function"]["parameters"]["required"]

  def test_executes_with_default_prefix(self, spec, ctx) -> None:
    """Default config → default prefix."""
    result = spec.execute(text="hello", ctx=ctx)
    assert result == "synth: hello"

  def test_executes_with_configured_prefix(self, spec) -> None:
    """Plugin-root config navigates to the per-tool config."""
    from yoker_plugin_synthetic import SyntheticPluginConfig, SynthToolConfig

    from yoker.config import ToolsSharedConfig
    from yoker.tools.context import ToolContext

    ctx = ToolContext(
      config=SyntheticPluginConfig(synth_tool=SynthToolConfig(prefix="Custom: ")),
      shared=ToolsSharedConfig(),
      backends={},
    )
    result = spec.execute(text="hello", ctx=ctx)
    assert result == "Custom: hello"

  def test_fallback_config_when_ctx_carries_other(self, spec) -> None:
    """Non-matching ctx.config → fail-safe defaults, no crash."""
    from yoker.config import ToolsSharedConfig
    from yoker.tools.context import ToolContext

    ctx = ToolContext(config=ToolConfig(), shared=ToolsSharedConfig(), backends={})
    result = spec.execute(text="x", ctx=ctx)
    assert result == "synth: x"


class TestFixtureLoading:
  """Loading through the plugin system (discovery + namespacing)."""

  def test_load_fixture_plugin(self) -> None:
    """Fixture loads via load_plugin() with namespaced ToolSpecs."""
    from yoker.plugins import load_plugin

    plugin = load_plugin("yoker_plugin_synthetic")

    assert plugin is not None
    assert plugin.source == "yoker_plugin_synthetic"
    assert len(plugin.tools) == 1
    assert len(plugin.hooks) == 1
    assert plugin.tools[0].simple_name == "synth_tool"
    assert plugin.tools[0].namespace == "yoker_plugin_synthetic"
    assert plugin.tools[0].name == "yoker_plugin_synthetic:synth_tool"

  def test_load_fixture_plugin_skills(self) -> None:
    """Fixture provides skills from its skills directory."""
    from yoker.plugins import load_skills_from_package

    skills = load_skills_from_package("yoker_plugin_synthetic", skills_dir="skills")

    assert len(skills) >= 1
    synth = next((s for s in skills if s.simple_name == "synth_skill"), None)
    assert synth is not None
    assert synth.namespace == "yoker_plugin_synthetic"
    assert synth.name == "yoker_plugin_synthetic:synth_skill"

  def test_load_fixture_plugin_agents(self) -> None:
    """Fixture provides agents from its agents directory."""
    from yoker.plugins import load_agents_from_package

    agents = load_agents_from_package("yoker_plugin_synthetic", agents_dir="agents")

    assert len(agents) >= 1
    agent = next((a for a in agents if a.name == "yoker_plugin_synthetic:synth"), None)
    assert agent is not None
    assert ":" in agent.name


class TestFixtureRegistration:
  """Registration with registries (namespacing paths)."""

  def test_register_fixture_tool_with_namespace(self) -> None:
    """Tool registers with namespace prefix."""
    from yoker.plugins import load_plugin
    from yoker.tools import ToolRegistry

    plugin = load_plugin("yoker_plugin_synthetic")
    registry = ToolRegistry()
    registry.register_all(plugin.tools, namespace="yoker_plugin_synthetic")

    assert len(registry) == 1
    assert "yoker_plugin_synthetic:synth_tool" in registry
    assert registry.get("yoker_plugin_synthetic:synth_tool") is not None

  def test_register_fixture_skill_with_namespace(self) -> None:
    """Skill registers with namespace prefix."""
    from yoker.plugins import load_skills_from_package
    from yoker.skills import SkillRegistry

    skills = load_skills_from_package("yoker_plugin_synthetic", skills_dir="skills")

    registry = SkillRegistry()
    registry.register_all(skills, namespace="yoker_plugin_synthetic")

    assert len(registry) >= 1
    answer = registry.get("yoker_plugin_synthetic:synth_skill")
    assert answer is not None


class TestFixtureHookFactory:
  """Factory contract on the fixture: opt-in via config flag; the gate
  itself is E2E-tested in test_core/test_pipeline_hooks.py."""

  def _config_with_flag(self, **flags: bool):
    """Config whose tools.yoker_plugin_synthetic carries the given flags."""
    from yoker_plugin_synthetic import SyntheticPluginConfig

    from yoker.config import Config

    config = Config()
    config.tools.yoker_plugin_synthetic = SyntheticPluginConfig(**flags)
    return config

  def test_factory_opts_out_by_default(self) -> None:
    """Default config → make_synthetic_hook returns None (opt-out pattern)."""
    from yoker_plugin_synthetic import make_synthetic_hook

    from yoker.config import Config

    assert make_synthetic_hook(Config()) is None

  def test_factory_opts_in_on_flag(self) -> None:
    """hook_enabled=True → hook produced; contributes one stored item."""
    from yoker_plugin_synthetic import SyntheticHook, make_synthetic_hook

    hook = make_synthetic_hook(self._config_with_flag(hook_enabled=True))
    assert isinstance(hook, SyntheticHook)
    items = hook.on_user_message(None, "prompt")
    assert items is not None and len(items) == 1
    assert items[0]["role"] == "user"

  def test_hook_close_releases_state(self) -> None:
    """Closable hook: close() clears the marker; calls stop contributing."""
    from yoker_plugin_synthetic import SyntheticHook

    hook = SyntheticHook()
    hook.close()
    assert hook.on_user_message(None, "prompt") is None


class TestFixtureIntegration:
  """End-to-end loading with directory discovery."""

  def test_load_plugin_discovers_skills_from_directory(self) -> None:
    """load_plugin discovers skills from the manifest skills_dir."""
    from yoker.plugins import load_plugin

    plugin = load_plugin("yoker_plugin_synthetic")

    assert plugin is not None
    assert len(plugin.skills) >= 1
    synth = next((s for s in plugin.skills if s.simple_name == "synth_skill"), None)
    assert synth is not None
    assert synth.namespace == "yoker_plugin_synthetic"

  def test_load_plugin_discovers_agents_from_directory(self) -> None:
    """load_plugin discovers agents from the manifest agents_dir."""
    from yoker.plugins import load_plugin

    plugin = load_plugin("yoker_plugin_synthetic")

    assert plugin is not None
    assert len(plugin.agents) >= 1
    agent = next((a for a in plugin.agents if a.name == "yoker_plugin_synthetic:synth"), None)
    assert agent is not None
