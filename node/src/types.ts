/**
 * Type definitions for SentiSift API request and response shapes.
 *
 * The API's contract is https://sentisift.com/openapi.json, and
 * `contract/openapi.json` in this repository is a copy of it.
 * `tests/contract.test.ts` holds every interface an analyze or results
 * answer uses to that copy, member for member. Index signatures let the API
 * add a field without breaking an installed version.
 */

/**
 * Input comment.
 *
 * You may send an article's full comment stream on every request. A comment
 * SentiSift already holds costs nothing: its `likes`, `dislikes` and reply
 * fields are refreshed, and it is neither moderated nor billed again.
 */
export interface Comment {
  text: string;
  author: string;
  time: string;
  likes?: number;
  dislikes?: number;
  is_reply?: boolean;
  /** The parent comment: your CMS's id, or its author and time. */
  reply_to?: string;
}

/** Input article metadata: the article's address and nothing else. */
export interface ArticleMetadata {
  article_url: string;
}

/** One comment of an answer: a reader's, or one SentiSift's disclosed persona wrote. */
export interface ProcessedComment {
  text: string;
  username: string;
  timestamp: string;
  sentiment_label: "Toxic" | "Negative" | "Neutral" | "Positive" | "Saccharine" | string;
  composite_score: number;
  is_influence: boolean;
  sentiment_confidence?: number;
  sentiment_polarity?: number;
  language?: string;
  /** "ai-sentisift" on every comment SentiSift's persona wrote. */
  author_disclosure?: string;
  /** The author name to show for SentiSift's own comment, unchanged. */
  persona_display_name?: string;
  [key: string]: unknown;
}

export interface RemovalBreakdown {
  bot_spam?: number;
  commercial?: number;
  negative_score?: number;
  positive_score?: number;
  [key: string]: number | undefined;
}

/** The three settings of the Advanced level. */
export interface ModerationAdvanced {
  block_bots: boolean;
  block_commercial: boolean;
  toxicity_level: "off" | "low" | "medium" | "high" | string;
}

/** The moderation level an answer was made at, and what it removed. */
export interface Moderation {
  mode: "off" | "low" | "medium" | "high" | "advanced" | string;
  total_analyzed: number;
  total_approved: number;
  total_removed: number;
  removal_breakdown: RemovalBreakdown;
  /** Present only when `mode` is "advanced". */
  advanced?: ModerationAdvanced;
}

export interface SentimentBalance {
  positive_mass?: number;
  negative_mass?: number;
}

/** Crowd-level analytics. Professional and Enterprise only. */
export interface Intelligence {
  discussion_themes?: string;
  omega_ratio?: number;
  omega_interpretation?: string;
  accumulated_comments?: number;
  sentiment_balance?: SentimentBalance;
  sentiment_distribution?: Record<string, number>;
  [key: string]: unknown;
}

/** How many comments you sent before had their votes refreshed by this call. */
export interface VoteUpdates {
  /** Waiting comments whose votes changed. */
  buffer_rows_updated?: number;
  /** Processed comments whose votes changed. These move the Omega Ratio. */
  accumulated_rows_updated?: number;
  /** Waiting comments whose votes were the ones SentiSift had. */
  buffer_votes_unchanged?: number;
  /** Processed comments whose votes were the ones SentiSift had. */
  accumulated_votes_unchanged?: number;
}

/**
 * What the client lays on an answer beside the API's own fields. Neither one is
 * enumerable, so `JSON.stringify(result)` is still the API's body.
 */
export interface Delivery {
  /** True when the answer carries a processing window's result or an article's history. */
  readonly delivered: boolean;
  /** @deprecated The API sends no status. Read `delivered`. */
  readonly status: "buffered" | "processed";
}

/**
 * The one shape `analyze` and `getResults` answer.
 *
 * A call queues its comments and answers at once, so the first answer for an
 * article has an empty `comments` and a `buffered_count`. The call after the next
 * processing window carries that window's comments, once. `delivered` tells the
 * two apart, and `seconds_until_next_processing` says when to call again.
 */
