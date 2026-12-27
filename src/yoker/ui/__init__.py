"""SDK UI protocol seam.

Yoker-core exposes only the UI contract — :class:`UIHandler`, the protocol
every UI implementation must satisfy, and :class:`AgentDisplay`, a read-only
projection used when rendering agent-identified output. Concrete UI
implementations (interactive, batch, bridge, formatting) and the chat
command registry live in the applications (yoker-cli), which import the
protocol from here.
"""

from yoker.ui.agent_display import AgentDisplay
from yoker.ui.handler import UIHandler

__all__ = [
  "AgentDisplay",
  "UIHandler",
]
