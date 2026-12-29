from __future__ import annotations

from typing import Any, Dict, Literal, Optional
from urllib.parse import quote

import httpx

from .exceptions import UpvotePulseAPIError

DEFAULT_BASE_URL = "https://upvotepulse.com"

MonitorCadenceSeconds = Literal[120, 300, 900, 1800]
MonitorEventFormat = Literal["json", "jsonl", "csv"]

VALID_MONITOR_CADENCE_SECONDS = (120, 300, 900, 1800)
VALID_MONITOR_EVENT_FORMATS = ("json", "jsonl", "csv")


def _compact(params: Dict[str, Any]) -> Dict[str, Any]:
    return {k: v for k, v in params.items() if v is not None and v != ""}


def _parse_int_header(value: str) -> Any:
    stripped = value.strip()
    try:
        return int(stripped)
    except ValueError:
        return stripped


def _build_header_meta(resp: httpx.Response) -> Dict[str, Any]:
    meta: Dict[str, Any] = {}
    cache_status = resp.headers.get("X-Cache")
    if cache_status is not None:
        meta["cache_status"] = cache_status
    credits_charged = resp.headers.get("X-Credits-Charged")
    if credits_charged is not None:
        meta["credits_charged"] = _parse_int_header(credits_charged)
    credits_remaining = resp.headers.get("X-Credits-Remaining")
    if credits_remaining is not None:
        meta["credits_remaining"] = _parse_int_header(credits_remaining)
    request_id = resp.headers.get("X-Request-Id")
    if request_id is not None:
        meta["request_id"] = request_id
    return meta


def _raise_for_error(resp: httpx.Response) -> None:
    code: Optional[str] = None
    message = ""
    request_id = resp.headers.get("X-Request-Id")
    try:
        payload = resp.json()
    except ValueError:
        payload = None

    if isinstance(payload, dict):
        error_obj = payload.get("error")
        if isinstance(error_obj, dict):
            raw_code = error_obj.get("code")
            code = str(raw_code) if raw_code is not None and raw_code != "" else None
            raw_message = error_obj.get("message")
            message = str(raw_message) if raw_message is not None else ""
            raw_req_id = error_obj.get("request_id")
            if raw_req_id:
                request_id = str(raw_req_id)
        else:
            raw_code = payload.get("code") or (
                error_obj if isinstance(error_obj, str) else None
            )
            code = str(raw_code) if raw_code is not None and raw_code != "" else None
            raw_message = payload.get("message")
            message = str(raw_message) if raw_message is not None else ""

        if not request_id:
            meta_obj = payload.get("meta")
            if isinstance(meta_obj, dict) and meta_obj.get("request_id"):
                request_id = str(meta_obj["request_id"])

    raise UpvotePulseAPIError(
        status_code=resp.status_code,
        message=message,
        code=code,
        request_id=request_id,
        raw_body=resp.text,
    )


def _parse_response(resp: httpx.Response) -> Dict[str, Any]:
    if resp.status_code < 200 or resp.status_code >= 300:
        _raise_for_error(resp)
    header_meta = _build_header_meta(resp)
    payload = resp.json()
    if (
        isinstance(payload, dict)
        and "data" in payload
        and set(payload.keys()).issubset({"data", "meta"})
    ):
        merged_meta: Dict[str, Any] = dict(header_meta)
        body_meta = payload.get("meta")
        if isinstance(body_meta, dict):
            merged_meta.update(body_meta)
        return {"data": payload["data"], "meta": merged_meta}
    return {"data": payload, "meta": header_meta}


def _parse_text_response(resp: httpx.Response, response_format: str) -> Dict[str, Any]:
    if resp.status_code < 200 or resp.status_code >= 300:
        _raise_for_error(resp)
    meta = _build_header_meta(resp)
    meta["format"] = response_format
    truncated_header = resp.headers.get("X-Truncated")
    if truncated_header is not None:
        lowered = truncated_header.strip().lower()
        if lowered == "true":
            meta["truncated"] = True
        elif lowered == "false":
            meta["truncated"] = False
    next_cursor = resp.headers.get("X-Next-Cursor")
    if next_cursor is not None:
        meta["next_cursor"] = next_cursor
    content_type = resp.headers.get("Content-Type")
    if content_type is not None:
        meta["content_type"] = content_type
    return {"data": resp.text, "meta": meta}


