"""Utilitários de texto compartilhados."""

from __future__ import annotations

import html
import re
import unicodedata
from html.parser import HTMLParser


def normalize(value: str | None) -> str:
    """Minúsculas, sem acentos, só letras/números separados por um espaço."""
    text = unicodedata.normalize("NFKD", value or "")
    text = "".join(c for c in text if not unicodedata.combining(c)).casefold()
    return " ".join(re.findall(r"[a-z0-9+#]+", text))


def contains_phrase(haystack: str | None, needle: str | None) -> bool:
    """Busca por palavra(s) inteira(s), ignorando acentos e caixa."""
    n = normalize(needle)
    return bool(n) and f" {n} " in f" {normalize(haystack)} "


class _Text(HTMLParser):
    BLOCK = {"p", "br", "div", "li", "ul", "ol", "h1", "h2", "h3", "h4", "h5", "tr"}

    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.parts: list[str] = []
        self.skip = 0

    def handle_starttag(self, tag, attrs):
        if tag in {"script", "style"}:
            self.skip += 1
        elif tag in self.BLOCK:
            self.parts.append("\n- " if tag == "li" else "\n")

    def handle_endtag(self, tag):
        if tag in {"script", "style"}:
            self.skip = max(0, self.skip - 1)
        elif tag in self.BLOCK:
            self.parts.append("\n")

    def handle_data(self, data):
        if not self.skip:
            self.parts.append(data)


def html_to_text(value: str | None) -> str:
    if not value:
        return ""
    if "&lt;" in value:  # Greenhouse devolve o HTML escapado
        value = html.unescape(value)
    parser = _Text()
    parser.feed(value)
    text = "".join(parser.parts)
    text = re.sub(r"[ \t\xa0]+", " ", text)
    return re.sub(r"\n\s*\n+", "\n", text).strip()
