/**
 * The client's types and answers are the API's own contract.
 *
 * From 25 May 2026 the published types described an answer the API no longer sent, and no error said so:
 * `result.status` read undefined, so code written from the README drew nothing. These read
 * `contract/openapi.json`, the copy of https://sentisift.com/openapi.json, and `contract/samples.json`, the
 * smallest and the fullest answer it allows. No body here is written by hand.
 */
import { readFileSync } from "node:fs";
import { fileURLToPath } from "node:url";
import ts from "typescript";
import { afterEach, describe, expect, it, vi } from "vitest";
import {
  CONTRACT_SHAPE,
  SentiSift,
  SentiSiftError,
  SentiSiftNotFoundError,
  SentiSiftServerError,
  type AnalyzeResponse,
  type BufferedResponse,
  type ProcessedResponse,
} from "../src/index.js";

interface Schema {
  properties: Record<string, unknown>;
  required?: string[];
}

function read(path: string): string {
  return readFileSync(fileURLToPath(new URL(path, import.meta.url)), "utf-8");
}

const SPEC = JSON.parse(read("../../contract/openapi.json"));
const SAMPLES = JSON.parse(read("../../contract/samples.json")) as Record<"smallest" | "fullest", AnalyzeResponse>;
const SCHEMAS = SPEC.components.schemas as Record<string, Schema>;
const INPUT = {
  articleUrl: "https://example.com/article-123",
  comments: [{ text: "Hi", author: "alice", time: "2026-04-18T10:00:00" }],
};
/** The contract's schemas an answer or a request carries, each an interface of the same name. */
const READ = [
  "AnalyzeResponse",
  "ProcessedComment",
  "Moderation",
  "ModerationAdvanced",
  "Intelligence",
  "VoteUpdates",
  "Comment",
  "ArticleMetadata",
];

/** Every interface of src/types.ts: its own members, each with its optional mark. */
function interfaces(): Map<string, Map<string, boolean>> {
  const source = ts.createSourceFile("types.ts", read("../src/types.ts"), ts.ScriptTarget.ES2022, true);
  const found = new Map<string, Map<string, boolean>>();
  source.forEachChild((node) => {
    if (!ts.isInterfaceDeclaration(node)) return;
    const members = new Map<string, boolean>();
    for (const member of node.members) {
      if (ts.isPropertySignature(member)) members.set(member.name.getText(source), member.questionToken !== undefined);
    }
    found.set(node.name.text, members);
  });
  return found;
}

function serving(...answers: { status?: number; body: unknown }[]) {
  const calls: { url: string; body: unknown }[] = [];
  const queue = [...answers];
  const impl = (async (url: string | URL | Request, init: RequestInit = {}) => {
    calls.push({ url: String(url), body: init.body ? JSON.parse(init.body as string) : undefined });
    const next = queue.shift();
    if (!next) throw new Error("nothing left to answer");
    return new Response(JSON.stringify(next.body), { status: next.status ?? 200 });
  }) as typeof fetch;
  return { client: new SentiSift({ apiKey: "sk_test", fetch: impl, maxRetries: 0 }), calls };
}

afterEach(() => {
  vi.useRealTimers();
  vi.unstubAllEnvs();
});

describe("the types are the contract", () => {
  const written = interfaces();

  it.each(READ)("%s has the contract's members and its optional marks", (name) => {
    const schema = SCHEMAS[name];
    const members = written.get(name);
    expect(members, `src/types.ts has no interface ${name}`).toBeDefined();
    expect([...members!.keys()].sort()).toEqual(Object.keys(schema.properties).sort());
    const required = [...members!].filter(([, optional]) => !optional).map(([member]) => member);
    expect(required.sort()).toEqual([...(schema.required ?? [])].sort());
  });

  it("no schema of an answer goes without an interface", () => {
    const reached = new Set<string>();
    const waiting = ["AnalyzeResponse", "AnalyzeRequest"];
    while (waiting.length > 0) {
      const name = waiting.pop()!;
      if (reached.has(name)) continue;
      reached.add(name);
      for (const [, one] of JSON.stringify(SCHEMAS[name]).matchAll(/"#\/components\/schemas\/(\w+)"/g)) waiting.push(one);
    }
    reached.delete("AnalyzeRequest");
    expect([...reached].sort()).toEqual([...READ].sort());
  });

  it("the package names the shape it reads", () => {
    expect(CONTRACT_SHAPE).toBe(SPEC.info["x-answer-shape"]);
  });
});

