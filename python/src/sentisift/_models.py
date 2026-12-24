"""Pydantic models for SentiSift API request and response shapes.

The API's contract is https://sentisift.com/openapi.json, and ``contract/openapi.json``
in this repository is a copy of it. ``python/tests/test_contract.py`` holds every
model an analyze or results answer uses to that copy, field for field. Models use
``extra="allow"``, so a field the API adds never breaks an installed version.
"""
from __future__ import annotations

import warnings
from typing import Any, Dict, List, Literal, Optional

from pydantic import BaseModel, ConfigDict, Field

#: The stamp of the answer shapes these models read (``info["x-answer-shape"]`` of the contract).
CONTRACT_SHAPE = "91c6f29a5dc400d4"


def _deprecated(old: str, new: str, level: int = 3) -> None:
    """One DeprecationWarning at the caller's own line: ``level`` frames up from here."""
    warnings.warn(f"{old} is deprecated since sentisift 0.2.0. {new}", DeprecationWarning, stacklevel=level)


class _SentiSiftModel(BaseModel):
    """Base model allowing extra fields for forward compatibility."""

    model_config = ConfigDict(extra="allow", populate_by_name=True, protected_namespaces=())


class Comment(_SentiSiftModel):
    """Input comment structure passed to ``analyze``.

    You may send an article's full comment stream on every request. A comment
    SentiSift already holds costs nothing: its ``likes``, ``dislikes`` and reply
    fields are refreshed, and it is neither moderated nor billed again. Current
    votes keep the crowd's mood accurate.
    """

    text: str
    author: str
    time: str
    likes: Optional[int] = None
    dislikes: Optional[int] = None
    is_reply: Optional[bool] = None
    reply_to: Optional[str] = None


class ArticleMetadata(_SentiSiftModel):
    """Input article metadata for ``analyze``: the article's address and nothing else."""

    article_url: str


class ProcessedComment(_SentiSiftModel):
    """One comment of an answer: a reader's, or one SentiSift's disclosed persona wrote."""

    text: str
    username: str
    timestamp: str
    sentiment_label: str
    composite_score: float
    is_influence: bool
    sentiment_confidence: Optional[float] = None
    sentiment_polarity: Optional[float] = None
    language: Optional[str] = None
    author_disclosure: Optional[str] = None
    persona_display_name: Optional[str] = None


class RemovalBreakdown(_SentiSiftModel):
    bot_spam: int = 0
    commercial: int = 0
    negative_score: int = 0
    positive_score: int = 0


class ModerationAdvanced(_SentiSiftModel):
    """The three settings of the Advanced level."""

    block_bots: bool
    block_commercial: bool
    toxicity_level: str


class Moderation(_SentiSiftModel):
    """The moderation level an answer was made at, and what it removed."""

    mode: str
    total_analyzed: int
    total_approved: int
    total_removed: int
    removal_breakdown: RemovalBreakdown
    advanced: Optional[ModerationAdvanced] = None


class SentimentBalance(_SentiSiftModel):
    positive_mass: Optional[float] = None
    negative_mass: Optional[float] = None


class Intelligence(_SentiSiftModel):
    """Crowd-level analytics. Professional and Enterprise only."""

    discussion_themes: Optional[str] = None
    omega_ratio: Optional[float] = None
    omega_interpretation: Optional[str] = None
    accumulated_comments: Optional[int] = None
    sentiment_balance: Optional[SentimentBalance] = None
    sentiment_distribution: Optional[Dict[str, int]] = None


class VoteUpdates(_SentiSiftModel):
    """How many comments you sent before had their votes refreshed by this call."""

    buffer_rows_updated: int = 0
    accumulated_rows_updated: int = 0
    buffer_votes_unchanged: int = 0
    accumulated_votes_unchanged: int = 0


