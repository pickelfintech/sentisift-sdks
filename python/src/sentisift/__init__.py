"""Official Python client for the SentiSift comment-moderation and intelligence API.

SentiSift analyzes comment sections: filters bots, spam, and commercial content;
scores sentiment; reveals crowd-level themes; and on paid tiers adds constructive
Influence comments when a discussion skews negative.

Quick start:

    from sentisift import SentiSift

    client = SentiSift()  # reads SENTISIFT_API_KEY from env
    result = client.analyze(
        article_url="https://example.com/article",
        comments=[
            {"text": "Great article!", "author": "reader1", "time": "2026-03-28T10:00:00"},
        ],
    )
    for comment in result.comments:
        print(comment.sentiment_label, comment.text)
    if result.buffered_count:
        print(f"{result.buffered_count} wait. Call again in {result.seconds_until_next_processing} seconds.")

Full documentation: https://sentisift.com/api-docs.html
"""
from sentisift._client import SentiSift
from sentisift._errors import (
    SentiSiftError,
    SentiSiftAuthError,
    SentiSiftNotFoundError,
    SentiSiftRateLimitError,
    SentiSiftResponseError,
    SentiSiftServiceLoadingError,
    SentiSiftServerError,
    SentiSiftValidationError,
)
from sentisift._models import (
    CONTRACT_SHAPE,
    AnalyzeResponse,
    BufferedResponse,
    Comment,
    CommentGrant,
    HealthResponse,
    InfluenceStats,
    Intelligence,
    Moderation,
    ProcessedComment,
    ProcessedResponse,
    Progress,
    Subscription,
    UsageResponse,
    VoteUpdates,
)
from sentisift._version import __version__

__all__ = [
    "CONTRACT_SHAPE",
    "SentiSift",
    "SentiSiftError",
    "SentiSiftAuthError",
    "SentiSiftNotFoundError",
    "SentiSiftRateLimitError",
    "SentiSiftResponseError",
    "SentiSiftServiceLoadingError",
    "SentiSiftServerError",
    "SentiSiftValidationError",
    "AnalyzeResponse",
    "BufferedResponse",
    "ProcessedResponse",
    "Comment",
    "ProcessedComment",
    "Moderation",
    "Intelligence",
    "UsageResponse",
    "VoteUpdates",
    "CommentGrant",
    "Subscription",
    "InfluenceStats",
    "HealthResponse",
    "Progress",
    "__version__",
]
