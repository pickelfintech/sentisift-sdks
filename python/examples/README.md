# Examples - Python SDK

Runnable examples for common integration patterns. Each script is self-contained: set `SENTISIFT_API_KEY` in your environment and run with the venv that has `sentisift` installed.

```bash
pip install sentisift
export SENTISIFT_API_KEY=sk_sentisift_your_key_here
python examples/quickstart.py
```

| File | What it demonstrates |
|---|---|
| `quickstart.py` | Send three comments, print what waits or what arrived, print the balance. |
| `error_handling.py` | All the typed exceptions in one place. Shows how to read `docs_url` and `request_id` for self-service debugging. |
| `wait_for_ready.py` | Poll `/health` and use `wait_until_ready()` to gate on cold-start model loading after a deploy. |

For real-world deployment patterns (FastAPI middleware, Flask hook, Django signal), see the **Integration Recipes** section of [api-docs.html](https://sentisift.com/api-docs.html).
