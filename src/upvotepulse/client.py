from __future__ import annotations

from typing import Any, Dict, Optional

import httpx

from .exceptions import UpvotePulseAPIError

DEFAULT_BASE_URL = "https://upvotepulse.com"


def _compact(params: Dict[str, Any]) -> Dict[str, Any]:
    return {k: v for k, v in params.items() if v is not None and v != ""}


def _parse_response(resp: httpx.Response) -> Dict[str, Any]:
    if resp.status_code < 200 or resp.status_code >= 300:
        code = None
        message = ""
        try:
            payload = resp.json()
            if isinstance(payload, dict):
                code = payload.get("code") or payload.get("error")
                message = str(payload.get("message") or "")
        except ValueError:
            pass
        raise UpvotePulseAPIError(
            status_code=resp.status_code,
            message=message,
            code=str(code) if code else None,
            request_id=resp.headers.get("X-Request-Id"),
            raw_body=resp.text,
        )
    data = resp.json()
    if isinstance(data, dict):
        return {
            "data": data,
            "meta": {
                "cache_status": resp.headers.get("X-Cache"),
                "credits_used": resp.headers.get("X-Credits-Used"),
                "credits_remaining": resp.headers.get("X-Credits-Remaining"),
                "request_id": resp.headers.get("X-Request-Id"),
            },
        }
    return {"data": data, "meta": {}}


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

    def list_monitor_events(
        self,
        monitor_id: Optional[str] = None,
        since: Optional[str] = None,
        limit: Optional[int] = None,
        cursor: Optional[str] = None,
    ) -> Dict[str, Any]:
        resp = self._client.get(
            "/v1/reddit/monitors/events",
            params=_compact(
                {
                    "monitor_id": monitor_id,
                    "since": since,
                    "limit": limit,
                    "cursor": cursor,
                }
            ),
        )
        return _parse_response(resp)

    def list_monitor_deliveries(
        self,
        monitor_id: Optional[str] = None,
        status: Optional[str] = None,
        limit: Optional[int] = None,
        cursor: Optional[str] = None,
    ) -> Dict[str, Any]:
        resp = self._client.get(
            "/v1/reddit/monitors/deliveries",
            params=_compact(
                {
                    "monitor_id": monitor_id,
                    "status": status,
                    "limit": limit,
                    "cursor": cursor,
                }
            ),
        )
        return _parse_response(resp)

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

    async def list_monitor_events(
        self,
        monitor_id: Optional[str] = None,
        since: Optional[str] = None,
        limit: Optional[int] = None,
        cursor: Optional[str] = None,
    ) -> Dict[str, Any]:
        resp = await self._client.get(
            "/v1/reddit/monitors/events",
            params=_compact(
                {
                    "monitor_id": monitor_id,
                    "since": since,
                    "limit": limit,
                    "cursor": cursor,
                }
            ),
        )
        return _parse_response(resp)

    async def list_monitor_deliveries(
        self,
        monitor_id: Optional[str] = None,
        status: Optional[str] = None,
        limit: Optional[int] = None,
        cursor: Optional[str] = None,
    ) -> Dict[str, Any]:
        resp = await self._client.get(
            "/v1/reddit/monitors/deliveries",
            params=_compact(
                {
                    "monitor_id": monitor_id,
                    "status": status,
                    "limit": limit,
                    "cursor": cursor,
                }
            ),
        )
        return _parse_response(resp)

    async def preview_monitor(self, payload: Dict[str, Any]) -> Dict[str, Any]:
        return _parse_response(await self._client.post("/v1/reddit/monitors/preview", json=payload))
