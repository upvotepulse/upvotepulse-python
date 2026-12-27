# upvotepulse-python

[![Open In Colab](https://colab.research.google.com/assets/colab-badge.svg)](https://colab.research.google.com/github/upvotepulse/upvotepulse-python/blob/main/notebooks/reddit_rss_migration_and_monitoring.ipynb)

Official synchronous and asynchronous Python SDK (`httpx`) and HMAC-SHA256 webhook verifier for [UpvotePulse](https://upvotepulse.com/) — the read-only Reddit public data and monitoring API.

## Install

```bash
pip install git+https://github.com/upvotepulse/upvotepulse-python.git@v0.1.0
```

Once published to PyPI:

```bash
pip install upvotepulse
```

## Quick Start

```python
import os
from upvotepulse import UpvotePulseClient

with UpvotePulseClient(os.environ["UPVOTEPULSE_API_KEY"]) as client:
    posts = client.get_subreddit_posts("saas", sort="new", limit=25)
    print(posts["data"])
    print(posts["meta"])
```

### Async Usage

```python
import asyncio
import os
from upvotepulse import AsyncUpvotePulseClient

async def main():
    async with AsyncUpvotePulseClient(os.environ["UPVOTEPULSE_API_KEY"]) as client:
        hits = await client.search_reddit_posts("reddit rss", sort="new", limit=10)
        print(hits["data"])

asyncio.run(main())
```

### Webhook Signature Verification

```python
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
