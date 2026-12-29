import asyncio
import hashlib
import hmac
import json

import httpx
import pytest

from upvotepulse import (
    AsyncUpvotePulseClient,
    UpvotePulseAPIError,
    UpvotePulseClient,
    __version__,
    verify_upvotepulse_webhook,
)


def test_version():
    assert __version__ == "0.2.0"


def test_sync_subreddit_posts_unwraps_envelope_and_credit_headers():
    def handler(request: httpx.Request) -> httpx.Response:
        assert request.url.path == "/v1/reddit/subreddit/posts"
        assert request.headers["authorization"] == "Bearer up_test_key"
        assert request.url.params["subreddit"] == "saas"
        assert request.url.params["sort"] == "new"
        assert request.url.params["limit"] == "25"
        return httpx.Response(
            200,
            json={
                "data": [{"id": "1abc", "title": "Launch day"}],
                "meta": {
                    "request_id": "req_123",
                    "cache_status": "hit",
                    "credits_charged": 125,
                    "next_cursor": "t3_next",
                    "item_count": 1,
                },
            },
            headers={
                "X-Cache": "HIT",
                "X-Credits-Charged": "125",
                "X-Credits-Remaining": "875",
                "X-Request-Id": "req_123",
            },
        )

    with UpvotePulseClient("up_test_key", transport=httpx.MockTransport(handler)) as client:
        res = client.get_subreddit_posts("saas", sort="new", limit=25)
        assert isinstance(res["data"], list)
        assert res["data"][0]["id"] == "1abc"
        assert res["meta"]["cache_status"] == "hit"
        assert res["meta"]["credits_charged"] == 125
        assert res["meta"]["credits_remaining"] == 875
        assert res["meta"]["request_id"] == "req_123"
        assert res["meta"]["next_cursor"] == "t3_next"


def test_header_only_credits_charged_without_body_envelope():
    def handler(_: httpx.Request) -> httpx.Response:
        return httpx.Response(
            200,
            json={"items": [{"id": "1abc"}]},
            headers={
                "X-Cache": "MISS",
                "X-Credits-Charged": "250",
                "X-Credits-Remaining": "750",
                "X-Request-Id": "req_hdr",
            },
        )

    with UpvotePulseClient("up_test_key", transport=httpx.MockTransport(handler)) as client:
        res = client.get_account()
        assert res["data"]["items"][0]["id"] == "1abc"
        assert res["meta"]["cache_status"] == "MISS"
        assert res["meta"]["credits_charged"] == 250
        assert res["meta"]["credits_remaining"] == 750
        assert res["meta"]["request_id"] == "req_hdr"


def test_nested_gateway_error_envelope_parsed():
    def handler(_: httpx.Request) -> httpx.Response:
        return httpx.Response(
            401,
            json={
                "error": {
                    "code": "unauthorized",
                    "message": "Invalid API key",
                    "request_id": "req_err_body",
                },
                "meta": {
                    "request_id": "req_err_body",
                    "credits_charged": 0,
                },
            },
            headers={"X-Credits-Charged": "0"},
        )

    with UpvotePulseClient("bad", transport=httpx.MockTransport(handler)) as client:
        with pytest.raises(UpvotePulseAPIError) as exc:
            client.get_account()
        assert exc.value.status_code == 401
        assert exc.value.code == "unauthorized"
        assert exc.value.message == "Invalid API key"
        assert exc.value.request_id == "req_err_body"
        assert str(exc.value) == "UpvotePulse HTTP 401 (unauthorized): Invalid API key"


