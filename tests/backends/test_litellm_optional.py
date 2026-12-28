"""Tests for the OPTIONAL-litellm behavior of the backend factory.

litellm is an optional dependency (`yoker-core[litellm]` extra). The
factory must:

  - still return OllamaBackend for provider 'ollama' with litellm absent;
  - raise a graceful ConfigurationError (with install hint) for any
    other provider when litellm is absent — never an ImportError;
  - return LitellmBackend for other providers when present.
"""

import os
import sys
from unittest.mock import patch

import pytest

from yoker.backends import create_backend
from yoker.backends.ollama import OllamaBackend
from yoker.config import BackendConfig, Config


class TestLitellmOptional:
  """litellm absent → graceful ConfigurationError; present → LitellmBackend."""

  def test_ollama_works_without_litellm(self):
    """provider 'ollama' never touches the litellm branch."""
    config = Config()
    # Simulate litellm absent: both the litellm package AND the adapter
    # module that imports it (already in sys.modules) must be re-imported
    # for the body's `import litellm` to fail.
    with patch.dict(sys.modules, {"litellm": None, "yoker.backends.litellm": None}):
      with patch.dict(os.environ, {"YOKER_DEV_MODE": "1"}):
        backend = create_backend(config)

    assert isinstance(backend, OllamaBackend)

  def test_non_ollama_provider_without_litellm_raises_configuration_error(self):
    """A litellm provider with litellm absent is a config error, not a crash."""
    from yoker.backends.factory import create_backend as _cb
    from yoker.exceptions import ConfigurationError

    config = Config(
      backend=BackendConfig(
        provider="groq",
        ollama=None,
        openai=None,
        anthropic=None,
      )
    )
    # Simulate litellm absent (see note above): both entries are needed —
    # sys.modules["litellm"] = None makes `import litellm` raise.
    with patch.dict(sys.modules, {"litellm": None, "yoker.backends.litellm": None}):
      with patch.dict(os.environ, {"YOKER_DEV_MODE": "1"}):
        with pytest.raises(ConfigurationError) as exc_info:
          _cb(config)

    message = str(exc_info.value)
    assert "litellm" in message
    assert "yoker-core[litellm]" in message
    assert "pip install" in message

  def test_non_ollama_provider_with_litellm_returns_litellm_backend(self):
    """With litellm present (dev env, extra installed), the adapter is used."""
    from yoker.backends.litellm import LitellmBackend

    config = Config(
      backend=BackendConfig(
        provider="groq",
        ollama=None,
        openai=None,
        anthropic=None,
      )
    )
    with patch.dict(os.environ, {"YOKER_DEV_MODE": "1"}):
      backend = create_backend(config)

    assert isinstance(backend, LitellmBackend)
