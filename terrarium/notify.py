"""Where the notifications go: ntfy, Telegram, a webhook (Slack, Discord, Mattermost, Gotify, Home
Assistant...) or e-mail. Standard library only.

  TERRARIUM_NTFY=https://ntfy.sh/my-garden-topic     (+ TERRARIUM_NTFY_TOKEN for a protected server)
  TERRARIUM_TELEGRAM_TOKEN=123456:ABC...  TERRARIUM_TELEGRAM_CHAT=-100123456
  TERRARIUM_WEBHOOK=https://hooks.example/...        (several: comma-separated)
  TERRARIUM_SMTP=smtps://user:password@smtp.example.com   TERRARIUM_MAIL_TO=me@example.com
     (smtp://... uses STARTTLS on port 587; TERRARIUM_MAIL_FROM, default the SMTP user)

A message is {"title", "text", "severity": bad|warn|info|ok, "url": link or None, "events": [...]}.
Secrets (tokens, passwords, webhook URLs) never appear in the logs: channels are logged by kind.
"""
from __future__ import annotations

import json
import logging
import smtplib
import ssl
import urllib.error
import urllib.request
from email.message import EmailMessage
from urllib.parse import unquote, urlsplit

from . import __version__

log = logging.getLogger("terrarium.notify")
PRIORITY = {"bad": 4, "warn": 3, "info": 2, "ok": 2}
TAGS = {"bad": "rotating_light", "warn": "warning", "info": "seedling", "ok": "white_check_mark"}


class _NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


_OPENER = urllib.request.build_opener(_NoRedirect)


def _post(url: str, payload: dict, headers: dict | None = None, timeout: float = 10.0) -> None:
    req = urllib.request.Request(url, data=json.dumps(payload).encode(), method="POST", headers={
        "Content-Type": "application/json", "User-Agent": f"terrarium/{__version__}", **(headers or {})})
    try:
        with _OPENER.open(req, timeout=timeout) as r:     # http(s) only, checked when configured
            r.read(4096)
    except urllib.error.HTTPError as e:
        raise RuntimeError(f"HTTP {e.code}") from None    # never the URL: it can hold a token
    except (urllib.error.URLError, OSError) as e:
        raise RuntimeError(type(getattr(e, "reason", e)).__name__) from None


def _http_url(url: str, what: str) -> str:
    if urlsplit(url).scheme not in ("http", "https") or not urlsplit(url).hostname:
        raise ValueError(f"{what} must be an http(s):// URL")
    return url


class Ntfy:
    kind = "ntfy"

    def __init__(self, url: str, token: str = ""):
        u = urlsplit(_http_url(url.rstrip("/"), "TERRARIUM_NTFY"))
        self.base, self.topic = f"{u.scheme}://{u.netloc}", u.path.strip("/")
        if not self.topic or "/" in self.topic:
            raise ValueError("TERRARIUM_NTFY must be https://server/topic")
        self.token = token

    def send(self, m: dict) -> None:
        body = {"topic": self.topic, "title": m["title"], "message": m["text"],
                "priority": PRIORITY.get(m["severity"], 3), "tags": [TAGS.get(m["severity"], "seedling")]}
        if m.get("url"):
            body["click"] = m["url"]
        _post(self.base, body, {"Authorization": f"Bearer {self.token}"} if self.token else None)


class Telegram:
    kind = "telegram"

    def __init__(self, token: str, chat: str):
        if ":" not in token or not chat:
            raise ValueError("TERRARIUM_TELEGRAM_TOKEN is the bot token from @BotFather, TERRARIUM_TELEGRAM_CHAT the chat id")
        self.token, self.chat = token, chat

    def send(self, m: dict) -> None:
        text = f"{m['title']}\n\n{m['text']}" + (f"\n\n{m['url']}" if m.get("url") else "")
        _post(f"https://api.telegram.org/bot{self.token}/sendMessage",
              {"chat_id": self.chat, "text": text[:4000], "disable_web_page_preview": True})