def test_flat_error_envelope_and_non_json_error():
    def flat_handler(_: httpx.Request) -> httpx.Response:
        return httpx.Response(
            402,
            json={"code": "payment_required", "message": "Payment required"},
            headers={"X-Request-Id": "req_flat"},
        )

    with UpvotePulseClient("none", transport=httpx.MockTransport(flat_handler)) as client:
        with pytest.raises(UpvotePulseAPIError) as exc:
            client.get_subreddit_posts("saas")
        assert exc.value.status_code == 402
        assert exc.value.code == "payment_required"
        assert exc.value.message == "Payment required"
        assert exc.value.request_id == "req_flat"

    def text_handler(_: httpx.Request) -> httpx.Response:
        return httpx.Response(
            502,
            text="Bad Gateway",
            headers={"X-Request-Id": "req_502"},
        )

    with UpvotePulseClient("key", transport=httpx.MockTransport(text_handler)) as client:
        with pytest.raises(UpvotePulseAPIError) as exc:
            client.get_account()
        assert exc.value.status_code == 502
        assert exc.value.code is None
        assert exc.value.request_id == "req_502"
        assert exc.value.raw_body == "Bad Gateway"


def test_sync_monitor_crud_and_cadence_seconds():
    calls = []

    def handler(request: httpx.Request) -> httpx.Response:
        body = json.loads(request.content.decode()) if request.content else None
        raw_path = request.url.raw_path.decode()
        calls.append((request.method, raw_path, body))
        if request.method == "POST" and raw_path == "/v1/reddit/monitors":
            return httpx.Response(
                201,
                json={
                    "data": {
                        "id": "rule_1/a",
                        "name": "SaaS",
                        "cadence_seconds": 300,
                        "atom_url": "https://upvotepulse.com/feeds/atom/tok.xml",
                        "webhook_secret": "whsec_once",
                    },
                    "meta": {"request_id": "req_c", "cache_status": "miss", "credits_charged": 0, "next_cursor": None},
                },
            )
        if request.method == "PATCH" and raw_path == "/v1/reddit/monitors/rule_1%2Fa":
            return httpx.Response(
                200,
                json={
                    "data": {"id": "rule_1/a", "status": "paused", "cadence_seconds": 900},
                    "meta": {"request_id": "req_u", "cache_status": "miss", "credits_charged": 0, "next_cursor": None},
                },
            )
        if request.method == "DELETE" and raw_path == "/v1/reddit/monitors/rule_1%2Fa":
            return httpx.Response(
                200,
                json={
                    "data": {"id": "rule_1/a", "deleted": True},
                    "meta": {"request_id": "req_d", "cache_status": "miss", "credits_charged": 0, "next_cursor": None},
                },
            )
        raise AssertionError(f"Unexpected request: {request.method} {raw_path}")

    with UpvotePulseClient("up_test_key", transport=httpx.MockTransport(handler)) as client:
        base_payload = {"name": "SaaS", "kind": "subreddit", "target": "saas"}
        created = client.create_monitor(base_payload, cadence_seconds=300)
        assert "cadence_seconds" not in base_payload
        assert created["data"]["id"] == "rule_1/a"
        assert created["data"]["webhook_secret"] == "whsec_once"
        assert created["meta"]["credits_charged"] == 0

        updated = client.update_monitor("rule_1/a", {"status": "paused"}, cadence_seconds=900)
        assert updated["data"]["status"] == "paused"
        assert updated["data"]["cadence_seconds"] == 900

        deleted = client.delete_monitor("rule_1/a")
        assert deleted["data"]["deleted"] is True

        with pytest.raises(ValueError):
            client.create_monitor(base_payload, cadence_seconds=60)  # type: ignore[arg-type]
        with pytest.raises(ValueError):
            client.update_monitor("rule_1", {"cadence_seconds": True})
        with pytest.raises(ValueError):
            client.delete_monitor("   ")

    assert calls == [
        ("POST", "/v1/reddit/monitors", {"name": "SaaS", "kind": "subreddit", "target": "saas", "cadence_seconds": 300}),
        ("PATCH", "/v1/reddit/monitors/rule_1%2Fa", {"status": "paused", "cadence_seconds": 900}),
        ("DELETE", "/v1/reddit/monitors/rule_1%2Fa", None),
    ]