def _validate_cadence_seconds(value: Any) -> int:
    if (
        isinstance(value, bool)
        or not isinstance(value, int)
        or value not in VALID_MONITOR_CADENCE_SECONDS
    ):
        raise ValueError("cadence_seconds must be one of 120, 300, 900, or 1800.")
    return value


def _prepare_monitor_payload(
    payload: Dict[str, Any],
    cadence_seconds: Optional[MonitorCadenceSeconds],
) -> Dict[str, Any]:
    body = dict(payload)
    if cadence_seconds is not None:
        body["cadence_seconds"] = _validate_cadence_seconds(cadence_seconds)
    elif "cadence_seconds" in body and body["cadence_seconds"] is not None:
        _validate_cadence_seconds(body["cadence_seconds"])
    return body


def _validate_path_id(value: str, label: str) -> str:
    cleaned = value.strip()
    if not cleaned:
        raise ValueError(f"{label} must be a non-empty string.")
    return quote(cleaned, safe="")


def _validate_event_format(response_format: Optional[str]) -> str:
    if response_format is None:
        return "json"
    if response_format not in VALID_MONITOR_EVENT_FORMATS:
        raise ValueError("format must be one of 'json', 'jsonl', or 'csv'.")
    return response_format


def _monitor_events_headers(response_format: str) -> Optional[Dict[str, str]]:
    if response_format == "jsonl":
        return {"Accept": "application/x-ndjson, application/json"}
    if response_format == "csv":
        return {"Accept": "text/csv, application/json"}
    return None


def _validate_expected_replay_count(value: int) -> int:
    if isinstance(value, bool) or not isinstance(value, int) or not (0 <= value <= 2):
        raise ValueError("expected_replay_count must be an integer between 0 and 2.")
    return value


