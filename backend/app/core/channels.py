"""Pluggable notification channels.

An abstraction over *how* a notification leaves the platform, mirroring the
``storage`` and ``payments`` seams. Each :class:`ChannelProvider` knows whether
it is ``configured`` (has the credentials/endpoint it needs) and how to
``send`` a :class:`ChannelMessage`.

Providers with live implementations:

- ``log``   — always configured; writes to the application log. The dev/test
              default so nothing external is required and routing is observable.
- ``email`` — SMTP; configured when ``VS_SMTP_HOST`` is set. With ``VS_SMTP_RELAY_HOST`` set too
              there are two routes: the sending service first, the mailbox when it fails or is
              full (see :class:`EmailSmtpProvider`).
- ``slack`` — incoming webhook; configured when ``VS_SLACK_WEBHOOK`` is set.

Channels without a provider yet (``sms``/``whatsapp``/``push``/``teams``) resolve
to :data:`None`; the dispatcher records those routes as ``skipped`` until the
vendor infra is wired (see the deferred-infra items).

NOTE: sends currently happen inline within the caller's request. That is safe
for the ``log`` default (no I/O) and guarded by try/except for real providers;
moving fan-out onto an async queue (Celery/Redis) is the production hardening
step and is deliberately deferred.
"""

from __future__ import annotations

import asyncio
import hashlib
import logging
import os
import smtplib
import ssl
from dataclasses import dataclass
from email.message import EmailMessage
from email.utils import formatdate, make_msgid
from typing import Protocol, runtime_checkable

import httpx

from app.core.config import settings
from app.modules.notifications.models import NotificationChannel

logger = logging.getLogger("vidhisangh.notifications")


@dataclass(slots=True)
class ChannelMessage:
    to_email: str | None
    to_name: str | None
    subject: str
    body: str
    link: str | None = None
    html: str | None = None
    unsubscribe_url: str | None = None
    # Mail nobody is waiting for (the digest, an announcement): it stops short of a route's
    # hourly number so that verification and reset mail always has room.
    bulk: bool = False


@runtime_checkable
class ChannelProvider(Protocol):
    name: str
    configured: bool

    async def send(self, message: ChannelMessage) -> None: ...


def address_ref(address: str | None) -> str:
    """A short, stable reference for a recipient address for log lines —
    ``sha256(lower(address))[:12]`` — so routing stays traceable without the
    journal ever holding an e-mail address or name (audit P-12)."""
    if not address:
        return "-"
    return hashlib.sha256(address.strip().lower().encode()).hexdigest()[:12]


class LogProvider:
    """Always-available provider that logs instead of sending. Keeps routing
    observable in dev/test without any external dependency. Logs only a hash
    prefix of the recipient, never the address or the body."""

    name = "log"
    configured = True

    async def send(self, message: ChannelMessage) -> None:
        logger.info(
            "notify[log] to=%s subject=%s", address_ref(message.to_email or message.to_name), message.subject
        )


# Titan's server waits for a reverse-DNS lookup of our IP before its greeting
# (8-11 s for a host without a PTR record). Delivery runs in the background
# worker, so a generous timeout costs nothing and avoids minute-long retries.
SMTP_TIMEOUT_SECONDS = 30


class MailQuotaReached(Exception):  # noqa: N818 - it is a state to wait out, not a fault
    """Every route that could take the message has used its hourly number. Nothing was sent;
    ``retry_after`` is about how many seconds until there is room again."""

    def __init__(self, retry_after: int = 600) -> None:
        super().__init__(f"every mail route is at its hourly number; room in about {retry_after}s")
        self.retry_after = retry_after


@dataclass(slots=True)
class MailRoute:
    """One way out for member mail: the sending service (``relay``) or the mailbox."""

    name: str
    host: str
    port: int
    user: str
    password: str
    sender: str
    use_tls: bool
    use_ssl: bool
    hourly_limit: int = 0
    tag: str | None = None

    @property
    def configured(self) -> bool:
        return bool(self.host and (not self.user or self.password))