def test_sync_deliveries_rule_id_and_replay():
    def handler(request: httpx.Request) -> httpx.Response:
        if request.method == "GET" and request.url.path == "/v1/reddit/monitors/deliveries":
            assert request.url.params["rule_id"] == "rule_42"
            assert "monitor_id" not in request.url.params
            assert request.url.params["status"] == "dead_letter"
            return httpx.Response(
                200,
                json={
                    "data": [{"id": "del_9", "rule_id": "rule_42", "replay_count": 1, "can_replay": True}],
                    "meta": {"request_id": "req_dl", "cache_status": "miss", "credits_charged": 0, "next_cursor": None},
                },
            )
        if request.method == "POST" and request.url.path == "/v1/reddit/monitors/deliveries/del_9/replay":
            assert json.loads(request.content.decode()) == {"expected_replay_count": 1}
            return httpx.Response(
                202,
                json={
                    "data": {"id": "del_9", "status": "pending", "replay_count": 2},
                    "meta": {"request_id": "req_rp", "cache_status": "miss", "credits_charged": 0, "next_cursor": None},
                },
            )
        raise AssertionError(f"Unexpected request: {request.method} {request.url}")

    with UpvotePulseClient("up_test_key", transport=httpx.MockTransport(handler)) as client:
        deliveries = client.list_monitor_deliveries(rule_id="rule_42", status="dead_letter")
        assert deliveries["data"][0]["id"] == "del_9"

        replayed = client.replay_monitor_delivery("del_9", 1)
        assert replayed["data"]["status"] == "pending"
        assert replayed["data"]["replay_count"] == 2

        with pytest.raises(ValueError):
            client.replay_monitor_delivery("del_9", 3)
        with pytest.raises(ValueError):
            client.replay_monitor_delivery("del_9", True)  # type: ignore[arg-type]


def test_sync_monitor_events_json_jsonl_csv():
    def handler(request: httpx.Request) -> httpx.Response:
        assert request.url.path == "/v1/reddit/monitors/events"
        fmt = request.url.params.get("format")
        if fmt == "jsonl":
            assert "application/x-ndjson" in request.headers["accept"]
            return httpx.Response(
                200,
                text='{"id":"evt_1"}\n{"id":"evt_2"}\n',
                headers={
                    "Content-Type": "application/x-ndjson; charset=utf-8",
                    "X-Request-Id": "req_jsonl",
                    "X-Truncated": "true",
                    "X-Next-Cursor": "cur_page_2",
                },
            )
        if fmt == "csv":
            assert "text/csv" in request.headers["accept"]
            return httpx.Response(
                200,
                text="id,subreddit\nevt_1,saas\n",
                headers={
                    "Content-Type": "text/csv; charset=utf-8",
                    "X-Request-Id": "req_csv",
                    "X-Truncated": "false",
                },
            )
        return httpx.Response(
            200,
            json={
                "data": [{"id": "evt_1"}],
                "meta": {"request_id": "req_json", "cache_status": "miss", "credits_charged": 0, "next_cursor": None},
            },
        )

    with UpvotePulseClient("up_test_key", transport=httpx.MockTransport(handler)) as client:
        json_res = client.list_monitor_events(monitor_id="rule_1", format="json")
        assert json_res["data"] == [{"id": "evt_1"}]
        assert json_res["meta"]["credits_charged"] == 0

        jsonl_res = client.list_monitor_events(monitor_id="rule_1", format="jsonl", limit=1000)
        assert jsonl_res["data"] == '{"id":"evt_1"}\n{"id":"evt_2"}\n'
        assert jsonl_res["meta"]["format"] == "jsonl"
        assert jsonl_res["meta"]["truncated"] is True
        assert jsonl_res["meta"]["next_cursor"] == "cur_page_2"
        assert jsonl_res["meta"]["request_id"] == "req_jsonl"

        csv_res = client.list_monitor_events(monitor_id="rule_1", format="csv")
        assert csv_res["data"] == "id,subreddit\nevt_1,saas\n"
        assert csv_res["meta"]["format"] == "csv"
        assert csv_res["meta"]["truncated"] is False
        assert "next_cursor" not in csv_res["meta"]

        with pytest.raises(ValueError):
            client.list_monitor_events(format="xml")  # type: ignore[arg-type]