export interface AnalyzeResponse extends Delivery {
  request_id: string;
  article_url: string;
  /** Comments this call sent, the ones sent before included. */
  submitted: number;
  /** How many of them were new. */
  net_new: number;
  /** Moderated comments. Empty until a processing window delivers. */
  comments: ProcessedComment[];
  /** SentiSift's own comments. Merge them into `comments` by `timestamp`. */
  influence_comments: ProcessedComment[];
  intelligence?: Intelligence | null;
  moderation: Moderation;
  vote_updates: VoteUpdates;
  /** Comments that wait for the next processing window. */
  buffered_count: number;
  /** ISO UTC time of that window. */
  next_processing_at: string;
  seconds_until_next_processing: number;
  processing_interval_seconds: number;
  /** Comments billed in this answer. */
  comments_used: number;
  comment_balance: number;
  processing_time_ms: number;
  /** Empty unless you have something to do, such as topping up. */
  message: string;
  model?: string;
  model_version?: string;
  comments_used_from_balance?: number;
  comments_used_from_overage?: number;
  overage_total_this_cycle?: number;
  summary?: Record<string, unknown>;
  influence_pending?: boolean;
  /** Machine-readable word beside `message`, such as "insufficient_balance". */
  reason?: string;
  [key: string]: unknown;
}

/** @deprecated An `AnalyzeResponse` whose `delivered` is false. */
export type BufferedResponse = AnalyzeResponse;

/** @deprecated An `AnalyzeResponse` whose `delivered` is true. */
export type ProcessedResponse = AnalyzeResponse;

export interface CommentGrant {
  id: number;
  source: string;
  comments_granted: number;
  comments_remaining: number;
  granted_at: string;
  expires_at?: string;
}

export interface Subscription {
  status: "active" | "cancelled" | "past_due" | string;
  plan?: string;
  billing_interval?: "monthly" | "yearly" | string;
  current_period_start?: string;
  current_period_end?: string;
  cancelled_at?: string | null;
}

export interface InfluenceStats {
  total_comments_generated: number;
  articles_influenced: number;
  today_comments_generated: number;
  last_influence_at?: string;
  avg_omega_improvement?: number;
}

export interface UsageStats {
  today_requests: number;
  month_requests: number;
  total_requests: number;
  total_comments_analyzed: number;
  total_comments_billed: number;
  total_comments_purchased: number;
  avg_response_ms?: number;
}

export interface UsageLimits {
  max_comments_per_request: number;
}

export interface UsageFeatures {
  moderate: boolean;
  intelligence: boolean;
  influence: boolean;
}

export interface UsageResponse {
  status: "success";
  customer_name: string;
  tier: "free" | "starter" | "professional" | "enterprise" | string;
  comment_balance: number;
  usage?: UsageStats;
  limits?: UsageLimits;
  features?: UsageFeatures;
  comment_grants: CommentGrant[];
  subscription?: Subscription | null;
  influence_stats?: InfluenceStats;
  [key: string]: unknown;
}

/** Model-loading progress reported by the health endpoint.
 *  Present on every health response (both `"ready"` and `"loading"`).
 *  During load, `current` < `total`; once ready, `current === total`
 *  and `scorer_name === "finalizing"`. */
export interface Progress {
  current: number;
  total: number;
  scorer_name: string;
}

export interface HealthResponse {
  status: "ready" | "loading" | string;
  /** Structured load progress. Compute a 0.0-1.0 fraction with
   *  `progress.current / progress.total` if you need one. */
  progress?: Progress;
  model_name?: string;
  model_version?: string;
  load_time?: number;
  error?: string | null;
  [key: string]: unknown;
}

export interface ErrorResponse {
  status: "error";
  error: string;
  docs_url?: string;
  request_id?: string;
  retry_after?: number;
  [key: string]: unknown;
}

/**
 * Input shape for client.analyze().
 */
export interface AnalyzeInput {
  articleUrl: string;
  comments: Comment[];
  /** @deprecated Accepted and not sent. SentiSift reads the article from `articleUrl`. */
  articleText?: string;
  /** @deprecated Accepted and not sent. */
  title?: string;
  /** @deprecated Accepted and not sent. */
  tone?: string;
  /** @deprecated Accepted and not sent. */
  source?: string;
  /** @deprecated Accepted and not sent. */
  category?: string;
}

/**
 * SDK configuration.
 */
export interface SentiSiftOptions {
  /**
   * API key. Falls back to `process.env.SENTISIFT_API_KEY` when omitted.
   * Get a free key at https://sentisift.com/pricing.html.
   */
  apiKey?: string;
  /**
   * Override the API base URL. Falls back to `process.env.SENTISIFT_BASE_URL`,
   * then to https://api.sentisift.com.
   */
  baseUrl?: string;
  /** Per-request timeout in milliseconds. Defaults to 30000. */
  timeoutMs?: number;
  /** Retries on HTTP 429 and 503. Defaults to 3. Set to 0 to disable. */
  maxRetries?: number;
  /** Override the default User-Agent. Prefer extending rather than replacing. */
  userAgent?: string;
  /**
   * Custom fetch implementation. Defaults to globalThis.fetch (Node 18+).
   * Override to inject mocks in tests.
   */
  fetch?: typeof fetch;
}