class UpvotePulseClient:
    """Synchronous client for the UpvotePulse read-only Reddit data API."""

    def __init__(
        self,
        api_key: str,
        base_url: str = DEFAULT_BASE_URL,
        timeout: float = 30.0,
        transport: Optional[httpx.BaseTransport] = None,
    ) -> None:
        self._api_key = api_key.strip()
        self._base_url = base_url.rstrip("/")
        self._client = httpx.Client(
            base_url=self._base_url,
            timeout=timeout,
            transport=transport,
            headers={
                "Accept": "application/json",
                "Authorization": f"Bearer {self._api_key}",
            },
        )

    def close(self) -> None:
        self._client.close()

    def __enter__(self) -> "UpvotePulseClient":
        return self

    def __exit__(self, *_: object) -> None:
        self.close()

    def get_subreddit_posts(
        self,
        subreddit: str,
        sort: Optional[str] = None,
        time: Optional[str] = None,
        limit: Optional[int] = None,
        after: Optional[str] = None,
    ) -> Dict[str, Any]:
        resp = self._client.get(
            "/v1/reddit/subreddit/posts",
            params=_compact(
                {
                    "subreddit": subreddit,
                    "sort": sort,
                    "time": time,
                    "limit": limit,
                    "after": after,
                }
            ),
        )
        return _parse_response(resp)

    def search_reddit_posts(
        self,
        q: str,
        subreddit: Optional[str] = None,
        sort: Optional[str] = None,
        time: Optional[str] = None,
        limit: Optional[int] = None,
        after: Optional[str] = None,
    ) -> Dict[str, Any]:
        resp = self._client.get(
            "/v1/reddit/search",
            params=_compact(
                {
                    "q": q,
                    "subreddit": subreddit,
                    "sort": sort,
                    "time": time,
                    "limit": limit,
                    "after": after,
                }
            ),
        )
        return _parse_response(resp)

    def get_post(
        self,
        id: Optional[str] = None,
        url: Optional[str] = None,
    ) -> Dict[str, Any]:
        if not id and not url:
            raise ValueError("Provide either id or url.")
        resp = self._client.get("/v1/reddit/post", params=_compact({"id": id, "url": url}))
        return _parse_response(resp)

    def get_post_comments(
        self,
        id: str,
        sort: Optional[str] = None,
        depth: Optional[int] = None,
        limit: Optional[int] = None,
    ) -> Dict[str, Any]:
        resp = self._client.get(
            "/v1/reddit/post/comments",
            params=_compact({"id": id, "sort": sort, "depth": depth, "limit": limit}),
        )
        return _parse_response(resp)

    def get_user_overview(self, username: str) -> Dict[str, Any]:
        resp = self._client.get("/v1/reddit/user/overview", params={"username": username})
        return _parse_response(resp)

    def get_user_posts(
        self,
        username: str,
        type: Optional[str] = None,
        sort: Optional[str] = None,
        limit: Optional[int] = None,
        after: Optional[str] = None,
    ) -> Dict[str, Any]:
        resp = self._client.get(
            "/v1/reddit/user/posts",
            params=_compact(
                {
                    "username": username,
                    "type": type,
                    "sort": sort,
                    "limit": limit,
                    "after": after,
                }
            ),
        )
        return _parse_response(resp)

    def get_account(self) -> Dict[str, Any]:
        return _parse_response(self._client.get("/v1/account"))

    def list_monitors(self) -> Dict[str, Any]:
        return _parse_response(self._client.get("/v1/reddit/monitors"))

    def create_monitor(
        self,
        payload: Dict[str, Any],
        *,
        cadence_seconds: Optional[MonitorCadenceSeconds] = None,
    ) -> Dict[str, Any]:
        body = _prepare_monitor_payload(payload, cadence_seconds)
        return _parse_response(self._client.post("/v1/reddit/monitors", json=body))

    def update_monitor(
        self,
        monitor_id: str,
        payload: Dict[str, Any],
        *,
        cadence_seconds: Optional[MonitorCadenceSeconds] = None,
    ) -> Dict[str, Any]:
        encoded_id = _validate_path_id(monitor_id, "monitor_id")
        body = _prepare_monitor_payload(payload, cadence_seconds)
        return _parse_response(
            self._client.patch(f"/v1/reddit/monitors/{encoded_id}", json=body)
        )

    def delete_monitor(self, monitor_id: str) -> Dict[str, Any]:
        encoded_id = _validate_path_id(monitor_id, "monitor_id")
        return _parse_response(
            self._client.delete(f"/v1/reddit/monitors/{encoded_id}")
        )

    def list_monitor_events(
        self,
        monitor_id: Optional[str] = None,
        since: Optional[str] = None,
        limit: Optional[int] = None,
        cursor: Optional[str] = None,
        format: Optional[MonitorEventFormat] = None,
    ) -> Dict[str, Any]:
        """List deduplicated monitor events or export archive pages (`jsonl`/`csv`).

        For `format="jsonl"` or `format="csv"`, `data` is the raw text body and
        `meta` includes `format`, `truncated`, `next_cursor`, and `content_type`.
        """
        resolved_format = _validate_event_format(format)
        resp = self._client.get(
            "/v1/reddit/monitors/events",
            params=_compact(
                {
                    "monitor_id": monitor_id,
                    "since": since,
                    "limit": limit,
                    "cursor": cursor,
                    "format": format,
                }
            ),
            headers=_monitor_events_headers(resolved_format),
        )
        if resolved_format in ("jsonl", "csv"):
            return _parse_text_response(resp, resolved_format)
        return _parse_response(resp)

    def list_monitor_deliveries(
        self,
        rule_id: Optional[str] = None,
        status: Optional[str] = None,
        limit: Optional[int] = None,
        cursor: Optional[str] = None,
    ) -> Dict[str, Any]:
        resp = self._client.get(
            "/v1/reddit/monitors/deliveries",
            params=_compact(
                {
                    "rule_id": rule_id,
                    "status": status,
                    "limit": limit,
                    "cursor": cursor,
                }
            ),
        )
        return _parse_response(resp)

    def replay_monitor_delivery(
        self,
        delivery_id: str,
        expected_replay_count: int,
    ) -> Dict[str, Any]:
        encoded_id = _validate_path_id(delivery_id, "delivery_id")
        replay_count = _validate_expected_replay_count(expected_replay_count)
        return _parse_response(
            self._client.post(
                f"/v1/reddit/monitors/deliveries/{encoded_id}/replay",
                json={"expected_replay_count": replay_count},
            )
        )

    def preview_monitor(self, payload: Dict[str, Any]) -> Dict[str, Any]:
        return _parse_response(self._client.post("/v1/reddit/monitors/preview", json=payload))


