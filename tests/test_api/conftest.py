"""Isolation fixtures for the yoker.library-API test suite.

The library API (:func:`yoker.agent`, :func:`yoker.session`) discovers its
config from the filesystem when called without an explicit ``config=`` —
by documented contract. Several tests exercise exactly that path (model /
provider overrides without a config, session lifecycle without one).

Without isolation those tests read whatever ``~/.yoker.toml`` and
``./yoker.toml`` the running environment happens to have — on the owner's
machine that is the *yoker-dev harness* config (plugins enabled, packages
listed), which changes assertions from "defaults behavior" to "ambient
state behavior" non-deterministically. The isolation fixture redirects
config discovery to an empty HOME + empty cwd, so:

  - discovery finds no user/project config → pure dataclass defaults,
  - tests assert contract behavior, not local configuration.

Tests that DO want discovery semantics construct it explicitly
(explicit ``config=`` or their own file layout in ``tmp_path``).
"""

import pytest


@pytest.fixture(autouse=True)
def isolate_config_discovery(tmp_path: object, monkeypatch: pytest.MonkeyPatch) -> None:
  """Redirect config discovery to an empty environment.

  ``get_yoker_config`` resolves the user file via ``~/.yoker.toml``
  (HOME-based expanduser) and the project file via ``./yoker.toml`` in the
  current working directory. Pointing both at a fresh empty tmp_path makes
  discovery return pure defaults for every test in this suite.
  """
  monkeypatch.setenv("HOME", str(tmp_path))
  monkeypatch.chdir(tmp_path)
