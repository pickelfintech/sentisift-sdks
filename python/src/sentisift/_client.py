"""Main SentiSift client. Synchronous HTTP via httpx.

Automatic retries on HTTP 429 (rate-limit, honors Retry-After) and HTTP 503
(service loading). Typed responses via Pydantic. User-Agent identifies the
SDK version for our usage analytics.
"""
from __future__ import annotations

import json
import logging
import os
import platform
import time
import warnings
from typing import Any, Callable, Dict, Iterable, List, Mapping, Optional, TypeVar, Union

import httpx
from pydantic import ValidationError

from sentisift._errors import (
    SentiSiftAuthError,
    SentiSiftError,
    SentiSiftNotFoundError,
    SentiSiftRateLimitError,
    SentiSiftResponseError,
    SentiSiftServerError,
    SentiSiftServiceLoadingError,
    SentiSiftValidationError,
)
from sentisift._models import (
    AnalyzeResponse,
    Comment,
    HealthResponse,
    UsageResponse,
    read_answer,
)
from sentisift._version import __version__

DEFAULT_BASE_URL = "https://api.sentisift.com"
DEFAULT_TIMEOUT = 30.0
DEFAULT_MAX_RETRIES = 3
DEFAULT_SERVICE_LOADING_RETRY_DELAY = 10.0
DEFAULT_USER_AGENT = f"sentisift-python/{__version__} python/{platform.python_version()}"

# Module-level logger. Callers can attach handlers and set the level on the
# `sentisift` logger to see SDK diagnostics (retry attempts, malformed
# responses, etc.). By default the logger emits nothing (no handler); this
# keeps the SDK quiet for customers who don't configure logging.
logger = logging.getLogger("sentisift")

_Answer = TypeVar("_Answer")


