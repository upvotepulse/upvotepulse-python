from __future__ import annotations

import hashlib
import hmac
import time
from typing import Optional

WEBHOOK_TIMESTAMP_HEADER = "X-UpvotePulse-Timestamp"
WEBHOOK_SIGNATURE_HEADER = "X-UpvotePulse-Signature"
WEBHOOK_EVENT_ID_HEADER = "X-UpvotePulse-Event-Id"
WEBHOOK_DELIVERY_ID_HEADER = "X-UpvotePulse-Delivery-Id"

DEFAULT_WEBHOOK_TOLERANCE_SECONDS = 300


def verify_upvotepulse_webhook(
    secret: str,
    raw_body: bytes,
    timestamp_header: Optional[str],
    signature_header: Optional[str],
    tolerance_seconds: int = DEFAULT_WEBHOOK_TOLERANCE_SECONDS,
    now: Optional[float] = None,
) -> bool:
    """Verify HMAC-SHA256 webhook signature over '${timestamp}.${rawBody}'."""
    if not secret or not timestamp_header or not signature_header:
        return False
    try:
        ts = int(timestamp_header.strip())
    except (TypeError, ValueError):
        return False

    current_time = time.time() if now is None else now
    if abs(int(current_time) - ts) > tolerance_seconds:
        return False

    parts = {}
    for item in signature_header.split(","):
        if "=" in item:
            k, v = item.split("=", 1)
            parts[k.strip()] = v.strip()

    if parts.get("t") != str(ts) or not parts.get("v1"):
        return False

    signed_payload = f"{ts}.".encode("utf-8") + raw_body
    expected = hmac.new(
        secret.encode("utf-8"), signed_payload, hashlib.sha256
    ).hexdigest()
    return hmac.compare_digest(parts["v1"].lower(), expected)
