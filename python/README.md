# SentiSift Python SDK

Official Python client for the [SentiSift](https://sentisift.com) comment-moderation and intelligence API.

**What SentiSift does.** Send a batch of comments and an article, receive bot/spam flags, sentiment labels, commercial-content flags, and confidence scores. On paid tiers, also get crowd-level Intelligence (discussion themes, Omega Ratio) and interleaved Influence comments when a discussion skews negative.

## Install

```bash
pip install sentisift
```

Requires Python 3.9 or newer.

## Quick start

```python
from sentisift import SentiSift

client = SentiSift()  # reads SENTISIFT_API_KEY from env
result = client.analyze(
    article_url="https://example.com/article/1",
    comments=[
        {"text": "Great article, very informative!", "author": "alice", "time": "2026-04-18T10:00:00"},
        {"text": "This is wrong on so many levels.", "author": "bob", "time": "2026-04-18T10:05:00"},
    ],
)

for comment in result.comments:
    print(f"{comment.sentiment_label:<12} {comment.text}")
if result.buffered_count:
    print(f"{result.buffered_count} comments wait. Call again in {result.seconds_until_next_processing} seconds.")
print(f"Balance: {result.comment_balance} comments remaining")
```

The first call for an article queues its comments, so it prints how long they wait. Call again after that and the answer carries them. `client.wait_for_results(...)` takes the same arguments and does the waiting for you, which suits a script.

Get a free API key (1,000 comments, no credit card) at [sentisift.com/pricing](https://sentisift.com/pricing.html).

## Core concepts

- **One answer.** `analyze()` and `get_results()` answer one shape, `AnalyzeResponse`. A call queues its comments and answers at once: `comments` is empty and `buffered_count` says how many wait. The call after the next processing window carries that window's comments, once, so store them. `result.delivered` tells the two apart.
- **SentiSift's own comments.** On Professional and Enterprise, `influence_comments` holds the comments SentiSift's disclosed persona wrote. Merge them into `comments` by `timestamp` and show each under its `persona_display_name` unchanged.
- **The article.** Send `article_url` alone. SentiSift reads the article there.
- **Sending again is free.** SentiSift knows a comment by `(author, text, time)`. Send it again with its current likes and its votes are refreshed, with no second moderation and no charge.
- **URL normalization.** `https://example.com/a` and `https://EXAMPLE.COM/a/` are one article.

Full details: [sentisift.com/api-docs.html](https://sentisift.com/api-docs.html).

## Configuration

```python
client = SentiSift(
    api_key="sk_sentisift_...",            # or set SENTISIFT_API_KEY env var
    base_url="https://api.sentisift.com",  # or set SENTISIFT_BASE_URL env var
    timeout=30.0,                          # per-request timeout in seconds
    max_retries=3,                         # retries on 429 and 503
    user_agent="my-app/1.0",               # override default (keep version visible)
)
```

## Handling responses

```python
result = client.analyze(article_url=article_url, comments=comments)

# SentiSift's own comments have a list of their own. Draw the two in the order they were written.
for c in sorted(result.comments + result.influence_comments, key=lambda c: c.timestamp):
    render(c.text, c.sentiment_label, c.composite_score, author=c.persona_display_name or c.username)

# Intelligence comes on Professional and Enterprise.
if result.intelligence:
    print(result.intelligence.discussion_themes)
    print(f"Mood: {result.intelligence.omega_interpretation} ({result.intelligence.omega_ratio:+.2f})")

# Empty unless you have something to do, such as topping up.
if result.message:
    print(result.message)
```

## Upgrading from 0.1.x

Code written for 0.1.x runs unchanged. What it reads now has a new home, and each old name says so in a `DeprecationWarning`:

| 0.1.x | 0.2.0 |
|---|---|
| `result.status == "buffered"` or `"processed"` | `result.delivered`, false or true. `status` still answers the two words. |
| `isinstance(result, BufferedResponse)` | `not result.delivered`. Both classes stay, as kinds of `AnalyzeResponse`. |
| `result.threshold` | It answers `None`. A clock starts the processing, and `seconds_until_next_processing` reads it. |
| SentiSift's own comments inside `result.comments` | `result.influence_comments`. Merge the two by `timestamp`. |
| `result.total_comments`, `approved_comments`, `sentiment_distribution`, `languages` | The same keys of `result.summary`. |
| `article_text=`, `title=`, `tone=`, `source=`, `category=` | Accepted and not sent. SentiSift reads the article itself. |

## Error handling

Every SDK exception exposes the `docs_url` from the API response for self-service debugging.

```python
from sentisift import (
    SentiSiftError,
    SentiSiftAuthError,
    SentiSiftValidationError,
    SentiSiftRateLimitError,
    SentiSiftServiceLoadingError,
    SentiSiftNotFoundError,
    SentiSiftResponseError,
    SentiSiftServerError,
)

try:
    client.analyze(...)
except SentiSiftValidationError as err:
    print(f"Payload invalid: {err.message}")
    print(f"Docs: {err.docs_url}")      # deep link to the exact field row
    print(f"Request ID: {err.request_id}")
except SentiSiftRateLimitError as err:
    print(f"Rate limited. Retry in {err.retry_after}s.")
except SentiSiftAuthError:
    print("Invalid API key.")
except SentiSiftServiceLoadingError:
    print("Models still loading; try again shortly.")
except SentiSiftNotFoundError:
    print("Your account sent no comments for that article.")
except SentiSiftResponseError as err:
    print(f"This version cannot read the answer: {err}")  # pip install --upgrade sentisift
except SentiSiftError as err:
    print(f"Unexpected error: {err}")
```

The SDK automatically retries on HTTP 429 (respecting `Retry-After`) and HTTP 503 (models loading). You only see these exceptions if every retry attempt has been exhausted.

## Other endpoints

```python
# Balance, grants, subscription state, influence stats
usage = client.get_usage()
print(f"{usage.comment_balance} comments remaining on {usage.tier} tier")
for grant in usage.comment_grants:
    print(f"  {grant.comments_remaining}/{grant.comments_granted} expires {grant.expires_at}")

# An article's moderated history and its queue, in the same shape
result = client.get_results(article_url="https://example.com/article")

# Service readiness
health = client.get_health()
if health.status == "loading":
    client.wait_until_ready(timeout=60)
```

## Testing

```python
# In your tests, inject an httpx.Client for mocking
import httpx
import respx
from sentisift import SentiSift

@respx.mock
def test_my_integration():
    respx.post("https://api.sentisift.com/api/v1/analyze").mock(
        return_value=httpx.Response(200, json={...})
    )
    client = SentiSift(api_key="sk_test")
    result = client.analyze(...)
```

## Versioning

This SDK follows [semantic versioning](https://semver.org/). Before `1.0.0`, minor versions may include breaking changes (documented in [CHANGELOG.md](CHANGELOG.md)). Pin a version in production:

```
sentisift>=0.2,<0.3
```

## Links

- [API documentation (HTML)](https://sentisift.com/api-docs.html)
- [API documentation (Markdown)](https://sentisift.com/api-docs.md)
- [OpenAPI 3.1 spec](https://sentisift.com/openapi.json)
- [Pricing and signup](https://sentisift.com/pricing.html)
- [Dashboard](https://dashboard.sentisift.com)
- [Changelog](CHANGELOG.md)
- [Support](mailto:tom@sentisift.com)

## License

MIT. See [LICENSE](https://gitlab.com/pickel-fintech/sentisift-sdks/-/blob/main/LICENSE) (also mirrored at [GitHub](https://github.com/pickelfintech/sentisift-sdks/blob/main/LICENSE)). Use of the SentiSift API itself is governed by https://sentisift.com/terms.html.