class SentiSift:
    """Synchronous client for the SentiSift API.

    Args:
        api_key: Your API key. If omitted, read from the ``SENTISIFT_API_KEY``
            environment variable. Get one at https://sentisift.com/pricing.html.
        base_url: Override the API base URL. If omitted, read from the
            ``SENTISIFT_BASE_URL`` environment variable, else the production endpoint.
        timeout: Per-request timeout in seconds. Defaults to 30.
        max_retries: Retries on 429 and 503 responses. Defaults to 3. Set to 0
            to disable retries entirely.
        user_agent: Override the default User-Agent. Prefer extending rather
            than replacing so our SDK version stays identifiable in your logs.

    Example:
        >>> from sentisift import SentiSift
        >>> client = SentiSift()
        >>> result = client.analyze(
        ...     article_url="https://example.com/article/1",
        ...     comments=[
        ...         {"text": "Great piece!", "author": "alice", "time": "2026-04-18T10:00:00"},
        ...     ],
        ... )
        >>> result.delivered, result.buffered_count
        (False, 1)
    """

    def __init__(
        self,
        api_key: Optional[str] = None,
        *,
        base_url: Optional[str] = None,
        timeout: float = DEFAULT_TIMEOUT,
        max_retries: int = DEFAULT_MAX_RETRIES,
        user_agent: Optional[str] = None,
        http_client: Optional[httpx.Client] = None,
    ) -> None:
        resolved_key = api_key or os.environ.get("SENTISIFT_API_KEY", "")
        if not resolved_key:
            raise SentiSiftAuthError(
                "API key not provided. Pass api_key=... to SentiSift() or set "
                "the SENTISIFT_API_KEY environment variable. Get a free key at "
                "https://sentisift.com/pricing.html",
                docs_url="https://sentisift.com/api-docs.html#authentication",
            )
        self._api_key = resolved_key
        self._base_url = (base_url or os.environ.get("SENTISIFT_BASE_URL") or DEFAULT_BASE_URL).rstrip("/")
        self._timeout = timeout
        self._max_retries = max(0, max_retries)
        self._user_agent = user_agent or DEFAULT_USER_AGENT
        self._owns_client = http_client is None
        self._http = http_client or httpx.Client(timeout=timeout)

    def __enter__(self) -> "SentiSift":
        return self

    def __exit__(self, exc_type: object, exc: object, tb: object) -> None:
        self.close()

    def close(self) -> None:
        """Close the underlying HTTP client if we created it."""
        if self._owns_client:
            self._http.close()

    # ------------------------------------------------------------------
    # Primary endpoint
    # ------------------------------------------------------------------
    def analyze(
        self,
        *,
        article_url: str,
        comments: Iterable[Union[Comment, Mapping[str, Any]]],
        article_text: Optional[str] = None,
        title: Optional[str] = None,
        tone: Optional[str] = None,
        source: Optional[str] = None,
        category: Optional[str] = None,
    ) -> AnalyzeResponse:
        """Send a batch of comments and take whatever is ready for the article.

        SentiSift queues the new comments and answers at once, so the first answer
        for an article has an empty ``comments`` and a ``buffered_count``. The call
        after the next processing window carries that window's comments, once, so
        store them. You are billed for the comments a window processed, and
        sending a comment again with new votes is free.

        Args:
            article_url: Full URL of the article. SentiSift reads the article there.
            comments: Iterable of ``Comment`` instances or equivalent dicts.
                Each needs ``text``, ``author``, and ``time``.
            article_text, title, tone, source, category: Deprecated since 0.2.0.
                Accepted and never sent, since the API reads the article itself.

        Returns:
            ``AnalyzeResponse``. Its ``delivered`` is true where a window's result
            arrived, and ``seconds_until_next_processing`` says when to call again.

        Raises:
            SentiSiftValidationError: Payload failed server validation (HTTP 400).
            SentiSiftAuthError: API key invalid (HTTP 401).
            SentiSiftRateLimitError: Rate limit exceeded after retries (HTTP 429).
            SentiSiftServiceLoadingError: Models still loading after retries (HTTP 503).
            SentiSiftServerError: Server-side failure (HTTP 5xx).
            SentiSiftResponseError: The answer is not one this version reads.
        """
        ignored = [
            name
            for name, value in (
                ("article_text", article_text),
                ("title", title),
                ("tone", tone),
                ("source", source),
                ("category", category),
            )
            if value is not None
        ]
        if ignored:
            warnings.warn(
                f"{', '.join(ignored)}: accepted and not sent since sentisift 0.2.0. SentiSift reads the "
                "article from article_url itself.",
                DeprecationWarning,
                stacklevel=2,
            )
        serialized_comments: List[Dict[str, Any]] = []
        for c in comments:
            if isinstance(c, Comment):
                serialized_comments.append(c.model_dump(exclude_none=True))
            else:
                serialized_comments.append(dict(c))

        body = {"metadata": {"article_url": article_url}, "comments": serialized_comments}
        return _read(read_answer, self._request("POST", "/api/v1/analyze", json_body=body))

    def wait_for_results(
        self,
        *,
        article_url: str,
        comments: Iterable[Union[Comment, Mapping[str, Any]]],
        max_wait_seconds: float = 3600.0,
        min_sleep_seconds: float = 1.0,
        max_sleep_seconds: float = 300.0,
    ) -> AnalyzeResponse:
        """Send a batch and wait until a processing window delivers it.

        Calls ``analyze``, sleeps ``seconds_until_next_processing`` and calls again
        with the same comments, which are free to send again. It blocks the thread,
        so it suits scripts. A web application calls ``analyze`` on its own clock.

        Args:
            article_url, comments: As in ``analyze``.
            max_wait_seconds: The most this method blocks. Default one hour.
            min_sleep_seconds: The least it sleeps between two calls.
            max_sleep_seconds: The most it sleeps between two calls.

        Returns:
            The first ``AnalyzeResponse`` whose ``delivered`` is true.

        Raises:
            TimeoutError: No window delivered within ``max_wait_seconds``.
            SentiSiftError: The answer's ``message`` says the queue cannot be
                processed (a balance under the queue), so waiting changes nothing.
        """
        deadline = time.monotonic() + max_wait_seconds
        batch = list(comments)
        while True:
            result = self.analyze(article_url=article_url, comments=batch)
            if result.delivered:
                return result
            if result.message:
                raise SentiSiftError(result.message, request_id=result.request_id)
            remaining = deadline - time.monotonic()
            if remaining <= 0:
                raise TimeoutError(
                    f"No processing window delivered within {max_wait_seconds:g} seconds: "
                    f"{result.buffered_count} comments wait, and the next window is in "
                    f"{result.seconds_until_next_processing} seconds."
                )
            hinted = float(result.seconds_until_next_processing)
            sleep_for = min(max(min_sleep_seconds, min(max_sleep_seconds, hinted)), remaining)
            logger.debug("sentisift: %d comments wait, sleeping %.1fs", result.buffered_count, sleep_for)
            time.sleep(sleep_for)

    # ------------------------------------------------------------------
    # Supporting endpoints
    # ------------------------------------------------------------------
    def get_usage(self) -> UsageResponse:
        """Return current balance, usage counters, grants, and subscription state.

        Returns:
            ``UsageResponse`` with all account fields.
        """
        return _read(UsageResponse.model_validate, self._request("GET", "/api/v1/usage"))

    def get_results(self, *, article_url: str) -> AnalyzeResponse:
        """Read an article's moderated history and its queue. It sends and bills nothing.

        Args:
            article_url: Full URL of the article.

        Returns:
            ``AnalyzeResponse``: the history in ``comments``, the queue in
            ``buffered_count``.

        Raises:
            SentiSiftNotFoundError: Your account sent no comments for that article.
        """
        data = self._request(
            "GET",
            "/api/v1/results",
            params={"article_url": article_url},
        )
        return _read(read_answer, data)

    def get_health(self) -> HealthResponse:
        """Return service readiness. ``status`` is ``"ready"`` or ``"loading"``.

        Useful for startup probes. Unlike the other endpoints this does not
        require authentication and does not trigger the SDK's automatic
        service-loading retry (you get the raw 503 as a HealthResponse with
        status="loading").
        """
        # Health intentionally bypasses retry-on-503 so callers can see the
        # current loading state. We still parse the body as HealthResponse.
        url = f"{self._base_url}/api/v1/health"
        response = self._http.get(url, headers={"User-Agent": self._user_agent})
        try:
            data = response.json()
        except (ValueError, json.JSONDecodeError) as parse_err:
            # Fallback: the health probe is an informational endpoint. If the
            # API returns malformed JSON we surface status="unknown" rather
            # than raising, so a customer's startup probe does not crash on
            # a transient proxy error. Logged for visibility.
            logger.warning(
                "sentisift.health: malformed JSON body (HTTP %s, body=%r, err=%s); "
                "returning status='unknown'",
                response.status_code,
                response.text[:200],
                parse_err,
            )
            data = {"status": "unknown"}
        return _read(HealthResponse.model_validate, data)

    def wait_until_ready(self, *, timeout: float = 60.0, poll_interval: float = 2.0) -> None:
        """Block until ``get_health()`` returns ``status="ready"``.

        Useful at application startup after a cold deploy.

        Args:
            timeout: Maximum seconds to wait.
            poll_interval: Seconds between health checks.

        Raises:
            SentiSiftServiceLoadingError: If the service is still loading
                after ``timeout`` seconds.
        """
        deadline = time.monotonic() + timeout
        while time.monotonic() < deadline:
            health = self.get_health()
            if health.status == "ready":
                return
            time.sleep(poll_interval)
        raise SentiSiftServiceLoadingError(
            f"Service still loading after {timeout}s",
            docs_url="https://sentisift.com/api-docs.html#errors",
        )

    # ------------------------------------------------------------------
    # Internal
    # ------------------------------------------------------------------
    def _request(
        self,
        method: str,
        path: str,
        *,
        json_body: Optional[Dict[str, Any]] = None,
        params: Optional[Dict[str, Any]] = None,
    ) -> Dict[str, Any]:
        url = f"{self._base_url}{path}"
        headers = {
            "X-API-Key": self._api_key,
            "User-Agent": self._user_agent,
            "Accept": "application/json",
        }
        if json_body is not None:
            headers["Content-Type"] = "application/json"

        attempt = 0
        while True:
            response = self._http.request(
                method,
                url,
                headers=headers,
                json=json_body,
                params=params,
            )
            # Success path.
            if response.status_code == 200:
                return _safe_json(response)

            # Retryable cases: 429 (rate limit) and 503 (models loading).
            if response.status_code == 429 and attempt < self._max_retries:
                retry_after = _parse_retry_after(response)
                logger.info(
                    "sentisift: HTTP 429 on %s, retrying in %.1fs (attempt %d/%d)",
                    path, retry_after, attempt + 1, self._max_retries,
                )
                time.sleep(max(retry_after, 1.0))
                attempt += 1
                continue
            if response.status_code == 503 and attempt < self._max_retries:
                logger.info(
                    "sentisift: HTTP 503 on %s (models loading), retrying in %.1fs (attempt %d/%d)",
                    path, DEFAULT_SERVICE_LOADING_RETRY_DELAY, attempt + 1, self._max_retries,
                )
                time.sleep(DEFAULT_SERVICE_LOADING_RETRY_DELAY)
                attempt += 1
                continue

            # Terminal error path: map to a typed exception.
            raise _build_exception(response)