class AnalyzeResponse(_SentiSiftModel):
    """The one shape ``analyze`` and ``get_results`` answer.

    A call queues its comments and answers at once, so the first answer for an
    article has an empty ``comments`` and a ``buffered_count``. The call after the
    next processing window carries that window's comments, once. ``delivered``
    tells the two apart, and ``seconds_until_next_processing`` says when to call
    again.

    SentiSift's own comments (Professional and Enterprise) come in
    ``influence_comments``: merge them into ``comments`` by ``timestamp``, each
    under its ``persona_display_name`` unchanged.
    """

    request_id: str
    article_url: str
    submitted: int
    net_new: int
    comments: List[ProcessedComment]
    influence_comments: List[ProcessedComment]
    moderation: Moderation
    vote_updates: VoteUpdates
    buffered_count: int
    next_processing_at: str
    seconds_until_next_processing: int
    processing_interval_seconds: int
    comments_used: int
    comment_balance: int
    processing_time_ms: int
    message: str
    intelligence: Optional[Intelligence] = None
    model: Optional[str] = None
    model_version: Optional[str] = None
    comments_used_from_balance: Optional[int] = None
    comments_used_from_overage: Optional[int] = None
    overage_total_this_cycle: Optional[int] = None
    summary: Optional[Dict[str, Any]] = None
    influence_pending: Optional[bool] = None
    reason: Optional[str] = None

    @property
    def delivered(self) -> bool:
        """True when this answer carries a window's result or an article's history."""
        return bool(
            self.comments
            or self.influence_comments
            or self.intelligence
            or self.moderation.total_analyzed > 0
        )

    # What code written for 0.1.x reads. Each answers as it did and says what to read now.
    @property
    def status(self) -> str:
        """Deprecated: ``"processed"`` where ``delivered``, else ``"buffered"``."""
        _deprecated("result.status", "The API sends no status. Read result.delivered.")
        return "processed" if self.delivered else "buffered"

    @property
    def threshold(self) -> None:
        """Deprecated: always ``None``. Comments are processed by the clock, never by a count."""
        _deprecated("result.threshold", "Read result.seconds_until_next_processing.")

    def _from_summary(self, name: str) -> Any:
        _deprecated(f"result.{name}", f"Read result.summary[{name!r}].", level=4)
        return (self.summary or {}).get(name)

    @property
    def total_comments(self) -> Optional[int]:
        """Deprecated: ``summary["total_comments"]``."""
        return self._from_summary("total_comments")  # type: ignore[no-any-return]

    @property
    def approved_comments(self) -> Optional[int]:
        """Deprecated: ``summary["approved_comments"]``."""
        return self._from_summary("approved_comments")  # type: ignore[no-any-return]

    @property
    def sentiment_distribution(self) -> Optional[Dict[str, int]]:
        """Deprecated: ``summary["sentiment_distribution"]``."""
        return self._from_summary("sentiment_distribution")  # type: ignore[no-any-return]

    @property
    def languages(self) -> Optional[Dict[str, int]]:
        """Deprecated: ``summary["languages"]``."""
        return self._from_summary("languages")  # type: ignore[no-any-return]


class BufferedResponse(AnalyzeResponse):
    """Deprecated: an ``AnalyzeResponse`` whose ``delivered`` is false. Kept for ``isinstance``."""


class ProcessedResponse(AnalyzeResponse):
    """Deprecated: an ``AnalyzeResponse`` whose ``delivered`` is true. Kept for ``isinstance``."""


def read_answer(data: Dict[str, Any]) -> AnalyzeResponse:
    """The answer as the class 0.1.x code asks for by ``isinstance``."""
    answer = AnalyzeResponse.model_validate(data)
    return (ProcessedResponse if answer.delivered else BufferedResponse).model_validate(data)


class CommentGrant(_SentiSiftModel):
    id: int
    source: str
    comments_granted: int
    comments_remaining: int
    granted_at: str
    expires_at: Optional[str] = None


