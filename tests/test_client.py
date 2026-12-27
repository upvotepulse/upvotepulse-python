import asyncio
import hashlib
import hmac

import httpx
import pytest

from upvotepulse import (
    AsyncUpvotePulseClient,
    UpvotePulseAPIError,
    UpvotePulseClient,
    verify_upvotepulse_webhook,
)


def test_sync_subreddit_posts_and_headers():
    def handler(request: httpx.Request) -> httpx.Response:
        assert request.url.path == "/v1/reddit/subreddit/posts"
        assert request.headers["authorization"] == "Bearer up_test_key"
        assert request.url.params["subreddit"] == "saas"
        return httpx.Response(
            200,
            json={"items": [{"id": "1abc"}]},
            headers={"X-Cache": "HIT", "X-Credits-Used": "125"},
        )

    with UpvotePulseClient("up_test_key", transport=httpx.MockTransport(handler)) as client:
        res = client.get_subreddit_posts("saas", sort="new", limit=25)
        assert res["data"]["items"][0]["id"] == "1abc"
        assert res["meta"]["cache_status"] == "HIT"
        assert res["meta"]["credits_used"] == "125"


def test_api_error_raised():
    def handler(_: httpx.Request) -> httpx.Response:
        return httpx.Response(401, json={"code": "unauthorized", "message": "Invalid API key"})

    with UpvotePulseClient("bad", transport=httpx.MockTransport(handler)) as client:
        with pytest.raises(UpvotePulseAPIError) as exc:
            client.get_account()
        assert exc.value.status_code == 401
        assert exc.value.code == "unauthorized"


def test_async_client():
    async def run():
        def handler(request: httpx.Request) -> httpx.Response:
            assert request.url.path == "/v1/reddit/search"
            assert request.url.params["q"] == "reddit rss"
            return httpx.Response(200, json={"items": []})

        async with AsyncUpvotePulseClient(
            "up_test_key", transport=httpx.MockTransport(handler)
        ) as client:
            res = await client.search_reddit_posts("reddit rss")
            assert res["data"]["items"] == []

    asyncio.run(run())


def test_verify_webhook():
    ts = "1798379100"
    body = b'{"id":"evt_1"}'
    secret = "whsec_demo"
    digest = hmac.new(secret.encode(), f"{ts}.".encode() + body, hashlib.sha256).hexdigest()
    sig = f"t={ts},v1={digest}"
    assert verify_upvotepulse_webhook(secret, body, ts, sig, now=1798379100)
    assert not verify_upvotepulse_webhook(secret, body, ts, f"t={ts},v1=deadbeef", now=1798379100)
    assert not verify_upvotepulse_webhook(secret, body, ts, sig, now=1798379900)
