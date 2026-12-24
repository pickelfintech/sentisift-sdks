# SDK Overview

Current state of the SentiSift client SDKs in this repository (`pickel-fintech/sentisift-sdks`). The full SentiSift API service lives in a separate, private repository.

**Last updated:** 2026-12-24

## Published versions

| Package | Version | Registry | Status |
|---|---|---|---|
| `sentisift` (Python SDK) | 0.2.0 | https://pypi.org/project/sentisift/ | MIT. 0.1.0 to 0.1.4 are yanked: they cannot read the API's answers. |
| `@sentisift/client` (Node SDK) | 0.2.0 | https://www.npmjs.com/package/@sentisift/client | MIT. 0.1.0 to 0.1.4 are deprecated: their types describe an answer the API ended on 25 May 2026. |
| `sentisift-mcp` (MCP server) | 0.2.0 | https://pypi.org/project/sentisift-mcp/ | MIT. 0.1.0 is yanked. |

## Endpoint coverage matrix

SDK methods and MCP tools that map to API endpoints. When a new endpoint is added to the API, this table and every listed artifact must be updated in the same commit.

| API endpoint | Python method | Node method | MCP tool | Covered |
|---|---|---|---|---|
| `POST /api/v1/analyze` | `client.analyze(...)` | `client.analyze(...)` | `analyze_comments` | Yes |
| `GET /api/v1/usage` | `client.get_usage()` | `client.getUsage()` | `get_balance` | Yes |
| `GET /api/v1/results` | `client.get_results(...)` | `client.getResults(...)` | `get_article_results` | Yes |
| `GET /api/v1/health` | `client.get_health()`, `client.wait_until_ready()` | `client.getHealth()`, `client.waitUntilReady()` | `get_health` | Yes |
| `GET /api/v1/plans` | Not exposed | Not exposed | Not exposed | Deliberately skipped (public, low-traffic, only the pricing page uses it) |
| `POST /api/v1/billing/signup` | Not exposed | Not exposed | Not exposed | Human-only (Cloudflare Turnstile blocks programmatic use) |
| `POST /api/v1/billing/handshake` | Not exposed | Not exposed | Not exposed | Browser-only (Tranzila Hosted Fields required) |
| `POST /api/v1/billing/complete` | Not exposed | Not exposed | Not exposed | Browser-only |
| `POST /api/v1/billing/paypal-subscribe` | Not exposed | Not exposed | Not exposed | Browser-only (PayPal JS SDK required) |

Every package reads one contract, `contract/openapi.json`, a byte copy of https://sentisift.com/openapi.json (`RELEASE_RUNBOOK.md`, "The contract").

If you add a new customer-facing endpoint to the API, update all three artifacts in the same commit and add a row here. The MCP server is a thin wrapper over the Python SDK: bumping the Python SDK version automatically makes the new method available for the MCP server to expose (you still need to add the `@mcp.tool` decorator explicitly).

## Supported platforms

| Package | Minimum | Tested on |
|---|---|---|
| `sentisift` (Python) | 3.9 | 3.9, 3.10, 3.11, 3.12 |
| `@sentisift/client` (Node) | 18 | 18 (LTS), 20 (LTS) |
| `sentisift-mcp` | Python 3.10 | 3.10, 3.11, 3.12, 3.13 (MCP protocol requires 3.10+) |

## Dependencies

| Package | Runtime dependencies | Rationale |
|---|---|---|
| `sentisift` | `httpx`, `pydantic` | Modern HTTP, typed responses. sync+async in one lib. |
| `@sentisift/client` | (none - built-in `fetch`) | Zero runtime dependencies on Node 18+. |
| `sentisift-mcp` | `fastmcp`, `sentisift` | Thin wrapper. All HTTP and retries delegated to the Python SDK. |

## Known divergences (artifacts vs API)

- `analyze` and `get_results`: none. Tests hold every model and type to the contract, field for field.
- `get_usage` and `get_health`: hand-written models that no test holds to the contract yet.

## Release history

### 0.2.0 (2026-12-24)

The three packages read the API's answers again. From 25 May 2026 the Python SDK refused every `analyze` and `get_results` answer, the MCP server's two main tools failed with it, and the Node types described an answer the API no longer sent. One `AnalyzeResponse` replaces the two old shapes, code written for 0.1.x keeps running, and tests hold every package to the contract. The Python SDK's 0.1.0 to 0.1.4 are yanked on PyPI since that day, each with a reason that names 0.2.0, and the Node SDK's 0.1.0 to 0.1.4 are deprecated on npm in the same words.

### 0.1.4 (Python and MCP 2026-10-18, Node 2026-07-18)

Python and MCP: every runtime dependency stops below its next major. Node: publishing by OIDC. No code changes.

### 0.1.3 (2026-04-19)

License switch: SDK source code is now MIT-licensed (was custom proprietary in 0.1.2 and earlier). Aligns with industry default for B2B API client libraries (Stripe, OpenAI, Anthropic, Twilio). Removes evaluation friction for corporate procurement filters and improves directory scores (Glama, etc.). The API service itself is unchanged and remains governed by sentisift.com/terms.html.

### 0.1.2 (2026-04-18)

First release from the new public `pickel-fintech/sentisift-sdks` repo (the SDKs were split out of the private monorepo). Only change: package metadata `Repository` URL now points at the public repo so PyPI/npm "Repository" links work for visitors. No functional changes to any of the three packages.

### 0.1.1 (2026-04-18)

Patch release fixing a `HealthResponse.progress` schema mismatch in both Python and Node SDKs. The live API returns `progress` as a structured `{current, total, scorer_name}` object; both SDKs incorrectly modeled it as a single number, causing `get_health()` / `getHealth()` to crash with a validation error. Also added the previously-undeclared `model_name`, `model_version`, `load_time`, and `error` fields as typed first-class fields. MCP server bumped to require the fixed Python SDK (`sentisift>=0.1.1`).

### 0.1.0 (2026-04-18) — yanked

First public release for all three packages. Python and Node SDKs cover the four customer endpoints with retries, typed exceptions, and typed responses. MCP server exposes those same endpoints as four MCP tools (`analyze_comments`, `get_balance`, `get_health`, `get_article_results`). Yanked from PyPI on 2026-04-18 for the `HealthResponse.progress` schema bug. Use 0.2.0.

Per-package changelogs:
- [Python CHANGELOG](./python/CHANGELOG.md)
- [Node CHANGELOG](./node/CHANGELOG.md)
- [MCP CHANGELOG](./mcp/CHANGELOG.md)

## Planned next

- `get_usage` and `get_health` held to the contract the same way.
- A Python async variant (`AsyncSentiSift`) on `httpx.AsyncClient`.
