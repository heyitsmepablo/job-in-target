"""Leitura opcional do Gmail por IMAP, sempre em modo somente leitura.

Credenciais (senha de app do Google) em variáveis de ambiente ou no .env do projeto:
GMAIL_USER e GMAIL_APP_PASSWORD.
"""

from __future__ import annotations

import email
import imaplib
import os
import re
from contextlib import contextmanager
from datetime import date, timedelta
from email.header import decode_header, make_header
from email.message import Message
from typing import Any, Iterator

from .. import config, tracker
from ..config import UserError
from ..text import contains_phrase, html_to_text

_JOB_LINK = re.compile(
    r"https://(?:[\w-]+\.)*(?:linkedin\.com/(?:comm/)?jobs/view/[^\s\"'<>]+|indeed\.com/[^\s\"'<>]*jk=[^\s\"'<>]+)"
)


def _env(key: str) -> str | None:
    if os.environ.get(key):
        return os.environ[key]
    path = config.root() / ".env"
    if path.exists():
        for line in path.read_text(encoding="utf-8").splitlines():
            name, sep, value = line.partition("=")
            if sep and name.strip() == key:
                return value.strip().strip("\"'")
    return None


@contextmanager
def _inbox() -> Iterator[imaplib.IMAP4_SSL]:
    user, password = _env("GMAIL_USER"), _env("GMAIL_APP_PASSWORD")
    if not user or not password:
        raise UserError("Gmail não configurado: defina GMAIL_USER e GMAIL_APP_PASSWORD no .env")
    conn = imaplib.IMAP4_SSL("imap.gmail.com", timeout=30)
    try:
        conn.login(user, password)
        conn.select("INBOX", readonly=True)
        yield conn
    finally:
        conn.logout()


def _messages(conn, days: int, sender: str | None = None) -> Iterator[Message]:
    since = date.today() - timedelta(days=days)
    months = "Jan Feb Mar Apr May Jun Jul Aug Sep Oct Nov Dec".split()
    criteria = ["SINCE", f"{since.day:02d}-{months[since.month - 1]}-{since.year}"]
    if sender:
        criteria += ["FROM", f'"{sender}"']
    _, data = conn.search(None, *criteria)
    for num in data[0].split()[-300:]:
        _, parts = conn.fetch(num, "(BODY.PEEK[])")
        yield email.message_from_bytes(parts[0][1])


def body_of(message: Message) -> str:
    chunks = []
    for part in message.walk():
        if part.get_content_type() in {"text/plain", "text/html"}:
            payload = part.get_payload(decode=True) or b""
            try:
                chunks.append(payload.decode(part.get_content_charset() or "utf-8", errors="replace"))
            except LookupError:
                chunks.append(payload.decode("utf-8", errors="replace"))
    return "\n".join(chunks)


def extract_job_links(body: str) -> list[str]:
    links = {}
    for match in _JOB_LINK.findall(body.replace("&amp;", "&")):
        links[tracker.canonical_url(match.replace("/comm/jobs/", "/jobs/"))] = None
    return list(links)


def fetch_alerts(days: int = 7) -> list[str]:
    links: dict[str, None] = {}
    with _inbox() as conn:
        for sender in ("linkedin.com", "indeed.com"):
            for message in _messages(conn, days, sender):
                links.update(dict.fromkeys(extract_job_links(body_of(message))))
    return list(links)


def recruiter_replies(days: int = 14) -> list[dict[str, Any]]:
    jobs = tracker.list_jobs(status="submitted")
    if not jobs:
        return []
    found = []
    with _inbox() as conn:
        for message in _messages(conn, days):
            sender = str(make_header(decode_header(message.get("From", ""))))
            subject = str(make_header(decode_header(message.get("Subject", ""))))
            for job in jobs:
                if contains_phrase(f"{sender}\n{subject}", job["empresa"]):
                    found.append({
                        "job_id": job["id"], "empresa": job["empresa"], "de": sender, "assunto": subject,
                        "data": message.get("Date", ""), "trecho": html_to_text(body_of(message))[:800],
                    })
                    break
    return found
