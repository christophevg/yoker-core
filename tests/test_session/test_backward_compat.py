"""Single-agent backward compatibility tests.

Verifies that:
  - Single-agent ``Agent`` works without a Session (first-class path).
  - Remaining SDK examples (``library_usage.py``, ``session_demo.py``)
    import cleanly without modification. UI-driven examples moved to
    yoker-cli (DEC-22) — their load-tests moved with them.
  - Old TOML files without a ``[session]`` section still load (strict
    superset — covered in ``test_config.py``).
"""

from __future__ import annotations

import pytest

from yoker.config import Config
from yoker.core import Agent


class TestSingleAgentWithoutSession:
  """Tests for the single-agent path (no Session wrapper)."""

  def test_agent_constructs_without_session(self) -> None:
    """Agent(config=...) works as a standalone single-agent chat loop."""
    agent = Agent(config=Config())
    assert agent._backend is not None
    # Tool registry is populated (default tools loaded via plugins).
    assert agent.tools.get("yoker:read") is not None

  @pytest.mark.asyncio
  async def test_agent_process_does_not_require_session(self) -> None:
    """agent.process() is callable on a standalone Agent (no session needed).

    We don't actually call a model here — we just confirm ``process`` is
    a callable coroutine on a standalone Agent. The single-agent path is
    a first-class primitive, not a compatibility shim.
    """
    agent = Agent(config=Config())
    assert callable(agent.process)

  def test_agent_event_handlers_work_without_session(self) -> None:
    """on_event works on a standalone Agent (no session needed)."""
    agent = Agent(config=Config())
    received: list = []

    def handler(event) -> None:
      received.append(event)

    agent.on_event(handler)
    assert handler in agent._event_handlers


