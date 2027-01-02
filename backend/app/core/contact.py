"""Checks for contact details typed into the practice tools (a lead, a client).

They were stored as typed: "ram@", "98765" and "call after 6" were all accepted, and the invoice email
or the KYC link then went nowhere without anyone being told.
"""

from __future__ import annotations

import re

_EMAIL = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s.]{2,}$")
_PHONE_CHARS = re.compile(r"^[0-9+\-\s().]+$")


def check_email(value: str | None) -> str | None:
    """Trimmed and lower-cased, or ``None`` for blank. Raises ``ValueError`` when it is not an address."""
    if value is None:
        return None
    value = value.strip().lower()
    if not value:
        return None
    if not _EMAIL.match(value):
        raise ValueError("Enter a full email address, like name@example.com.")
    return value


def check_phone(value: str | None) -> str | None:
    """Trimmed, or ``None`` for blank. A number has 7 to 15 digits; +, spaces, hyphens, dots and brackets
    may separate them. Raises ``ValueError`` otherwise."""
    if value is None:
        return None
    value = value.strip()
    if not value:
        return None
    digits = sum(ch.isdigit() for ch in value)
    if not _PHONE_CHARS.match(value) or not 7 <= digits <= 15:
        raise ValueError("Enter a phone number with 7 to 15 digits, like 98765 43210 or +91 98765 43210.")
    return value