def _read(model: Callable[[Any], _Answer], data: Any) -> _Answer:
    """The answer as its model, or a ``SentiSiftResponseError`` that says what to do."""
    try:
        return model(data)
    except ValidationError as unread:
        first = unread.errors()[0]
        held = data if isinstance(data, dict) else {}
        raise SentiSiftResponseError(
            f"sentisift {__version__} cannot read this answer of the API: "
            f"{'.'.join(str(step) for step in first['loc']) or 'the body'}: {first['msg']} "
            f"({unread.error_count()} in all). Upgrade sentisift: pip install --upgrade sentisift",
            status_code=200,
            docs_url="https://sentisift.com/api-docs.html#response-format",
            request_id=held.get("request_id"),
            response_body=held,
        ) from unread


def _safe_json(response: httpx.Response) -> Dict[str, Any]:
    try:
        return response.json()  # type: ignore[no-any-return]
    except json.JSONDecodeError as decode_err:
        raise SentiSiftServerError(
            f"Malformed JSON from API (HTTP {response.status_code}): "
            f"{response.text[:200]!r}",
            status_code=response.status_code,
        ) from decode_err


def _parse_retry_after(response: httpx.Response) -> float:
    header_value = response.headers.get("Retry-After")
    if header_value:
        try:
            return float(header_value)
        except ValueError:
            # Fallback: Retry-After can legitimately be an HTTP-date
            # instead of seconds. We do not parse dates here; instead we
            # fall through to the JSON body or the default delay. Logged
            # because a non-integer header from our own API would be a bug.
            logger.warning(
                "sentisift: unparseable Retry-After header value %r; "
                "falling back to body.retry_after or default delay",
                header_value,
            )
    body = _safe_json_or_empty(response)
    retry_after = body.get("retry_after")
    if isinstance(retry_after, (int, float)):
        return float(retry_after)
    return DEFAULT_SERVICE_LOADING_RETRY_DELAY


