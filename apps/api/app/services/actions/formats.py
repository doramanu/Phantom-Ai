"""Builds calendar (.ics) and email (.eml) files. Nothing here sends anything."""

import uuid
from datetime import UTC, datetime, timedelta
from email.message import EmailMessage


def _ics_text(value: str) -> str:
    """RFC 5545 TEXT escaping; newlines become a literal \\n so a value can
    never start a new calendar property."""
    value = value.replace("\r\n", "\n").replace("\r", "\n")
    for old, new in (("\\", "\\\\"), (";", "\\;"), (",", "\\,"), ("\n", "\\n")):
        value = value.replace(old, new)
    return value


def _fold(line: str) -> str:
    """Lines longer than 75 bytes are folded with a leading space."""
    parts, current = [], ""
    for char in line:
        if len((current + char).encode()) > 73:
            parts.append(current)
            current = ""
        current += char
    parts.append(current)
    return "\r\n ".join(parts)


def _ics_time(value: datetime) -> str:
    if value.tzinfo is None:  # "floating": the same clock time wherever opened
        return value.strftime("%Y%m%dT%H%M%S")
    return value.astimezone(UTC).strftime("%Y%m%dT%H%M%SZ")


def build_ics(
    title: str,
    start: datetime,
    duration_minutes: int,
    description: str = "",
    location: str = "",
    uid: str | None = None,
) -> str:
    lines = [
        "BEGIN:VCALENDAR",
        "VERSION:2.0",
        "PRODID:-//Phantom AI//EN",
        "BEGIN:VEVENT",
        f"UID:{uid or uuid.uuid4()}@phantom-ai",
        f"DTSTAMP:{datetime.now(UTC).strftime('%Y%m%dT%H%M%SZ')}",
        f"DTSTART:{_ics_time(start)}",
        f"DTEND:{_ics_time(start + timedelta(minutes=duration_minutes))}",
        f"SUMMARY:{_ics_text(title)}",
    ]
    if description:
        lines.append(f"DESCRIPTION:{_ics_text(description)}")
    if location:
        lines.append(f"LOCATION:{_ics_text(location)}")
    lines += ["END:VEVENT", "END:VCALENDAR"]
    return "\r\n".join(_fold(line) for line in lines) + "\r\n"


def build_eml(to: str, subject: str, body: str) -> str:
    message = EmailMessage()
    message["To"] = to
    message["Subject"] = subject  # EmailMessage rejects embedded newlines
    message["X-Unsent"] = "1"  # mail apps open it as an editable draft
    message.set_content(body)
    return message.as_string()
