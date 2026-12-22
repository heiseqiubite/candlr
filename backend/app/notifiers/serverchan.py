import re

import httpx

from .. import netguard
from ..netguard import UnsafeURLError
from .errors import NotifierError

_SAFE_KEY_RE = re.compile(r"^[A-Za-z0-9_-]+$")
_SC3_KEY_RE = re.compile(r"^sctp(\d+)t", re.IGNORECASE)


def parse_config(config: dict) -> tuple[str, str]:
    """Returns (sendkey, endpoint_url) for ServerChan Turbo or ServerChan³."""
    sendkey = (config.get("sendkey") or "").strip()
    if not sendkey:
        raise ValueError("ServerChan SendKey is required")
    if not _SAFE_KEY_RE.match(sendkey):
        raise ValueError("ServerChan SendKey contains invalid characters")
    match = _SC3_KEY_RE.match(sendkey)
    if match:
        uid = match.group(1)
        url = f"https://{uid}.push.ft07.com/send/{sendkey}.send"
    else:
        url = f"https://sctapi.ftqq.com/{sendkey}.send"
    return sendkey, url


def send(title: str, body: str, config: dict) -> None:
    try:
        _, url = parse_config(config)
    except ValueError as e:
        raise NotifierError(str(e)) from None

    try:
        resp = netguard.request("POST", url, json={"title": title, "desp": body}, timeout=10)
        resp.raise_for_status()
        data = resp.json() if resp.content else {}
    except UnsafeURLError as e:
        raise NotifierError(f"ServerChan: {e}") from None
    except (httpx.HTTPError, httpx.InvalidURL) as e:
        raise NotifierError(f"ServerChan error: {e}") from e
    except ValueError:
        data = {}

    if isinstance(data, dict) and data.get("code", 0) != 0:
        raise NotifierError(f"ServerChan error: {data.get('message') or data.get('info') or data.get('code')}")
