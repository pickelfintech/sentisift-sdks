"""Every tool answers the API's own body, with the real SDK behind it.

Until 0.2.0 these tests swapped the SDK for a fake that handed back whatever it was given, so they passed while
every real call raised: the SDK could not read the API's answer from 25 May 2026. Here the network alone stands
in, and it answers what ``contract/openapi.json``, the copy of https://sentisift.com/openapi.json, allows.
"""
from __future__ import annotations

import asyncio
import json
import sys
from pathlib import Path
from typing import Any

import httpx
import pytest
import sentisift

from sentisift_mcp import server

CONTRACT = Path(__file__).resolve().parents[2] / "contract"
sys.path.insert(0, str(CONTRACT))
import contract_shape  # noqa: E402

SPEC = json.loads((CONTRACT / "openapi.json").read_text(encoding="utf-8"))
SAMPLES = contract_shape.answers(SPEC)
URL = "https://example.com/article-123"
BATCH = [{"text": "Hi", "author": "alice", "time": "2026-04-18T10:00:00"}]


class Wire:
    """The network: it answers what a test lays down and keeps what was asked."""

    def __init__(self) -> None:
        self.asked: list[httpx.Request] = []
        self.status, self.body = 200, {}

    def __call__(self, request: httpx.Request) -> httpx.Response:
        self.asked.append(request)
        return httpx.Response(self.status, json=self.body)

    def answers(self, body: dict[str, Any], status: int = 200) -> None:
        self.body, self.status = body, status


@pytest.fixture
def wire(monkeypatch: pytest.MonkeyPatch) -> Wire:
    network = Wire()
    client = sentisift.SentiSift(
        api_key="sk_sentisift_mcp_test",
        user_agent=server._MCP_USER_AGENT,
        max_retries=0,
        http_client=httpx.Client(transport=httpx.MockTransport(network)),
    )
    monkeypatch.setattr(server, "_client", client)
    return network


@pytest.mark.parametrize("name", ["smallest", "fullest"])
def test_both_answers_reach_the_assistant_field_for_field(wire: Wire, name: str) -> None:
    wire.answers(SAMPLES[name])
    assert server.analyze_comments(article_url=URL, comments=BATCH) == SAMPLES[name]
    assert json.loads(wire.asked[0].content) == {"metadata": {"article_url": URL}, "comments": BATCH}
    assert wire.asked[0].headers["User-Agent"].startswith(f"sentisift-mcp/{server.__version__} ")
    assert server.get_article_results(article_url=URL) == SAMPLES[name]
    assert wire.asked[1].url.params["article_url"] == URL


def test_the_other_two_tools_answer_the_wire_too(wire: Wire) -> None:
    usage = {"status": "success", "customer_name": "Acme", "tier": "free", "comment_balance": 847, "comment_grants": []}
    wire.answers(usage)
    assert server.get_balance() == usage
    health = {"status": "loading", "progress": {"current": 4, "total": 17, "scorer_name": "loading_xlmr"}}
    wire.answers(health, status=503)
    assert server.get_health() == health


@pytest.mark.parametrize(
    "tool, given",
    [
        (server.analyze_comments, {"article_url": URL, "comments": BATCH}),
        (server.get_article_results, {"article_url": URL}),
        (server.get_balance, {}),
    ],
)
def test_a_refusal_says_why_and_names_the_page(wire: Wire, tool: Any, given: dict[str, Any]) -> None:
    refusal = contract_shape.samples({"$ref": "#/components/schemas/ErrorResponse"}, SPEC)["fullest"]
    for status in (400, 401, 404, 429, 500):
        wire.answers(refusal, status=status)
        assert tool(**given) == {
            "status": "error",
            "error": refusal["error"],
            "docs_url": refusal["docs_url"],
            "request_id": refusal["request_id"],
        }


def test_an_answer_the_sdk_cannot_read_reaches_the_assistant_as_words(wire: Wire) -> None:
    wire.answers({key: value for key, value in SAMPLES["smallest"].items() if key != "message"})
    said = server.analyze_comments(article_url=URL, comments=BATCH)
    assert said["status"] == "error" and "Upgrade sentisift" in said["error"]


def test_the_tool_list_a_host_reads() -> None:
    tools = {tool.name: tool for tool in asyncio.run(server.mcp.list_tools())}
    assert set(tools) == {"analyze_comments", "get_balance", "get_health", "get_article_results"}
    assert set(tools["analyze_comments"].parameters["properties"]) == {"article_url", "comments"}
    named = SPEC["components"]["schemas"]["AnalyzeResponse"]["properties"]
    text = tools["analyze_comments"].description or ""
    for field in ("comments", "influence_comments", "buffered_count", "seconds_until_next_processing",
                  "intelligence", "message", "net_new", "comments_used", "moderation"):
        assert field in named and f"'{field}" in text, field
    for gone in ("threshold", "'buffered'", "'processed'", "article_text"):
        assert gone not in text, gone