class AsyncUpvotePulseClient:
    """Asynchronous client for the UpvotePulse read-only Reddit data API."""

    def __init__(
        self,
        api_key: str,
        base_url: str = DEFAULT_BASE_URL,
        timeout: float = 30.0,
        transport: Optional[httpx.AsyncBaseTransport] = None,
    ) -> None:
        self._api_key = api_key.strip()
        self._base_url = base_url.rstrip("/")
        self._client = httpx.AsyncClient(
            base_url=self._base_url,
            timeout=timeout,
            transport=transport,
            headers={
                "Accept": "application/json",
                "Authorization": f"Bearer {self._api_key}",
            },
        )

    async def aclose(self) -> None:
        await self._client.aclose()

    async def __aenter__(self) -> "AsyncUpvotePulseClient":
        return self

    async def __aexit__(self, *_: object) -> None:
        await self.aclose()

    async def get_subreddit_posts(
        self,
        subreddit: str,
        sort: Optional[str] = None,
        time: Optional[str] = None,
        limit: Optional[int] = None,
        after: Optional[str] = None,
    ) -> Dict[str, Any]:
        resp = await self._client.get(
            "/v1/reddit/subreddit/posts",
            params=_compact(
                {
                    "subreddit": subreddit,
                    "sort": sort,
                    "time": time,
                    "limit": limit,
                    "after": after,
                }
            ),
        )
        return _parse_response(resp)

    async def search_reddit_posts(
        self,
        q: str,
        subreddit: Optional[str] = None,
        sort: Optional[str] = None,
        time: Optional[str] = None,
        limit: Optional[int] = None,
        after: Optional[str] = None,
    ) -> Dict[str, Any]:
        resp = await self._client.get(
            "/v1/reddit/search",
            params=_compact(
                {
                    "q": q,
                    "subreddit": subreddit,
                    "sort": sort,
                    "time": time,
                    "limit": limit,
                    "after": after,
                }
            ),
        )
        return _parse_response(resp)

    async def get_post(
        self,
        id: Optional[str] = None,
        url: Optional[str] = None,
    ) -> Dict[str, Any]:
        if not id and not url:
            raise ValueError("Provide either id or url.")
        resp = await self._client.get("/v1/reddit/post", params=_compact({"id": id, "url": url}))
        return _parse_response(resp)

    async def get_post_comments(
        self,
        id: str,
        sort: Optional[str] = None,
        depth: Optional[int] = None,
        limit: Optional[int] = None,
    ) -> Dict[str, Any]:
        resp = await self._client.get(
            "/v1/reddit/post/comments",
            params=_compact({"id": id, "sort": sort, "depth": depth, "limit": limit}),
        )
        return _parse_response(resp)

    async def get_user_overview(self, username: str) -> Dict[str, Any]:
        resp = await self._client.get("/v1/reddit/user/overview", params={"username": username})
        return _parse_response(resp)

    async def get_user_posts(
        self,
        username: str,
        type: Optional[str] = None,
        sort: Optional[str] = None,
        limit: Optional[int] = None,
        after: Optional[str] = None,
    ) -> Dict[str, Any]:
        resp = await self._client.get(
            "/v1/reddit/user/posts",
            params=_compact(
                {
                    "username": username,
                    "type": type,
                    "sort": sort,
                    "limit": limit,
                    "after": after,
                }
            ),
        )
        return _parse_response(resp)

    async def get_account(self) -> Dict[str, Any]:
        return _parse_response(await self._client.get("/v1/account"))

    async def list_monitors(self) -> Dict[str, Any]:
        return _parse_response(await self._client.get("/v1/reddit/monitors"))

    async def create_monitor(
        self,
        payload: Dict[str, Any],
        *,
        cadence_seconds: Optional[MonitorCadenceSeconds] = None,
    ) -> Dict[str, Any]:
        body = _prepare_monitor_payload(payload, cadence_seconds)
        return _parse_response(await self._client.post("/v1/reddit/monitors", json=body))

    async def update_monitor(
        self,
        monitor_id: str,
        payload: Dict[str, Any],
        *,
        cadence_seconds: Optional[MonitorCadenceSeconds] = None,
    ) -> Dict[str, Any]:
        encoded_id = _validate_path_id(monitor_id, "monitor_id")
        body = _prepare_monitor_payload(payload, cadence_seconds)
        return _parse_response(
            await self._client.patch(f"/v1/reddit/monitors/{encoded_id}", json=body)
        )

    async def delete_monitor(self, monitor_id: str) -> Dict[str, Any]:
        encoded_id = _validate_path_id(monitor_id, "monitor_id")
        return _parse_response(
            await self._client.delete(f"/v1/reddit/monitors/{encoded_id}")
        )

    async def list_monitor_events(
        self,
        monitor_id: Optional[str] = None,
        since: Optional[str] = None,
        limit: Optional[int] = None,
        cursor: Optional[str] = None,
        format: Optional[MonitorEventFormat] = None,
    ) -> Dict[str, Any]:
        """List deduplicated monitor events or export archive pages (`jsonl`/`csv`).

        For `format="jsonl"` or `format="csv"`, `data` is the raw text body and
        `meta` includes `format`, `truncated`, `next_cursor`, and `content_type`.
        """
        resolved_format = _validate_event_format(format)
        resp = await self._client.get(
            "/v1/reddit/monitors/events",
            params=_compact(
                {
                    "monitor_id": monitor_id,
                    "since": since,
                    "limit": limit,
                    "cursor": cursor,
                    "format": format,
                }
            ),
            headers=_monitor_events_headers(resolved_format),
        )
        if resolved_format in ("jsonl", "csv"):
            return _parse_text_response(resp, resolved_format)
        return _parse_response(resp)

    async def list_monitor_deliveries(
        self,
        rule_id: Optional[str] = None,
        status: Optional[str] = None,
        limit: Optional[int] = None,
        cursor: Optional[str] = None,
    ) -> Dict[str, Any]:
        resp = await self._client.get(
            "/v1/reddit/monitors/deliveries",
            params=_compact(
                {
                    "rule_id": rule_id,
                    "status": status,
                    "limit": limit,
                    "cursor": cursor,
                }
            ),
        )
        return _parse_response(resp)

    async def replay_monitor_delivery(
        self,
        delivery_id: str,
        expected_replay_count: int,
    ) -> Dict[str, Any]:
        encoded_id = _validate_path_id(delivery_id, "delivery_id")
        replay_count = _validate_expected_replay_count(expected_replay_count)
        return _parse_response(
            await self._client.post(
                f"/v1/reddit/monitors/deliveries/{encoded_id}/replay",
                json={"expected_replay_count": replay_count},
            )
        )

    async def preview_monitor(self, payload: Dict[str, Any]) -> Dict[str, Any]:
        return _parse_response(
            await self._client.post("/v1/reddit/monitors/preview", json=payload)
        )
