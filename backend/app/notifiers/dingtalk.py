import base64
import hashlib
import hmac
import time
from urllib.parse import urlencode

import httpx

from .. import netguard
from ..netguard import UnsafeURLError
from .errors import NotifierError


def parse_config(config: dict) -> tuple[str, str | None]:
    webhook_url = (config.get("webhook_url") or "").strip()
    if not webhook_url:
        raise ValueError("DingTalk webhook URL is required")
    try:
        url = httpx.URL(webhook_url)
    except httpx.InvalidURL:
        raise ValueError("DingTalk webhook is not a valid URL") from None
    if url.scheme not in ("http", "https") or not url.host:
        raise ValueError("DingTalk webhook must be an http:// or https:// URL")
    secret = (config.get("secret") or "").strip() or None
    return webhook_url, secret


def _signed_url(webhook_url: str, secret: str) -> str:
    timestamp = str(round(time.time() * 1000))
    to_sign = f"{timestamp}\n{secret}".encode("utf-8")
    digest = hmac.new(secret.encode("utf-8"), to_sign, digestmod=hashlib.sha256).digest()
    sign = base64.b64encode(digest).decode("utf-8")
    sep = "&" if "?" in webhook_url else "?"
    return f"{webhook_url}{sep}{urlencode({'timestamp': timestamp, 'sign': sign})}"


def send(title: str, body: str, config: dict) -> None:
    try:
        webhook_url, secret = parse_config(config)
    except ValueError as e:
        raise NotifierError(str(e)) from None

    target_url = _signed_url(webhook_url, secret) if secret else webhook_url
    payload = {"msgtype": "text", "text": {"content": f"{title}\n{body}"}}

    try:
        resp = netguard.request("POST", target_url, json=payload, timeout=10)
        resp.raise_for_status()
        data = resp.json() if resp.content else {}
    except UnsafeURLError as e:
        raise NotifierError(f"DingTalk webhook: {e}") from None
    except (httpx.HTTPError, httpx.InvalidURL) as e:
        raise NotifierError(f"DingTalk error: {e}") from e
    except ValueError:
        data = {}

    if isinstance(data, dict) and data.get("errcode", 0) != 0:
        raise NotifierError(f"DingTalk error: {data.get('errmsg') or data.get('errcode')}")
