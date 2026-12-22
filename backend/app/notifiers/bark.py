import httpx

from .. import netguard
from ..netguard import UnsafeURLError
from .errors import NotifierError

DEFAULT_SERVER = "https://api.day.app"


def parse_config(config: dict) -> tuple[str, str, str | None, str | None]:
    """Returns (server, device_key, group, sound) or raises ValueError."""
    server = (config.get("server") or DEFAULT_SERVER).strip().rstrip("/")
    device_key = (config.get("device_key") or "").strip()
    if not device_key:
        raise ValueError("Bark device key is required")
    try:
        url = httpx.URL(server)
    except httpx.InvalidURL:
        raise ValueError("Bark server is not a valid URL") from None
    if url.scheme not in ("http", "https") or not url.host:
        raise ValueError("Bark server must be an http:// or https:// URL")
    group = (config.get("group") or "").strip() or None
    sound = (config.get("sound") or "").strip() or None
    return server, device_key, group, sound


def send(title: str, body: str, config: dict) -> None:
    try:
        server, device_key, group, sound = parse_config(config)
    except ValueError as e:
        raise NotifierError(str(e)) from None

    payload = {"device_key": device_key, "title": title, "body": body}
    if group:
        payload["group"] = group
    if sound:
        payload["sound"] = sound

    try:
        resp = netguard.request("POST", f"{server}/push", json=payload, timeout=10)
        resp.raise_for_status()
        data = resp.json() if resp.content else {}
    except UnsafeURLError as e:
        raise NotifierError(f"Bark server: {e}") from None
    except (httpx.HTTPError, httpx.InvalidURL) as e:
        raise NotifierError(f"Bark error: {e}") from e
    except ValueError:
        data = {}

    if isinstance(data, dict) and data.get("code") not in (None, 200):
        raise NotifierError(f"Bark error: {data.get('message') or data.get('code')}")