def test_async_client_parity():
    async def run():
        def handler(request: httpx.Request) -> httpx.Response:
            path = request.url.path
            if path == "/v1/reddit/search":
                assert request.url.params["q"] == "reddit rss"
                return httpx.Response(
                    200,
                    json={
                        "data": [],
                        "meta": {"request_id": "req_s", "cache_status": "hit", "credits_charged": 0, "next_cursor": None},
                    },
                    headers={"X-Credits-Charged": "0", "X-Credits-Remaining": "500"},
                )
            if request.method == "POST" and path == "/v1/reddit/monitors":
                assert json.loads(request.content.decode())["cadence_seconds"] == 120
                return httpx.Response(
                    201,
                    json={"data": {"id": "rule_a", "cadence_seconds": 120}, "meta": {"request_id": "req_mc", "credits_charged": 0}},
                )
            if request.method == "PATCH" and path == "/v1/reddit/monitors/rule_a":
                assert json.loads(request.content.decode())["cadence_seconds"] == 1800
                return httpx.Response(
                    200,
                    json={"data": {"id": "rule_a", "cadence_seconds": 1800}, "meta": {"request_id": "req_mu", "credits_charged": 0}},
                )
            if request.method == "DELETE" and path == "/v1/reddit/monitors/rule_a":
                return httpx.Response(
                    200,
                    json={"data": {"id": "rule_a", "deleted": True}, "meta": {"request_id": "req_md", "credits_charged": 0}},
                )
            if request.method == "GET" and path == "/v1/reddit/monitors/deliveries":
                assert request.url.params["rule_id"] == "rule_a"
                return httpx.Response(
                    200,
                    json={"data": [{"id": "del_a"}], "meta": {"request_id": "req_dl", "credits_charged": 0}},
                )
            if request.method == "POST" and path == "/v1/reddit/monitors/deliveries/del_a/replay":
                assert json.loads(request.content.decode()) == {"expected_replay_count": 0}
                return httpx.Response(
                    202,
                    json={"data": {"id": "del_a", "status": "pending"}, "meta": {"request_id": "req_rp", "credits_charged": 0}},
                )
            if request.method == "GET" and path == "/v1/reddit/monitors/events":
                assert request.url.params["format"] == "csv"
                return httpx.Response(
                    200,
                    text="id\nevt_1\n",
                    headers={"Content-Type": "text/csv", "X-Truncated": "true", "X-Next-Cursor": "c2"},
                )
            raise AssertionError(f"Unexpected async request: {request.method} {request.url}")

        async with AsyncUpvotePulseClient(
            "up_test_key", transport=httpx.MockTransport(handler)
        ) as client:
            hits = await client.search_reddit_posts("reddit rss")
            assert hits["data"] == []
            assert hits["meta"]["credits_charged"] == 0
            assert hits["meta"]["credits_remaining"] == 500

            created = await client.create_monitor(
                {"name": "A", "kind": "subreddit", "target": "saas"}, cadence_seconds=120
            )
            assert created["data"]["id"] == "rule_a"

            updated = await client.update_monitor("rule_a", {"status": "active"}, cadence_seconds=1800)
            assert updated["data"]["cadence_seconds"] == 1800

            deliveries = await client.list_monitor_deliveries(rule_id="rule_a")
            assert deliveries["data"][0]["id"] == "del_a"

            replayed = await client.replay_monitor_delivery("del_a", 0)
            assert replayed["data"]["status"] == "pending"

            exported = await client.list_monitor_events(format="csv")
            assert exported["data"] == "id\nevt_1\n"
            assert exported["meta"]["truncated"] is True
            assert exported["meta"]["next_cursor"] == "c2"

            deleted = await client.delete_monitor("rule_a")
            assert deleted["data"]["deleted"] is True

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