def _safe_json_or_empty(response: httpx.Response) -> Dict[str, Any]:
    try:
        parsed = response.json()
    except (json.JSONDecodeError, ValueError) as parse_err:
        # Used only when we are already constructing an exception from a
        # non-200 response and want to read the body best-effort. Returning
        # {} is the right answer (the caller uses .get()), but we log at
        # debug level in case this is the tip of a larger issue.
        logger.debug(
            "sentisift: could not decode response body as JSON (HTTP %s, err=%s)",
            response.status_code, parse_err,
        )
        return {}
    return parsed if isinstance(parsed, dict) else {}


def _build_exception(response: httpx.Response) -> SentiSiftError:
    body = _safe_json_or_empty(response)
    message = body.get("error") or f"HTTP {response.status_code}: {response.text[:200]}"
    common: Dict[str, Any] = {
        "status_code": response.status_code,
        "docs_url": body.get("docs_url"),
        "request_id": body.get("request_id"),
        "response_body": body,
    }
    if response.status_code == 400:
        return SentiSiftValidationError(message, **common)
    if response.status_code == 401:
        return SentiSiftAuthError(message, **common)
    if response.status_code == 404:
        return SentiSiftNotFoundError(message, **common)
    if response.status_code == 429:
        return SentiSiftRateLimitError(
            message,
            retry_after=int(_parse_retry_after(response)),
            **common,
        )
    if response.status_code == 503:
        return SentiSiftServiceLoadingError(message, **common)
    return SentiSiftServerError(message, **common)
