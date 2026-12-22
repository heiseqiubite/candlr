import httpx

from .. import netguard
from ..netguard import UnsafeURLError
from .errors import NotifierError


def parse_config(config: dict) -> tuple[str, str | None]:
    webhook_url = (config.get("url") or "").strip()
    if not webhook_url:
        raise ValueError("Webhook URL is required")
    try:
        url = httpx.URL(webhook_url)
    except httpx.InvalidURL:
        raise ValueError("Webhook URL is not valid") from None
    if url.scheme not in ("http", "https") or not url.host:
        raise ValueError("Webhook URL must be an http:// or https:// URL")
    auth_header = (config.get("auth_header") or "").strip() or None
    if auth_header and ("\r" in auth_header or "\n" in auth_header):
        raise ValueError("Authorization header must not contain newlines")
    return webhook_url, auth_header


def send(title: str, body: str, config: dict) -> None:
    try:
        webhook_url, auth_header = parse_config(config)
    except ValueError as e:
        raise NotifierError(str(e)) from None

    headers = {"Authorization": auth_header} if auth_header else None
    payload = {
        "title": title,
        "body": body,
        "message": f"{title}\n{body}",
        "source": "candlr",
    }

    try:
        resp = netguard.request("POST", webhook_url, json=payload, headers=headers, timeout=10)
        resp.raise_for_status()
    except UnsafeURLError as e:
        raise NotifierError(f"Webhook URL: {e}") from None
    except (httpx.HTTPError, httpx.InvalidURL) as e:
        raise NotifierError(f"Webhook error: {e}") from e
