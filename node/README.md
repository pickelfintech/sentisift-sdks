# @sentisift/client

Official TypeScript/JavaScript client for the [SentiSift](https://sentisift.com) comment-moderation and intelligence API.

**What SentiSift does.** Send a batch of comments and an article, receive bot/spam flags, sentiment labels, commercial-content flags, and confidence scores. On paid tiers, also get crowd-level Intelligence (discussion themes, Omega Ratio) and interleaved Influence comments when a discussion skews negative.

## Install

```bash
npm install @sentisift/client
# or
pnpm add @sentisift/client
# or
yarn add @sentisift/client
```

Requires Node.js 18 or newer (native `fetch`). Works in TypeScript and plain JavaScript.

## Quick start

```typescript
import { SentiSift } from "@sentisift/client";

const client = new SentiSift();  // reads SENTISIFT_API_KEY from env

const result = await client.analyze({
  articleUrl: "https://example.com/article/1",
  comments: [
    { text: "Great article!", author: "alice", time: "2026-04-18T10:00:00" },
    { text: "This is wrong.", author: "bob", time: "2026-04-18T10:05:00" },
  ],
});

for (const c of result.comments) {
  console.log(`${c.sentiment_label.padEnd(12)} ${c.text}`);
}
if (result.buffered_count) {
  console.log(`${result.buffered_count} comments wait. Call again in ${result.seconds_until_next_processing} seconds.`);
}
console.log(`Balance: ${result.comment_balance} comments`);
```

The first call for an article queues its comments, so it prints how long they wait. Call again after that and the answer carries them. `client.waitForResults(...)` takes the same input and does the waiting for you, which suits a script.

Get a free API key (1,000 comments, no credit card) at [sentisift.com/pricing](https://sentisift.com/pricing.html).

## Core concepts

- **One answer.** `analyze()` and `getResults()` answer one shape, `AnalyzeResponse`. A call queues its comments and answers at once: `comments` is empty and `buffered_count` says how many wait. The call after the next processing window carries that window's comments, once, so store them. `result.delivered` tells the two apart.
- **SentiSift's own comments.** On Professional and Enterprise, `influence_comments` holds the comments SentiSift's disclosed persona wrote. Merge them into `comments` by `timestamp` and show each under its `persona_display_name` unchanged.
- **The article.** Send `articleUrl` alone. SentiSift reads the article there.
- **Sending again is free.** SentiSift knows a comment by its author, text and time. Send it again with its current likes and its votes are refreshed, with no second moderation and no charge.
- **URL normalization.** `https://example.com/a` and `https://EXAMPLE.COM/a/` are one article.

Full details: [sentisift.com/api-docs.html](https://sentisift.com/api-docs.html).

## Configuration

```typescript
const client = new SentiSift({
  apiKey: "sk_sentisift_...",              // or set SENTISIFT_API_KEY env
  baseUrl: "https://api.sentisift.com",    // or set SENTISIFT_BASE_URL env
  timeoutMs: 30000,                        // per-request timeout
  maxRetries: 3,                           // retries on 429 and 503
  userAgent: "my-app/1.0",                 // override default
  fetch: customFetch,                      // inject mocks in tests
});
```

## Handling responses

```typescript
const result = await client.analyze({ articleUrl, comments });

// SentiSift's own comments have a list of their own. Draw the two in the order they were written.
const thread = [...result.comments, ...result.influence_comments].sort((a, b) =>
  a.timestamp.localeCompare(b.timestamp),
);
for (const c of thread) {
  render(c.text, c.sentiment_label, c.composite_score, c.persona_display_name ?? c.username);
}

// Intelligence comes on Professional and Enterprise.
if (result.intelligence) {
  console.log(result.intelligence.discussion_themes);
  console.log(`Mood: ${result.intelligence.omega_interpretation}`);
}

// Empty unless you have something to do, such as topping up.
if (result.message) console.log(result.message);
```

## Upgrading from 0.1.x

Code written for 0.1.x compiles and runs unchanged. What it reads now has a new home:

| 0.1.x | 0.2.0 |
|---|---|
| `result.status === "buffered"` or `"processed"` | `result.delivered`, false or true. `status` still answers the two words. |
| The types `BufferedResponse` and `ProcessedResponse` | `AnalyzeResponse`. Both names stay as aliases of it. |
| `result.threshold` | It reads `undefined`. A clock starts the processing, and `seconds_until_next_processing` reads it. |
| SentiSift's own comments inside `result.comments` | `result.influence_comments`. Merge the two by `timestamp`. |
| `articleText`, `title`, `tone`, `source`, `category` | Accepted and not sent. SentiSift reads the article itself. |

`delivered` and `status` are laid on the answer by this package and stay out of `JSON.stringify(result)`, which is the API's own body.

## Error handling

Every SDK exception exposes `docsUrl` from the API response, deep-linked to the exact field or section.

```typescript
import {
  SentiSiftError,
  SentiSiftAuthError,
  SentiSiftValidationError,
  SentiSiftRateLimitError,
  SentiSiftServiceLoadingError,
  SentiSiftNotFoundError,
} from "@sentisift/client";

try {
  await client.analyze({ articleUrl, comments });
} catch (err) {
  if (err instanceof SentiSiftValidationError) {
    console.log(`Payload invalid: ${err.message}`);
    console.log(`Docs: ${err.docsUrl}`);       // e.g. ...#request-format-comment-author
    console.log(`Request ID: ${err.requestId}`);
  } else if (err instanceof SentiSiftRateLimitError) {
    console.log(`Rate limited. Retry in ${err.retryAfter}s.`);
  } else if (err instanceof SentiSiftAuthError) {
    console.log("Invalid API key.");
  } else if (err instanceof SentiSiftServiceLoadingError) {
    console.log("Models still loading.");
  } else if (err instanceof SentiSiftNotFoundError) {
    console.log("Your account sent no comments for that article.");
  } else if (err instanceof SentiSiftError) {
    console.log(`Unexpected error: ${err.message}`);
  } else {
    throw err;
  }
}
```

The SDK automatically retries on HTTP 429 (respecting `Retry-After`) and HTTP 503 (models loading). You only see these exceptions after every retry has been exhausted.

## Other endpoints

```typescript
// Balance, grants, subscription state, influence stats
const usage = await client.getUsage();
console.log(`${usage.comment_balance} comments on ${usage.tier} tier`);

// An article's moderated history and its queue, in the same shape
const result = await client.getResults({ articleUrl: "https://example.com/a" });

// Service readiness
const health = await client.getHealth();
if (health.status === "loading") {
  await client.waitUntilReady({ timeoutMs: 60000 });
}
```

## Versioning

Follows [semantic versioning](https://semver.org/). Before `1.0.0`, minor versions may include breaking changes (documented in [CHANGELOG.md](CHANGELOG.md)). Pin a version in production:

```json
"@sentisift/client": "^0.2.0"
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
