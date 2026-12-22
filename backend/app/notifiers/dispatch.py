from sqlalchemy.orm import Session

from ..models import User
from . import email as email_notifier
from . import ntfy as ntfy_notifier
from . import discord as discord_notifier
from . import telegram as telegram_notifier
from . import pushover as pushover_notifier
from . import gotify as gotify_notifier
from . import bark as bark_notifier
from . import wecom as wecom_notifier
from . import feishu as feishu_notifier
from . import dingtalk as dingtalk_notifier
from . import serverchan as serverchan_notifier
from . import webhook as webhook_notifier
from . import webpush as webpush_notifier
from .errors import NotifierError

_SENDERS = {
    "email": lambda db, user, title, body, config: email_notifier.send(user.email, title, body, config),
    "ntfy": lambda db, user, title, body, config: ntfy_notifier.send(title, body, config),
    "discord": lambda db, user, title, body, config: discord_notifier.send(title, body, config),
    "telegram": lambda db, user, title, body, config: telegram_notifier.send(title, body, config),
    "pushover": lambda db, user, title, body, config: pushover_notifier.send(title, body, config),
    "gotify": lambda db, user, title, body, config: gotify_notifier.send(title, body, config),
    "bark": lambda db, user, title, body, config: bark_notifier.send(title, body, config),
    "wecom": lambda db, user, title, body, config: wecom_notifier.send(title, body, config),
    "feishu": lambda db, user, title, body, config: feishu_notifier.send(title, body, config),
    "dingtalk": lambda db, user, title, body, config: dingtalk_notifier.send(title, body, config),
    "serverchan": lambda db, user, title, body, config: serverchan_notifier.send(title, body, config),
    "webhook": lambda db, user, title, body, config: webhook_notifier.send(title, body, config),
}


def send(db: Session, user: User, channel: str, config: dict, title: str, body: str, *, url: str | None = None) -> None:
    """Sends one message on one channel. Raises NotifierError on failure.

    Used both by the settings page's "send test" button, and by the
    reminder worker.
    """
    if channel == "webpush":
        webpush_notifier.send(db, user.id, title, body, url=url)
        return
    sender = _SENDERS.get(channel)
    if not sender:
        raise NotifierError(f"Unknown channel: {channel}")
    sender(db, user, title, body, config or {})
