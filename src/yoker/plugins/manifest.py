"""Plugin manifest for Yoker plugin integration.

Defines the PluginManifest dataclass for declaring plugin components
(tools, skills, agents) that a Python package provides.
"""

from collections.abc import Callable
from dataclasses import dataclass, field
from typing import TYPE_CHECKING, Any

if TYPE_CHECKING:
  from yoker.agents import AgentDefinition
  from yoker.skills import Skill


@dataclass
class CommandSpec:
  """A CLI subcommand provided by a plugin or app package.

  Declared inside a :class:`PluginManifest`'s ``commands`` list; the
  yoker router (see :mod:`yoker.cli.router`) discovers installed
  manifests and registers each spec as a subcommand.

  Attributes:
    name: Subcommand name as typed on the command line (e.g. ``chat``).
    handler: Zero-argument callable invoked when the subcommand runs.
      Receives no arguments in 0.14.x; config-backed subcommands read
      their options/config via Clevis inside the handler.
    config_class: Optional Clevis config dataclass for argument parsing.
      Reserved for 0.15.x (argument parsing for manifest commands);
      not consumed by the 0.14.x router.
    help: One-line help text shown in subcommand listings.
    default: When True, a bare invocation of the spec's namespace runs
      this command (e.g. bare ``yoker`` runs the default top-level
      command; bare ``yoker cli`` runs the group default).
    namespace: Group this command registers under. Empty string means
      top-level (``yoker <name>``); a non-empty value nests the command
      under ``yoker <namespace> <name>``. When omitted (empty) AND the
      manifest is provided by a package manifest, the router derives it
      from the providing dist name (``yoker-cli`` -> ``cli``); explicit
      values always win.
  """

  name: str
  handler: Callable[..., Any]
  config_class: type | None = None
  help: str = ""
  default: bool = False
  namespace: str = ""


@dataclass
class PluginManifest:
  """Plugin manifest for declaring plugin components.

  Packages provide this manifest in their yoker submodule to declare
  the tools, skills, and agents they provide.

  Example:
    # In package/yoker/__init__.py

    from typing import Annotated
    from yoker.tools.annotations import Text
    from yoker.plugins import PluginManifest

    def echo(message: Annotated[str, Text("Message to echo")]) -> str:
      return f"Echo: {message}"

    manifest = PluginManifest(
      tools=[echo],
      skills=[...],
      agents=[...],
    )

  Attributes:
    tools: List of functions or callable class instances provided by this plugin.
    skills: List of Skill instances provided by this plugin.
    agents: List of AgentDefinition instances provided by this plugin.
    config_class: Optional configuration class for plugin tools.
      If provided, yoker augments its config schema at load time with one
      field named after the plugin package (typed with this class) and
      populates it from the user's yoker.toml
      (``[tools.<package>.<tool>]`` tables — the class may be a single
      ToolConfig subclass or nest per-tool ToolConfig subclasses as
      fields). Tool functions that declare a ``ctx: ToolContext``
      parameter receive the resolved tool config as ``ctx.config``.
      Subclass :class:`yoker.config.ToolConfig` so the class carries the
      free ``enabled`` gating used to enable/disable plugin tools.
    skills_dir: Optional directory name for skill files (default: "skills").
    agents_dir: Optional directory name for agent files (default: "agents").
    agent: Optional agent definition name to use for `yoker run`. Convenience
      fallback for Python packages without an `agent.toml` (NOT a config override;
      the manifest config-override layer is handled in
      :mod:`yoker.plugins.file_manifest`).
    prompt: Optional initial prompt for `yoker run`. Same convenience fallback
      role as `agent`.
  """

  tools: list[Callable[..., Any]] = field(default_factory=list)
  skills: list["Skill"] = field(default_factory=list)
  agents: list["AgentDefinition"] = field(default_factory=list)
  config_class: type | None = None
  skills_dir: str = "skills"
  agents_dir: str = "agents"
  # Convenience fallbacks for `yoker run` when no agent.toml is present.
  agent: str | None = None
  prompt: str | None = None
  hooks: list[Callable[..., Any]] = field(default_factory=list)
  """Hook FACTORIES provided by this plugin. Each is
  ``Callable[[Config], PipelineHook | None]`` — called once per agent at
  construction with the agent's resolved Config. Return None to opt out.
  Hooks see every user prompt and can add content to the model's input:
  same trust class as plugin tools — and their contributions are approval-gated
  by default (§3.3)."""

  commands: list[CommandSpec] = field(default_factory=list)
  """CLI subcommands this package provides to the ``yoker`` router.

  Each entry is a :class:`CommandSpec`. The router discovers installed
  package manifests and registers their commands as subcommands
  (namespaced or top-level per the spec's ``namespace``). Plugins that
  only add tools/skills leave this empty — old manifests without the
  field parse unchanged (default empty list)."""

  config_sections: dict[str, type] = field(default_factory=dict)
  """Optional mapping of TOML config path names to config classes the
  package wants injected (e.g. ``{"test": TestConfig}``). Consumed by
  ``yoker run`` command dispatch (P3.6); reserved in 0.14.x."""


__all__ = ["CommandSpec", "PluginManifest"]