_QUOTA_WORDS = ("quota", "limit", "rate", "too many")


def _recipient_problem(exc: Exception) -> bool:
    """The server refused this address, not us: another route would fare no better. A mailbox
    over its quota also answers with a refused recipient (Titan: ``550 5.4.6 Sender Hourly Quota
    Exceeded``); that one is the route's trouble."""
    if not isinstance(exc, smtplib.SMTPRecipientsRefused):
        return False
    return not any(word in str(exc).lower() for word in _QUOTA_WORDS)


class EmailSmtpProvider:
    """Member mail over SMTP, by up to two routes.

    ``VS_SMTP_RELAY_*`` (a sending service) is tried first when set, then ``VS_SMTP_*`` (the
    mailbox). A route that fails, or has used its hourly number, is passed over for that message;
    the failure is counted and after ``MAIL_ALARM_AFTER_MINUTES`` of nothing but failures the
    owner is told by the other route and on their phone (``app.core.mail_watch``). In December
    2026 the single mailbox refused mail for its hourly quota and then for three days outright,
    and nothing took over or said so.
    """

    name = "email"

    def __init__(self) -> None:
        self.host = settings.SMTP_HOST or ""
        self.port = settings.SMTP_PORT
        self.user = settings.SMTP_USER or ""
        self.password = settings.smtp_password
        self.sender = settings.SMTP_FROM or self.user or "no-reply@vidhisangh.com"
        self.use_tls = settings.SMTP_TLS
        self.use_ssl = settings.SMTP_SSL
        mailbox = MailRoute(
            "mailbox", self.host, self.port, self.user, self.password, self.sender,
            self.use_tls, self.use_ssl, hourly_limit=settings.SMTP_HOURLY_LIMIT,
        )
        relay = MailRoute(
            "relay", settings.SMTP_RELAY_HOST or "", settings.SMTP_RELAY_PORT,
            settings.SMTP_RELAY_USER or "", settings.smtp_relay_password,
            settings.SMTP_RELAY_FROM or self.sender, settings.SMTP_RELAY_TLS,
            settings.SMTP_RELAY_SSL, hourly_limit=settings.SMTP_RELAY_HOURLY_LIMIT,
            tag=settings.SMTP_RELAY_TAG or None,
        )
        self._mailbox = mailbox
        self.routes: list[MailRoute] = [route for route in (relay, mailbox) if route.configured]

    @property
    def configured(self) -> bool:
        return bool(self.routes)

    async def send(self, message: ChannelMessage) -> None:
        await self.deliver(message, self.routes)

    async def deliver(
        self, message: ChannelMessage, routes: list[MailRoute], *, watch: bool = True
    ) -> str:
        """Send by the first of ``routes`` that takes the message; returns its name."""
        from app.core import mail_watch  # imports this module

        if not message.to_email:
            raise ValueError("no recipient email address")
        if not routes:
            raise RuntimeError("SMTP is not configured")
        error: Exception | None = None
        waits: list[int] = []
        for route in routes:
            if wait := await mail_watch.room_in(route, bulk=message.bulk):
                waits.append(wait)
                continue
            try:
                await asyncio.to_thread(self._send_via, route, message)
            except Exception as exc:
                if _recipient_problem(exc):
                    raise
                error = exc
                logger.warning("mail route %s failed: %s", route.name, type(exc).__name__)
                if watch:
                    await mail_watch.failed(self, route, exc)
                continue
            await mail_watch.sent(self, route)
            return route.name
        if error is not None:
            raise error
        raise MailQuotaReached(min(waits) if waits else mail_watch.BUCKET_SECONDS)

    async def check(self, route: MailRoute) -> None:
        """Log in to the route and leave: raises what a send would raise, sends nothing."""
        await asyncio.to_thread(self._connect, route, None)

    def _send(self, message: ChannelMessage) -> None:
        """One blocking send by the first route (the mailbox when it is the only one)."""
        self._send_via(self.routes[0] if self.routes else self._mailbox, message)

    def _send_via(self, route: MailRoute, message: ChannelMessage) -> None:
        if not message.to_email:
            raise ValueError("no recipient email address")
        email = EmailMessage()
        email["From"] = route.sender
        email["To"] = message.to_email
        email["Subject"] = message.subject
        email["Date"] = formatdate(localtime=False, usegmt=True)
        email["Message-ID"] = make_msgid(domain=route.sender.rsplit("@", 1)[-1].rstrip(">"))
        if route.tag:
            # Brevo files statistics and webhook events under this tag; the invitations use
            # "invitation", and the outreach webhook ignores every other tag.
            email["X-Mailin-Tag"] = route.tag
        if message.unsubscribe_url:
            email["List-Unsubscribe"] = f"<{message.unsubscribe_url}>"
            email["List-Unsubscribe-Post"] = "List-Unsubscribe=One-Click"
        body = message.body
        if message.link:
            body = f"{body}\n\n{message.link}"
        email.set_content(body)
        if message.html:
            email.add_alternative(message.html, subtype="html")
        self._connect(route, email)

    def _connect(self, route: MailRoute, email: EmailMessage | None) -> None:
        """Connect and log in; send ``email`` when there is one."""
        # Blocking SMTP I/O: callers run this in a thread so requests remain responsive.
        if route.use_ssl:
            connection = smtplib.SMTP_SSL(
                route.host,
                route.port,
                timeout=SMTP_TIMEOUT_SECONDS,
                context=ssl.create_default_context(),
            )
        else:
            connection = smtplib.SMTP(route.host, route.port, timeout=SMTP_TIMEOUT_SECONDS)
        try:
            if route.use_tls and not route.use_ssl:
                connection.starttls(context=ssl.create_default_context())
            if route.user:
                connection.login(route.user, route.password)
            if email is not None:
                connection.send_message(email)
            # Acceptance is definitive even if the server drops the QUIT reply.
            # Retrying that case would send duplicate alerts/verification links.
            try:
                connection.quit()
            except smtplib.SMTPServerDisconnected:
                pass
        finally:
            connection.close()