describe("the answers are the wire", () => {
  it.each(["smallest", "fullest"] as const)("%s goes through analyze, getResults and waitForResults", async (name) => {
    const body = SAMPLES[name];
    const { client, calls } = serving({ body }, { body });
    for (const result of [await client.analyze(INPUT), await client.getResults(INPUT)]) {
      expect(JSON.parse(JSON.stringify(result))).toEqual(body);
      expect(Object.keys(result)).toEqual(Object.keys(body));
      expect(result.delivered).toBe(name === "fullest");
      expect(result.status).toBe(name === "fullest" ? "processed" : "buffered");
    }
    expect(calls[0].body).toEqual({ metadata: { article_url: INPUT.articleUrl }, comments: INPUT.comments });
    expect(calls[1].url).toBe(`https://api.sentisift.com/api/v1/results?article_url=${encodeURIComponent(INPUT.articleUrl)}`);
  });

  it("a result is what a window delivered: comments, our own, intelligence or a count", async () => {
    const { smallest, fullest } = SAMPLES;
    const cases: [object, boolean][] = [
      [{ buffered_count: 4 }, false],
      [{ intelligence: { omega_ratio: 0.2 } }, true],
      [{ influence_comments: fullest.influence_comments }, true],
      [{ moderation: { ...smallest.moderation, total_analyzed: 3, total_removed: 3 } }, true],
    ];
    for (const [more, delivered] of cases) {
      const { client } = serving({ body: { ...smallest, ...more } });
      expect((await client.analyze(INPUT)).delivered).toBe(delivered);
    }
  });

  it("waiting follows the server's clock and returns the first delivery", async () => {
    vi.useFakeTimers();
    const waiting = { ...SAMPLES.smallest, buffered_count: 1 };
    const { client, calls } = serving(
      { body: { ...waiting, seconds_until_next_processing: 42 } },
      { body: { ...waiting, seconds_until_next_processing: 0 } },
      { body: SAMPLES.fullest },
    );
    const result = client.waitForResults(INPUT);
    await vi.advanceTimersByTimeAsync(41_999);
    expect(calls).toHaveLength(1);
    await vi.advanceTimersByTimeAsync(1);
    expect(calls).toHaveLength(2);
    await vi.advanceTimersByTimeAsync(1_000);
    expect((await result).delivered).toBe(true);
    expect(calls).toHaveLength(3);
  });

  it("waiting stops at its end, and at once when the queue cannot move", async () => {
    const waiting = { ...SAMPLES.smallest, buffered_count: 5, seconds_until_next_processing: 900 };
    await expect(serving({ body: waiting }).client.waitForResults(INPUT, { maxWaitMs: 0 })).rejects.toThrow(
      "5 comments wait, and the next window is in 900 seconds",
    );
    const stuck = serving({ body: { ...waiting, message: "Insufficient comment balance: top up." } });
    await expect(stuck.client.waitForResults(INPUT)).rejects.toThrow(SentiSiftError);
    expect(stuck.calls).toHaveLength(1);
  });

  it("an article nobody sent is not found, and a check written for 0.1.x catches it", async () => {
    const { client } = serving({ status: 404, body: { status: "error", error: "No data found for this article URL." } });
    const refused = await client.getResults(INPUT).catch((err: unknown) => err);
    expect(refused).toBeInstanceOf(SentiSiftNotFoundError);
    expect(refused).toBeInstanceOf(SentiSiftServerError);
    expect((refused as SentiSiftNotFoundError).name).toBe("SentiSiftNotFoundError");
  });

  it("the base URL comes from the call, then the environment", async () => {
    vi.stubEnv("SENTISIFT_BASE_URL", "http://127.0.0.1:9/");
    const asked: string[] = [];
    const fetchImpl = (async (url: string) => {
      asked.push(url);
      return new Response(JSON.stringify(SAMPLES.smallest));
    }) as unknown as typeof fetch;
    await new SentiSift({ apiKey: "k", fetch: fetchImpl }).analyze(INPUT);
    await new SentiSift({ apiKey: "k", baseUrl: "https://other.example", fetch: fetchImpl }).analyze(INPUT);
    expect(asked).toEqual(["http://127.0.0.1:9/api/v1/analyze", "https://other.example/api/v1/analyze"]);
  });
});

describe("code written for 0.1.x", () => {
  // The two blocks of the 0.1.4 README, unchanged but for the function around them. `tsc --noEmit` reads
  // them too, so they compile as they stood.
  async function quickstart(client: SentiSift): Promise<string[]> {
    const said: string[] = [];
    const console = { log: (line: string) => said.push(line) };
    const result = await client.analyze({
      articleUrl: "https://example.com/article/1",
      articleText: "The full article body...", // recommended on the first batch only
      title: "My Article Title",
      comments: [
        { text: "Great article!", author: "alice", time: "2026-04-18T10:00:00" },
        { text: "This is wrong.", author: "bob", time: "2026-04-18T10:05:00" },
      ],
    });

    if (result.status === "buffered") {
      console.log(`Buffered ${result.buffered_count}/${result.threshold} - not yet analyzed`);
    } else if (result.status === "processed") {
      for (const c of result.comments) {
        const tag = c.is_influence ? " (SentiSift)" : "";
        console.log(`${c.sentiment_label.padEnd(12)} ${c.text}${tag}`);
      }
      console.log(`Balance: ${result.comment_balance} comments`);
    }
    return said;
  }

  it("takes the branch the answer calls for", async () => {
    const queued = serving({ body: { ...SAMPLES.smallest, buffered_count: 2 } });
    expect(await quickstart(queued.client)).toEqual(["Buffered 2/undefined - not yet analyzed"]);
    expect(queued.calls[0].body).toHaveProperty("metadata", { article_url: "https://example.com/article/1" });
    const done = await quickstart(serving({ body: SAMPLES.fullest }).client);
    expect(done).toHaveLength(SAMPLES.fullest.comments.length + 1);
    expect(done.at(-1)).toBe(`Balance: ${SAMPLES.fullest.comment_balance} comments`);
  });

  it("its type names still name an answer", async () => {
    const result = await serving({ body: SAMPLES.fullest }).client.analyze(INPUT);
    const asBuffered: BufferedResponse = result;
    const asProcessed: ProcessedResponse = result;
    expect(asBuffered.buffered_count).toBe(asProcessed.buffered_count);
  });
});