class Webhook:
    """A JSON POST with text, content and message: what Slack, Discord, Mattermost and Gotify read."""

    kind = "webhook"

    def __init__(self, url: str):
        self.url = _http_url(url, "TERRARIUM_WEBHOOK")

    def send(self, m: dict) -> None:
        full = f"{m['title']}\n{m['text']}" + (f"\n{m['url']}" if m.get("url") else "")
        _post(self.url, {"text": full, "content": full[:1990], "title": m["title"], "message": m["text"],
                         "priority": PRIORITY.get(m["severity"], 3) * 2, "severity": m["severity"],
                         "url": m.get("url"), "events": m.get("events", []), "source": "terrarium"})


class Email:
    kind = "email"

    def __init__(self, url: str, to: str, sender: str = ""):
        u = urlsplit(url)
        if u.scheme not in ("smtp", "smtps") or not u.hostname:
            raise ValueError("TERRARIUM_SMTP must be smtp://user:password@host:587 or smtps://user:password@host:465")
        if not to:
            raise ValueError("TERRARIUM_MAIL_TO is needed with TERRARIUM_SMTP")
        self.tls = u.scheme == "smtps"
        self.host, self.port = u.hostname, u.port or (465 if self.tls else 587)
        self.user, self.password = unquote(u.username or ""), unquote(u.password or "")
        self.to = [a.strip() for a in to.split(",") if a.strip()]
        self.sender = sender or (self.user if "@" in self.user else f"terrarium@{self.host}")

    def send(self, m: dict) -> None:
        msg = EmailMessage()
        msg["Subject"], msg["From"], msg["To"] = m["title"], self.sender, ", ".join(self.to)
        msg.set_content(m["text"] + (f"\n\n{m['url']}" if m.get("url") else "") + "\n\n— Terrarium\n")
        ctx = ssl.create_default_context()
        try:
            if self.tls:
                with smtplib.SMTP_SSL(self.host, self.port, timeout=15, context=ctx) as s:
                    self._deliver(s, msg)
            else:
                with smtplib.SMTP(self.host, self.port, timeout=15) as s:
                    s.starttls(context=ctx)
                    self._deliver(s, msg)
        except (smtplib.SMTPException, OSError) as e:
            raise RuntimeError(type(e).__name__) from None

    def _deliver(self, s, msg) -> None:
        if self.user:
            s.login(self.user, self.password)
        s.send_message(msg)


def from_env(env) -> list:
    """Every channel configured in the environment. Raises ValueError for a malformed one."""
    out: list = []
    if env.get("TERRARIUM_NTFY"):
        out.append(Ntfy(env["TERRARIUM_NTFY"], env.get("TERRARIUM_NTFY_TOKEN", "")))
    if env.get("TERRARIUM_TELEGRAM_TOKEN") or env.get("TERRARIUM_TELEGRAM_CHAT"):
        out.append(Telegram(env.get("TERRARIUM_TELEGRAM_TOKEN", ""), env.get("TERRARIUM_TELEGRAM_CHAT", "")))
    for url in [u.strip() for u in env.get("TERRARIUM_WEBHOOK", "").split(",") if u.strip()]:
        out.append(Webhook(url))
    if env.get("TERRARIUM_SMTP"):
        out.append(Email(env["TERRARIUM_SMTP"], env.get("TERRARIUM_MAIL_TO", ""), env.get("TERRARIUM_MAIL_FROM", "")))
    return out


def deliver(channels: list, m: dict) -> list[tuple[str, str | None]]:
    """Send to every channel; [(kind, None or the error)]. One broken channel does not stop the others."""
    res = []
    for c in channels:
        try:
            c.send(m)
            res.append((c.kind, None))
        except Exception as e:   # noqa: BLE001 - report and carry on
            log.warning("notification via %s failed: %s", c.kind, e)
            res.append((c.kind, str(e)))
    return res
