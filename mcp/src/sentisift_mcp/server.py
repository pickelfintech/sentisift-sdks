"""SentiSift MCP server implementation.

Thin wrapper over the ``sentisift`` Python SDK. Each MCP tool corresponds
to a client method; the SDK handles retries, auth, and response parsing.

This is the ONLY file that defines tools. When a new endpoint appears in
the API (and therefore the Python SDK), add a matching tool here with a
one-paragraph docstring. Tools follow FastMCP 3.x conventions: the
function name becomes the tool name, the docstring becomes the tool
description visible to the LLM, and type hints drive the JSON schema.
"""
from __future__ import annotations

import logging
import os
import traceback
from typing import Annotated, Any

from fastmcp import FastMCP
from pydantic import BaseModel
from sentisift import SentiSift, SentiSiftError

from sentisift_mcp._version import __version__

# Module-level logger. MCP hosts usually capture stderr from the server
# process and surface it in their own logs, so anything we log here is
# visible to the end user for debugging.
logger = logging.getLogger("sentisift_mcp")
if not logger.handlers:
    # Default handler logs to stderr so MCP hosts can surface SDK errors
    # without the customer configuring logging themselves. Level defaults
    # to INFO; customers can override by setting SENTISIFT_MCP_LOG_LEVEL.
    _handler = logging.StreamHandler()
    _handler.setFormatter(
        logging.Formatter("%(asctime)s sentisift-mcp %(levelname)s %(message)s")
    )
    logger.addHandler(_handler)
    logger.setLevel(os.environ.get("SENTISIFT_MCP_LOG_LEVEL", "INFO").upper())

# Custom User-Agent identifies MCP traffic separately from direct SDK
# traffic in our usage_logs. This is how we measure MCP adoption.
_MCP_USER_AGENT = (
    f"sentisift-mcp/{__version__} "
    f"(fastmcp; delegates to sentisift-python)"
)

mcp: FastMCP = FastMCP(
    name="SentiSift",
    instructions=(
        "SentiSift moderates comment sections. It removes bots, spam and "
        "commercial comments, labels the sentiment of every comment it keeps, "
        "and on Professional and Enterprise reads the crowd's themes and mood "
        "and adds comments of its own disclosed persona.\n\n"
        "SentiSift processes comments in windows. The first analyze_comments "
        "call for an article queues them and answers at once with an empty "
        "'comments'. Call again after 'seconds_until_next_processing' seconds, "
        "with the same comments, and the answer carries the results.\n\n"
        "Primary tool: analyze_comments. Supporting tools: get_balance, "
        "get_health, get_article_results.\n\n"
        "The user must have a SentiSift API key set as the "
        "SENTISIFT_API_KEY environment variable before launching this "
        "MCP server. Free keys available at https://sentisift.com/pricing.html."
    ),
)

_client: SentiSift | None = None


def _get_client() -> SentiSift:
    """Return a lazily-constructed SentiSift client (singleton per process).

    Constructing once avoids repeated env-var lookups and lets the
    underlying httpx connection pool be reused across tool calls.
    """
    global _client
    if _client is None:
        _client = SentiSift(user_agent=_MCP_USER_AGENT)
    return _client


def _wire(answer: BaseModel) -> dict[str, Any]:
    """The API's own body: every field it sent, and none it did not."""
    return answer.model_dump(mode="json", exclude_unset=True)


def _failed(tool: str, err: SentiSiftError) -> dict[str, Any]:
    """What a tool answers when its call failed, so the assistant reads why and follows the link.

    The traceback goes to stderr, which MCP hosts keep in their own logs.
    """
    logger.error("%s failed: %s\n%s", tool, err, traceback.format_exc())
    return {
        "status": "error",
        "error": err.message,
        "docs_url": err.docs_url,
        "request_id": err.request_id,
    }