class Subscription(_SentiSiftModel):
    status: str
    plan: Optional[str] = None
    billing_interval: Optional[str] = None
    current_period_start: Optional[str] = None
    current_period_end: Optional[str] = None
    cancelled_at: Optional[str] = None


class InfluenceStats(_SentiSiftModel):
    total_comments_generated: int = 0
    articles_influenced: int = 0
    today_comments_generated: int = 0
    last_influence_at: Optional[str] = None
    avg_omega_improvement: Optional[float] = None


class UsageStats(_SentiSiftModel):
    today_requests: int = 0
    month_requests: int = 0
    total_requests: int = 0
    total_comments_analyzed: int = 0
    total_comments_billed: int = 0
    total_comments_purchased: int = 0
    avg_response_ms: Optional[int] = None


class UsageLimits(_SentiSiftModel):
    max_comments_per_request: int


class UsageFeatures(_SentiSiftModel):
    moderate: bool = True
    intelligence: bool = False
    influence: bool = False


class UsageResponse(_SentiSiftModel):
    """Balance, usage history, subscription state, and feature flags.

    Returned by ``client.get_usage()``.
    """

    status: Literal["success"]
    customer_name: str
    tier: str
    comment_balance: int
    usage: Optional[UsageStats] = None
    limits: Optional[UsageLimits] = None
    features: Optional[UsageFeatures] = None
    comment_grants: List[CommentGrant] = Field(default_factory=list)
    subscription: Optional[Subscription] = None
    influence_stats: Optional[InfluenceStats] = None


class Progress(_SentiSiftModel):
    """Model-loading progress reported by the health endpoint.

    Present on every health response (both ``"ready"`` and ``"loading"``).
    During load, ``current`` < ``total``; once ready, ``current == total``
    and ``scorer_name`` is ``"finalizing"``.
    """

    current: int
    total: int
    scorer_name: str


class HealthResponse(_SentiSiftModel):
    """Service readiness probe result.

    ``status`` is ``"ready"`` (HTTP 200) when models are loaded, or
    ``"loading"`` (HTTP 503) during startup. ``progress`` is a structured
    object with ``current``, ``total``, and ``scorer_name`` fields and is
    typically present on every response (use ``current/total`` to compute
    a 0.0-1.0 fraction yourself if needed). ``model_name``,
    ``model_version``, ``load_time``, and ``error`` are also present in
    the live response and are accessible via attribute access thanks to
    the base model's ``extra="allow"`` config.
    """

    status: str
    progress: Optional[Progress] = None
    model_name: Optional[str] = None
    model_version: Optional[str] = None
    load_time: Optional[float] = None
    error: Optional[str] = None


class SignupResponse(_SentiSiftModel):
    """Response from the free-signup endpoint. Exposed for integrators
    building custom signup flows. Normal use is via sentisift.com/pricing.html
    (Cloudflare Turnstile required).
    """

    status: Literal["success"]
    api_key: str
    tier: str
    comment_balance: int
    email_status: Optional[str] = None
    dashboard_url: Optional[str] = None


class ErrorResponse(_SentiSiftModel):
    """Error response shape. Raised as an exception by the SDK; exposed
    for callers who catch exceptions and want to inspect the raw body.
    """

    status: Literal["error"]
    error: str
    docs_url: Optional[str] = None
    request_id: Optional[str] = None
    retry_after: Optional[int] = None


__all__ = [
    "ArticleMetadata",
    "Comment",
    "ProcessedComment",
    "RemovalBreakdown",
    "ModerationAdvanced",
    "Moderation",
    "SentimentBalance",
    "Intelligence",
    "VoteUpdates",
    "BufferedResponse",
    "ProcessedResponse",
    "AnalyzeResponse",
    "CommentGrant",
    "Subscription",
    "InfluenceStats",
    "UsageStats",
    "UsageLimits",
    "UsageFeatures",
    "UsageResponse",
    "Progress",
    "HealthResponse",
    "SignupResponse",
    "ErrorResponse",
]
