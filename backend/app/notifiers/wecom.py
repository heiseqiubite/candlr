import httpx

from .. import netguard
from ..netguard import UnsafeURLError
from .errors import NotifierError


def parse_config(config: dict) -> str:
    webhook_url = (config.get("webhook_url") or "").strip()
    if not webhook_url:
        raise ValueError("WeCom webhook URL is required")
    try:
        url = httpx.URL(webhook_url)
    except httpx.InvalidURL:
        raise ValueError("WeCom webhook is not a valid URL") from None
    if url.scheme not in ("http", "https") or not url.host:
        raise ValueError("WeCom webhook must be an http:// or https:// URL")
    return webhook_url


def send(title: str, body: str, config: dict) -> None:
    try:
        webhook_url = parse_config(config)
    except ValueError as e:
        raise NotifierError(str(e)) from None

    payload = {"msgtype": "text", "text": {"content": f"{title}\n{body}"}}
    try:
        resp = netguard.request("POST", webhook_url, json=payload, timeout=10)
        resp.raise_for_status()
        data = resp.json() if resp.content else {}
    except UnsafeURLError as e:
        raise NotifierError(f"WeCom webhook: {e}") from None
    except (httpx.HTTPError, httpx.InvalidURL) as e:
        raise NotifierError(f"WeCom error: {e}") from e
    except ValueError:
        data = {}

    if isinstance(data, dict) and data.get("errcode", 0) != 0:
        raise NotifierError(f"WeCom error: {data.get('errmsg') or data.get('errcode')}")