# ----------------------------------------------------------------------
# Tools
# ----------------------------------------------------------------------
@mcp.tool
def analyze_comments(
    article_url: Annotated[
        str,
        "Full URL of the article the comments belong to (e.g. 'https://example.com/article/42'). "
        "Used to group comments and accumulate Intelligence. URLs are normalized server-side.",
    ],
    comments: Annotated[
        list[dict],
        "The comments. Each has 'text' (str), 'author' (str) and 'time' (ISO 8601 str), and may have "
        "'likes' (int), 'dislikes' (int), 'is_reply' (bool) and 'reply_to' (str, the parent comment). "
        "Sending a comment again with its current votes is free: it is neither moderated nor billed twice. "
        "Where the real author or time is unknown, use stable placeholders "
        "(e.g. author='anonymous-1', time='2026-04-18T10:00:00').",
    ],
) -> dict:
    """Send comments of one article to SentiSift and take the results that are ready.

    HOW TO READ THE ANSWER. It has one shape on every call:

    - 'comments' empty and 'buffered_count' above 0: the comments wait for
      the next processing window. Tell the user, and call this tool again
      with the same comments after 'seconds_until_next_processing' seconds.
    - 'comments' filled: a window's results. Bots, spam and commercial
      comments are already out, counted in 'moderation.removal_breakdown'.
      Each comment has a 'sentiment_label' (Toxic, Negative, Neutral,
      Positive, Saccharine) and a 'composite_score'. A window is delivered
      once, so keep what arrives.
    - 'influence_comments': comments SentiSift's own disclosed persona wrote
      (Professional and Enterprise). Place them among 'comments' by
      'timestamp', each under its 'persona_display_name' unchanged.
    - 'intelligence': the crowd's themes and mood (Professional and
      Enterprise), else null. It can arrive with empty 'comments' when only
      votes changed.
    - 'message': empty unless the user has something to do, such as topping
      up a balance that cannot carry the queue.
    - 'status' is there only on a failure, as "error", with 'error' and a
      'docs_url' that names the fix.

    Only new comments are billed, when a window processes them: 'net_new' says
    how many this call added, 'comments_used' how many were billed.

    A call takes up to 50 comments on the Free tier and 10000 on paid tiers.
    SentiSift reads the article from its URL, so send no article text.
    """
    try:
        return _wire(_get_client().analyze(article_url=article_url, comments=comments))
    except SentiSiftError as err:
        return _failed("analyze_comments", err)


@mcp.tool
def get_balance() -> dict:
    """Return the current SentiSift balance, tier, usage counters, and subscription state.

    Fields of interest:
      - comment_balance: remaining comments across all active grants (FIFO consumed)
      - tier: 'free', 'starter', 'professional', or 'enterprise'
      - features: which capabilities the current key unlocks (moderate,
        intelligence, influence)
      - comment_grants: active allocations with expiry dates
      - subscription: billing state ('active', 'cancelled', 'past_due')
        or null for free-tier keys
      - influence_stats: Influence generation history (if feature enabled)

    Call this when the user asks about their balance, upcoming renewals,
    or whether a feature is available on their tier.
    """
    try:
        return _wire(_get_client().get_usage())
    except SentiSiftError as err:
        return _failed("get_balance", err)


@mcp.tool
def get_health() -> dict:
    """Check if the SentiSift service is ready to handle requests.

    Returns 'status' "ready" when the models are loaded, or "loading" during
    a cold start (usually 10-60 seconds after a restart), with 'progress'
    saying how many of them are in.

    Call this before a large batch analysis if response latency matters,
    or when diagnosing 'service appears slow' complaints. The
    analyze_comments tool handles transient loading states automatically
    with retries, so this is typically informational.
    """
    try:
        return _wire(_get_client().get_health())
    except SentiSiftError as err:
        return _failed("get_health", err)


@mcp.tool
def get_article_results(
    article_url: Annotated[
        str,
        "Full URL of the article to retrieve processed results for.",
    ],
) -> dict:
    """Read an article's moderated history and its queue.

    The answer has the shape analyze_comments answers: the history in
    'comments', SentiSift's own comments in 'influence_comments' and the queue
    in 'buffered_count'. It starts no processing and bills nothing.

    Use this when the user asks about an article whose comments were sent
    before, or how its discussion moved since the last analyze_comments call.
    An article this account never sent comments for answers status "error".
    """
    try:
        return _wire(_get_client().get_results(article_url=article_url))
    except SentiSiftError as err:
        return _failed("get_article_results", err)


# ----------------------------------------------------------------------
# Entry point
# ----------------------------------------------------------------------
def main() -> None:
    """Run the MCP server on stdio transport.

    Entry point for the `sentisift-mcp` console script. MCP-compatible
    AI hosts (Claude Desktop, Cursor, VS Code) launch this process and
    communicate with it over stdin/stdout using the MCP protocol.

    The SENTISIFT_API_KEY environment variable must be set before launch.
    The SDK's default exception message covers that case if the key is
    missing, which the host surfaces in its UI.
    """
    # Pre-flight: fail fast if the API key is missing so the host can
    # surface a clear message instead of letting every tool call fail
    # individually at request time.
    if not os.environ.get("SENTISIFT_API_KEY"):
        raise SystemExit(
            "SENTISIFT_API_KEY environment variable is not set. "
            "Get a free key at https://sentisift.com/pricing.html and add it to "
            "your MCP host's env config (see sentisift-mcp README)."
        )
    mcp.run()


if __name__ == "__main__":
    main()
