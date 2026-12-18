"""Test configuration."""

from __future__ import annotations

from collections.abc import Generator
from pathlib import Path
import sys
from unittest.mock import patch

import pytest

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

if sys.platform == "win32":
    # Windows only: asyncio's self-pipe is an AF_INET socketpair, which the Home
    # Assistant test plugin's socket guard blocks. Tests talk to 127.0.0.1 at most,
    # so the guard is turned into a no-op. Home Assistant itself does not support
    # Windows; on Linux the guard stays active.
    import pytest_socket

    pytest_socket.disable_socket = lambda *args, **kwargs: None
    pytest_socket.socket_allow_hosts = lambda *args, **kwargs: None


@pytest.fixture(autouse=True)
def auto_enable_custom_integrations(request: pytest.FixtureRequest) -> Generator[None]:
    """Enable custom integrations for Home Assistant tests only.

    The ``frontend`` dependency needs the large ``home-assistant-frontend`` package;
    its setup is replaced with a no-op in tests.
    """
    if "hass" not in request.fixturenames:
        yield
        return
    request.getfixturevalue("enable_custom_integrations")
    with patch("homeassistant.components.frontend.async_setup", return_value=True):
        yield
