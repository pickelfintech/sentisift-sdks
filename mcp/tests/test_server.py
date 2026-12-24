"""Unit tests for the SentiSift MCP server.

FastMCP keeps a tool a regular callable, so each is called as a function. What a tool answers is proved in
test_contract.py, with the real SDK behind it.
"""
from __future__ import annotations

from unittest.mock import patch

import pytest


@pytest.fixture(autouse=True)
def _set_api_key(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("SENTISIFT_API_KEY", "sk_sentisift_mcp_test")
    # Reset the module-level client between tests so each test starts fresh.
    import sentisift_mcp.server as server_mod
    server_mod._client = None


def test_main_errors_without_api_key(monkeypatch: pytest.MonkeyPatch) -> None:
    from sentisift_mcp.server import main

    monkeypatch.delenv("SENTISIFT_API_KEY", raising=False)
    with pytest.raises(SystemExit) as exc:
        main()
    assert "SENTISIFT_API_KEY" in str(exc.value)


def test_client_is_singleton() -> None:
    """The lazy client getter should return the same instance across calls."""
    import sentisift_mcp.server as server_mod

    with patch("sentisift_mcp.server.SentiSift") as mock_cls:
        first = server_mod._get_client()
        second = server_mod._get_client()
    assert first is second
    assert mock_cls.call_count == 1
