// Runs the quickstart example against the built package, as a customer does.
//
// A server on 127.0.0.1 serves the contract's two sample answers. Run it after the build:
//   node tests/run_examples.mjs
import { execFile } from "node:child_process";
import { readFileSync } from "node:fs";
import { createServer } from "node:http";
import { promisify } from "node:util";
import { fileURLToPath } from "node:url";

const here = (path) => fileURLToPath(new URL(path, import.meta.url));
const samples = JSON.parse(readFileSync(here("../../contract/samples.json"), "utf-8"));
const expected = { smallest: "2 comments wait. Run this again in", fullest: "delivered 1 comments" };

let failed = false;
for (const [name, says] of Object.entries(expected)) {
  const server = createServer((_request, response) => {
    response.setHeader("Content-Type", "application/json");
    response.end(JSON.stringify({ ...samples[name], buffered_count: 2 }));
  });
  await new Promise((ready) => server.listen(0, "127.0.0.1", ready));
  try {
    const { stdout } = await promisify(execFile)(process.execPath, [here("../examples/quickstart.mjs")], {
      env: { ...process.env, SENTISIFT_API_KEY: "sk_test", SENTISIFT_BASE_URL: `http://127.0.0.1:${server.address().port}` },
      timeout: 60_000,
    });
    if (!stdout.includes(says)) throw new Error(`it never said ${JSON.stringify(says)}:\n${stdout}`);
    console.log(`quickstart.mjs runs on the ${name} answer`);
  } catch (err) {
    failed = true;
    console.error(`quickstart.mjs failed on the ${name} answer: ${err.stderr || err.message}`);
  } finally {
    server.close();
  }
}
process.exit(failed ? 1 : 0);
