"""Synthetic test-fixture plugin: manifest exercising the full surface.

Purpose-built for yoker-core's plugin-machinery tests (DEC-23): tiny,
ugly, comprehensive — covers discovery, namespacing, skills (dir + inline),
agents (frontmatter/tool namespacing), typed tool config (config_class),
and hook factories (opt-in/contribute/close). No documentation role; free
to grow new edge cases per test need.
"""

# NOTE: NO `from __future__ import annotations` here — PEP 563 postponed
# annotations turn dataclass field types into STRINGS, and clevis's CLI-arg
# generator then passes the string to argparse as type= → "not callable".
# (Clevis sharp edge to raise upstream; the demo plugin has the same shape.)

from dataclasses import dataclass, field

from yoker.config import ToolConfig
from yoker.plugins import PluginManifest

# --- tool -----------------------------------------------------------------


@dataclass
class SynthToolConfig(ToolConfig):
  """Typed config for the synthetic tool (config_class surface)."""

  prefix: str = "synth: "


@dataclass
class SyntheticPluginConfig(ToolConfig):
  """Plugin root config: per-tool nesting + a hook opt-in flag."""

  synth_tool: SynthToolConfig = field(default_factory=SynthToolConfig)
  hook_enabled: bool = False


def synth_tool(text: str, ctx) -> str:
  """Test fixture tool (namespaced as yoker_plugin_synthetic:synth_tool)."""
  cfg = ctx.config if isinstance(ctx.config, SyntheticPluginConfig) else SyntheticPluginConfig()
  return f"{cfg.synth_tool.prefix}{text}"


# --- hooks ----------------------------------------------------------------


class SyntheticHook:
  """Minimal hook: contributes one stored item when enabled; closable."""

  def __init__(self, marker: str = "synth-hook") -> None:
    self.marker = marker

  def on_user_message(self, session, prompt: str):
    if not self.marker:
      return None
    return [{"role": "user", "content": f"<{self.marker}>{prompt}</{self.marker}>"}]

  def close(self) -> None:
    self.marker = ""


def make_synthetic_hook(config):
  """Factory pattern: opt-out via config flag, contribute otherwise."""
  cfg = getattr(config.tools, "yoker_plugin_synthetic", None) if config else None
  enabled = bool(getattr(cfg, "hook_enabled", False))
  return SyntheticHook() if enabled else None


# --- manifest -------------------------------------------------------------

__YOKER_MANIFEST__ = PluginManifest(
  tools=[synth_tool],
  config_class=SyntheticPluginConfig,
  hooks=[make_synthetic_hook],
  skills_dir="skills",
  agents_dir="agents",
)

__all__ = [
  "__YOKER_MANIFEST__",
  "SyntheticPluginConfig",
  "SynthToolConfig",
  "SyntheticHook",
  "make_synthetic_hook",
  "synth_tool",
]
