from __future__ import annotations

from typing import Optional


class UpvotePulseAPIError(Exception):
    """Raised when the UpvotePulse API returns a non-2xx HTTP status."""

    def __init__(
        self,
        status_code: int,
        message: str = "",
        code: Optional[str] = None,
        request_id: Optional[str] = None,
        raw_body: str = "",
    ) -> None:
        self.status_code = status_code
        self.code = code
        self.message = message
        self.request_id = request_id
        self.raw_body = raw_body
        detail = f" ({code})" if code else ""
        suffix = f": {message}" if message else ""
        super().__init__(f"UpvotePulse HTTP {status_code}{detail}{suffix}")
