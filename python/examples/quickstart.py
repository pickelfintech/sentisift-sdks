"""Minimal SentiSift quickstart.

Prerequisites:
    pip install sentisift
    export SENTISIFT_API_KEY=sk_sentisift_your_key_here

Run:
    python quickstart.py

Sends three comments for an example article and prints the answer. The first
answer for an article says how many comments wait and for how long. Run it again
after that, and the answer carries them.
"""
from sentisift import SentiSift


def main() -> None:
    client = SentiSift()  # reads SENTISIFT_API_KEY from env

    result = client.analyze(
        article_url="https://example.com/article/quickstart",
        comments=[
            {"text": "Great points, well argued.", "author": "alice", "time": "2026-04-18T10:00:00", "likes": 12},
            {"text": "I disagree, here's why...", "author": "bob", "time": "2026-04-18T10:05:00", "likes": 3, "dislikes": 1},
            {"text": "Buy crypto-coin-x at 10x leverage now!", "author": "user_29481", "time": "2026-04-18T10:07:00"},
        ],
    )

    if result.delivered:
        print(f"A processing window delivered {len(result.comments)} comments:\n")
        for c in result.comments:
            print(f"  [{c.sentiment_label:<10}] {c.text}")
        print(f"\nModeration: {result.moderation.total_approved} approved, {result.moderation.total_removed} removed.")
    if result.buffered_count:
        print(f"{result.buffered_count} comments wait. Run this again in {result.seconds_until_next_processing} seconds.")
    if result.message:
        print(result.message)
    print(f"Balance after this call: {result.comment_balance} comments remaining.")


if __name__ == "__main__":
    main()
