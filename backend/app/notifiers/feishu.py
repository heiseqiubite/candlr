import base64
import hashlib
import hmac
import time

import httpx

from .. import netguard
from ..netguard import UnsafeURLError
from .errors import NotifierError


def parse_config(config: dict) -> tuple[str, str | None]:
    webhook_url = (config.get("webhook_url") or "").strip()
    if not webhook_url:
        raise ValueError("Feishu webhook URL is required")
    try:
        url = httpx.URL(webhook_url)
    except httpx.InvalidURL:
        raise ValueError("Feishu webhook is not a valid URL") from None
    if url.scheme not in ("http", "https") or not url.host:
        raise ValueError("Feishu webhook must be an http:// or https:// URL")
    secret = (config.get("secret") or "").strip() or None
    return webhook_url, secret


def _sign(timestamp: str, secret: str) -> str:
    # Per Feishu custom bot spec: HMAC-SHA256 with key="{timestamp}\n{secret}" and empty message.
    key = f"{timestamp}\n{secret}".encode("utf-8")
    return base64.b64encode(hmac.new(key, b"", digestmod=hashlib.sha256).digest()).decode("utf-8")


def send(title: str, body: str, config: dict) -> None:
    try:
        webhook_url, secret = parse_config(config)
    except ValueError as e:
        raise NotifierError(str(e)) from None

    payload: dict = {"msg_type": "text", "content": {"text": f"{title}\n{body}"}}
    if secret:
        timestamp = str(int(time.time()))
        payload["timestamp"] = timestamp
        payload["sign"] = _sign(timestamp, secret)

    try:
        resp = netguard.request("POST", webhook_url, json=payload, timeout=10)
        resp.raise_for_status()
        data = resp.json() if resp.content else {}
    except UnsafeURLError as e:
        raise NotifierError(f"Feishu webhook: {e}") from None
    except (httpx.HTTPError, httpx.InvalidURL) as e:
        raise NotifierError(f"Feishu error: {e}") from e
    except ValueError:
        data = {}

    if isinstance(data, dict):
        code = data.get("code")
        status_code = data.get("StatusCode")
        if (code is not None and code != 0) or (status_code is not None and status_code != 0):
            raise NotifierError(f"Feishu error: {data.get('msg') or data.get('StatusMessage') or code or status_code}")
