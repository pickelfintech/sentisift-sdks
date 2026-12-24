// Minimal SentiSift quickstart for Node.
//
// Prerequisites:
//   npm install @sentisift/client
//   export SENTISIFT_API_KEY=sk_sentisift_your_key_here
//
// Run:
//   node quickstart.mjs
//
// Sends three comments for an example article and prints the answer. The first answer for an
// article says how many comments wait and for how long. Run it again after that, and the answer
// carries them.

import { SentiSift } from "@sentisift/client";

const client = new SentiSift(); // reads SENTISIFT_API_KEY from env

const result = await client.analyze({
  articleUrl: "https://example.com/article/quickstart",
  comments: [
    { text: "Great points, well argued.", author: "alice", time: "2026-04-18T10:00:00", likes: 12 },
    { text: "I disagree, here's why...", author: "bob", time: "2026-04-18T10:05:00", likes: 3, dislikes: 1 },
    { text: "Buy crypto-coin-x at 10x leverage now!", author: "user_29481", time: "2026-04-18T10:07:00" },
  ],
});

if (result.delivered) {
  console.log(`A processing window delivered ${result.comments.length} comments:\n`);
  for (const c of result.comments) {
    console.log(`  [${c.sentiment_label.padEnd(10)}] ${c.text}`);
  }
  console.log(`\nModeration: ${result.moderation.total_approved} approved, ${result.moderation.total_removed} removed.`);
}
if (result.buffered_count) {
  console.log(`${result.buffered_count} comments wait. Run this again in ${result.seconds_until_next_processing} seconds.`);
}
if (result.message) console.log(result.message);
console.log(`Balance after this call: ${result.comment_balance} comments remaining.`);
