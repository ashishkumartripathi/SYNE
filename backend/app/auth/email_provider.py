"""Provider-neutral email delivery boundary for verification and recovery."""

from __future__ import annotations

import smtplib
import ssl
from dataclasses import dataclass
from email.message import EmailMessage as StdEmailMessage
from typing import Protocol


class EmailDeliveryError(RuntimeError):
    """Base error for transactional email delivery."""


class EmailProviderUnconfiguredError(EmailDeliveryError):
    """Raised when verification or recovery email is requested without a configured provider."""


@dataclass(frozen=True)
class EmailDispatch:
    """Outbound transactional email payload."""

    to_email: str
    subject: str
    text_body: str


class EmailDeliveryProvider(Protocol):
    """Abstraction implemented by production email transports or test doubles."""

    def is_configured(self) -> bool:
        """Return True when real email delivery is ready."""

    def send(self, dispatch: EmailDispatch) -> None:
        """Deliver the email or raise EmailDeliveryError."""


class UnconfiguredEmailDeliveryProvider:
    """Fail-closed default provider when no email transport is configured."""

    def is_configured(self) -> bool:
        return False

    def send(self, dispatch: EmailDispatch) -> None:
        raise EmailProviderUnconfiguredError(
            "Email delivery is not configured on this server. "
            "Configure SIGNARY_EMAIL_PROVIDER=smtp and SMTP credentials to send verification or recovery emails."
        )


@dataclass(frozen=True)
class SmtpConfig:
    """Production SMTP configuration read from environment settings."""

    host: str
    port: int
    from_address: str
    username: str = ""
    password: str = ""
    use_starttls: bool = True
    use_ssl: bool = False
    timeout_seconds: float = 10.0


class SmtpEmailDeliveryProvider:
    """Standards-compliant SMTP transport without hardcoding any vendor SDK."""

    def __init__(self, config: SmtpConfig) -> None:
        self._cfg = config

    def is_configured(self) -> bool:
        return bool(self._cfg.host.strip() and self._cfg.from_address.strip())

    def send(self, dispatch: EmailDispatch) -> None:
        if not self.is_configured():
            raise EmailProviderUnconfiguredError("SMTP transport is incomplete.")

        msg = StdEmailMessage()
        msg["Subject"] = dispatch.subject
        msg["From"] = self._cfg.from_address
        msg["To"] = dispatch.to_email
        msg.set_content(dispatch.text_body)

        tls_ctx = ssl.create_default_context()
        try:
            if self._cfg.use_ssl:
                with smtplib.SMTP_SSL(
                    self._cfg.host,
                    self._cfg.port,
                    timeout=self._cfg.timeout_seconds,
                    context=tls_ctx,
                ) as smtp:
                    if self._cfg.username:
                        smtp.login(self._cfg.username, self._cfg.password)
                    smtp.send_message(msg)
            else:
                with smtplib.SMTP(
                    self._cfg.host,
                    self._cfg.port,
                    timeout=self._cfg.timeout_seconds,
                ) as smtp:
                    smtp.ehlo()
                    if self._cfg.use_starttls:
                        smtp.starttls(context=tls_ctx)
                        smtp.ehlo()
                    if self._cfg.username:
                        smtp.login(self._cfg.username, self._cfg.password)
                    smtp.send_message(msg)
        except Exception as exc:
            raise EmailDeliveryError("Failed to deliver transactional email via SMTP.") from exc
