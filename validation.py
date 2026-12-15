import re

EMAIL = re.compile(r"[^\s@]+@[^\s@.]+(?:\.[^\s@.]+)+")
SLUG = re.compile(r"[a-z0-9]+(?:-[a-z0-9]+)*")


def valid_email(value):
    return len(value) <= 254 and EMAIL.fullmatch(value) is not None


def valid_password(value):
    return 8 <= len(value) <= 128


def amount(value):
    """Parse a nonnegative toman amount or an intentionally blank price."""
    value = value.strip()
    if not value:
        return None
    if not value.isdecimal() or len(value) > 12:
        raise ValueError("مبلغ باید عدد صحیح نامنفی و حداکثر ۱۲ رقم باشد.")
    return int(value)
