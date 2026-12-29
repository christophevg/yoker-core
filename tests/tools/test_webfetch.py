"""Tests for webfetch tool implementation.

These tests verify the behavior of the webfetch tool, including backend integration,
URL validation, SSRF protection, domain filtering, and error handling.
"""

import functools

from tests.tools.helpers import make_ctx, make_spec
from yoker.builtin import webfetch
from yoker.config import Config
from yoker.tools.context import ToolContext

_webfetch_spec = functools.partial(make_spec, webfetch, "webfetch")
_webfetch_context = functools.partial(make_ctx, "webfetch")


def _get_ctx(backend=None) -> ToolContext | None:
  """Create a ToolContext with optional backend for testing."""
  if backend is None:
    return None
  return ToolContext(
    config=Config().tools.webfetch,
    shared=Config().tools_shared,
    backends={"webfetch": backend},
  )