class SlackWebhookProvider:
    name = "slack"

    def __init__(self) -> None:
        self.webhook = getattr(settings, "SLACK_WEBHOOK", None) or os.environ.get("VS_SLACK_WEBHOOK", "")

    @property
    def configured(self) -> bool:
        return bool(self.webhook)

    async def send(self, message: ChannelMessage) -> None:
        text = f"*{message.subject}*\n{message.body}"
        if message.link:
            text = f"{text}\n{message.link}"
        async with httpx.AsyncClient(timeout=10) as client:
            resp = await client.post(self.webhook, json={"text": text})
            resp.raise_for_status()


class ChannelRegistry:
    """Resolves a :class:`NotificationChannel` to its provider (or ``None``)."""

    def __init__(self, providers: dict[NotificationChannel, ChannelProvider]) -> None:
        self._providers = providers

    def provider_for(self, channel: NotificationChannel) -> ChannelProvider | None:
        return self._providers.get(channel)


_registry: ChannelRegistry | None = None


def _build_registry() -> ChannelRegistry:
    email = EmailSmtpProvider()
    slack = SlackWebhookProvider()
    return ChannelRegistry(
        {
            # in_app is handled directly by the notifications service, not here.
            NotificationChannel.EMAIL: email if email.configured else LogProvider(),
            NotificationChannel.SLACK: slack if slack.configured else LogProvider(),
            # sms / whatsapp / push / teams: no provider yet → recorded as skipped.
        }
    )


def get_channels() -> ChannelRegistry:
    """Process-wide channel registry, built once from the environment."""
    global _registry
    if _registry is None:
        _registry = _build_registry()
    return _registry


def reset_channels() -> None:
    """Test hook: force the registry to rebuild (e.g. after changing env vars)."""
    global _registry
    _registry = None
