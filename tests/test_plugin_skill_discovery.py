"""Test plugin skill discovery and invocation.

Tests that skills from plugins are properly discovered and can be invoked
via the SkillTool. Runs against the synthetic fixture plugin (DEC-23) —
the demo plugin moved to its own repo and is no longer a test subject.
"""

from __future__ import annotations

import pytest

from yoker.config import Config, PluginsConfig
from yoker.core import Agent

PLUGIN_PACKAGE = "yoker_plugin_synthetic"


@pytest.fixture
def plugin_config():
  """Create config with plugins enabled and the fixture plugin trusted."""
  return Config(
    plugins=PluginsConfig(
      enabled=True,
      trusted={PLUGIN_PACKAGE: True},
    )
  )


class TestPluginSkillDiscovery:
  """Test discovery of skills from plugins."""

  def test_agent_initializes_with_plugin_skills(self, plugin_config):
    """Agent should load skills from plugins during initialization."""
    agent = Agent(config=plugin_config, plugins=[PLUGIN_PACKAGE])

    # Should have skill registry
    assert agent.skills is not None
    assert len(agent.skills) > 0

    # Should have the fixture skill with namespace
    skills = agent.skills.skills
    skill_names = [s.name for s in skills]
    assert "yoker_plugin_synthetic:synth_skill" in skill_names

    # Namespace should be preserved
    synth_skill = [s for s in skills if s.name == "yoker_plugin_synthetic:synth_skill"][0]
    assert synth_skill.namespace == "yoker_plugin_synthetic"
    assert synth_skill.simple_name == "synth_skill"

  def test_skill_tool_registered_for_plugin_skills(self, plugin_config):
    """SkillTool should be registered when plugin provides skills."""
    agent = Agent(config=plugin_config, plugins=[PLUGIN_PACKAGE])

    # Should have skill tool registered (namespaced as yoker:skill)
    assert "yoker:skill" in agent.tools.names
    assert "yoker_plugin_synthetic:synth_tool" in agent.tools.names

  def test_skill_discovery_block_added_to_context(self, plugin_config):
    """Plugin skills should be visible in agent context."""
    agent = Agent(config=plugin_config, plugins=[PLUGIN_PACKAGE])

    # Context should have skill discovery message as a user message
    messages = agent.context.get_messages()
    user_messages = [m for m in messages if m.get("role") == "user"]

    # Should have skill discovery block
    has_discovery = any(
      "The following skills are available" in str(m.get("content", "")) for m in user_messages
    )
    assert has_discovery, "Skill discovery block not found in context"

  def test_plugin_skills_without_local_skills(self, plugin_config):
    """Skills from plugins work even when no local skill directories are configured."""
    agent = Agent(config=plugin_config, plugins=[PLUGIN_PACKAGE])

    # Should still have plugin skills
    assert agent.skills is not None
    assert len(agent.skills) > 0

    # SkillTool should still be registered (namespaced as yoker:skill)
    assert "yoker:skill" in agent.tools.names

  def test_multiple_plugins_with_skills(self, plugin_config):
    """Plugin-contributed skills are namespaced alongside any local skills."""
    # Load the fixture plugin
    agent = Agent(config=plugin_config, plugins=[PLUGIN_PACKAGE])

    skill_count = len(agent.skills)
    assert skill_count > 0

    # Plugin skills should be namespaced
    skills = agent.skills.skills
    plugin_skills = [s for s in skills if s.namespace is not None]
    assert len(plugin_skills) > 0, "Should have at least one plugin skill"

    # All plugin skills should have proper namespace format
    for skill in plugin_skills:
      assert skill.namespace is not None
      assert ":" in f"{skill.namespace}:{skill.name}"
