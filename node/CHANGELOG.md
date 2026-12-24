# Changelog

All notable changes to the `@sentisift/client` Node SDK are documented here.

This project follows [Semantic Versioning](https://semver.org/). Before 1.0.0, minor-version bumps may include breaking changes; patch versions are always backward-compatible.

## [0.2.0] - 2026-12-24

Upgrade from any 0.1.x. From 25 May 2026 the API's answer carries no `status`, so with 0.1.x `result.status` reads `undefined` and code written from the README draws nothing.

### Fixed

- The types and the client read the API's answer again: one `AnalyzeResponse` with every field https://sentisift.com/openapi.json names. A test holds each interface to a copy of that file, member for member.
- `SDK_VERSION`, and with it the User-Agent, says the package's own version. 0.1.4 said 0.1.3.

### Changed

- SentiSift's own comments arrive in `result.influence_comments`. Code that draws `result.comments` alone draws no enhancement comment until it merges the two by `timestamp`.
- `articleText`, `title`, `tone`, `source` and `category` are accepted and not sent. The API reads the article from `articleUrl`.
- A 404 throws `SentiSiftNotFoundError`, a kind of `SentiSiftServerError`, so a check written for 0.1.x still catches it.
- This release carries no build-provenance attestation. npm takes one only from GitLab's own runners, and the publishing job runs on ours.

### Added

- `result.delivered`: true when the answer carries a processing window's result or an article's history.
- `waitForResults()`: sends a batch and waits, by the server's own clock, until a window delivers it.
- `VoteUpdates` and `Comment.reply_to`, and `SENTISIFT_BASE_URL` where no `baseUrl` is passed.

### Deprecated

- `result.status`, `BufferedResponse` and `ProcessedResponse`. Each still works. The README's "Upgrading from 0.1.x" names what to read.

## [0.1.4] - 2026-07-18

### Changed

- Publishing moved to npm **trusted publishing (OIDC)** in CI instead of a long-lived token; releases now ship with build provenance. No code changes in this release.

## [0.1.3] - 2026-04-19

### Changed

- Switched the SDK license from a custom proprietary license to standard **MIT** (matches industry default for B2B API client libraries: Stripe, OpenAI, Anthropic, Twilio, etc.). The SentiSift API service itself is unchanged and remains governed by https://sentisift.com/terms.html. No code changes in this release.

## [0.1.2] - 2026-04-18

### Changed

- `package.json` `repository.url` now points at the new public repo: https://gitlab.com/pickel-fintech/sentisift-sdks (was: a private repo URL that returned 404 for visitors clicking through from npm). No code changes.

## [0.1.1] - 2026-04-18

### Fixed

- `getHealth()` returned a typed object whose `progress` field was declared as `number` but the live API returns a structured `{current, total, scorer_name}` object. Replaced with a new `Progress` interface and added the previously-undeclared `model_name`, `model_version`, `load_time`, and `error` fields so they are typed first-class on `HealthResponse`. Index signature retained for forward compatibility.

## [0.1.0] - 2026-04-18

### Added

- First public release.
- `SentiSift` client with automatic retries on HTTP 429 (honors `Retry-After`) and 503 (models loading).
- `analyze()`: submit a batch of comments plus article metadata; returns a typed `BufferedResponse | ProcessedResponse` discriminated union.
- `getUsage()`: balance, grants, subscription state, feature flags, influence stats.
- `getResults()`: retrieve already-processed results for an article URL.
- `getHealth()` and `waitUntilReady()` for service readiness probing.
- Typed exception hierarchy (`SentiSiftError`, `SentiSiftAuthError`, `SentiSiftValidationError`, `SentiSiftRateLimitError`, `SentiSiftServiceLoadingError`, `SentiSiftServerError`) with `docsUrl` and `requestId` exposed on every instance.
- Full TypeScript types for request and response shapes with index signatures for forward compatibility.
- Dual-module build (CJS + ESM) via tsup.
- User-Agent header identifies the SDK version for API-side analytics.
- Unit tests via vitest covering success paths, error paths, retries, and header propagation.
