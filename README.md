# upvotepulse-python

[![Open In Colab](https://colab.research.google.com/assets/colab-badge.svg)](https://colab.research.google.com/github/upvotepulse/upvotepulse-python/blob/main/notebooks/reddit_rss_migration_and_monitoring.ipynb)

Official synchronous and asynchronous Python SDK (`httpx`) and HMAC-SHA256 webhook verifier for [UpvotePulse](https://upvotepulse.com/) — the read-only Reddit public data and monitoring API.

## Install

```bash
pip install upvotepulse
```

From GitHub tag:

```bash
pip install git+https://github.com/upvotepulse/upvotepulse-python.git@v0.2.0
```

## Quick Start

All JSON methods unwrap the API `{data, meta}` envelope and return a single `{"data": ..., "meta": ...}` dictionary with `X-Cache`, `X-Credits-Charged`, `X-Credits-Remaining`, and `X-Request-Id` merged into `meta`.

```python
import os
from upvotepulse import UpvotePulseClient

with UpvotePulseClient(os.environ["UPVOTEPULSE_API_KEY"]) as client:
    posts = client.get_subreddit_posts("saas", sort="new", limit=25)
    for post in posts["data"]:
        print(post["id"], post["title"])
    print(
        posts["meta"]["cache_status"],
        posts["meta"]["credits_charged"],
        posts["meta"].get("credits_remaining"),
    )
```

### Async Usage

```python
import asyncio
import os
from upvotepulse import AsyncUpvotePulseClient

async def main():
    async with AsyncUpvotePulseClient(os.environ["UPVOTEPULSE_API_KEY"]) as client:
        hits = await client.search_reddit_posts("reddit rss", sort="new", limit=10)
        for post in hits["data"]:
            print(post["subreddit"], post["title"])

asyncio.run(main())
```

### Monitors, Replay, and Archive Export

Supported `cadence_seconds` values: `120`, `300`, `900`, `1800`.

```python
import os
from upvotepulse import UpvotePulseClient

with UpvotePulseClient(os.environ["UPVOTEPULSE_API_KEY"]) as client:
    created = client.create_monitor(
        {
            "name": "SaaS launches",
            "kind": "subreddit",
            "target": "saas",
            "webhook_url": "https://example.com/webhooks/upvotepulse",
        },
        cadence_seconds=300,
    )
    rule_id = created["data"]["id"]

    client.update_monitor(rule_id, {"status": "paused"}, cadence_seconds=900)

    deliveries = client.list_monitor_deliveries(rule_id=rule_id, status="dead_letter")
    for delivery in deliveries["data"]:
        if delivery["can_replay"]:
            client.replay_monitor_delivery(delivery["id"], delivery["replay_count"])

    export = client.list_monitor_events(monitor_id=rule_id, format="jsonl", limit=1000)
    raw_jsonl = export["data"]
    print(export["meta"].get("truncated"), export["meta"].get("next_cursor"))

    client.delete_monitor(rule_id)
```

### Webhook Signature Verification

```python
import os
from upvotepulse import verify_upvotepulse_webhook

is_valid = verify_upvotepulse_webhook(
    secret=os.environ["UPVOTEPULSE_WEBHOOK_SECRET"],
    raw_body=request_body_bytes,
    timestamp_header=headers.get("X-UpvotePulse-Timestamp"),
    signature_header=headers.get("X-UpvotePulse-Signature"),
)
```

## Links

- Documentation: <https://upvotepulse.com/docs/>
- OpenAPI 3.1: <https://upvotepulse.com/openapi.json>
- Hosted MCP: <https://upvotepulse.com/mcp/>
- RSS Migration Checker: <https://upvotepulse.com/tools/rss-migration-checker/>

UpvotePulse is an independent read-only data service unaffiliated with Reddit, Inc.

## License

MIT
