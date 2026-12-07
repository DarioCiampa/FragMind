# SPDX-License-Identifier: GPL-3.0-or-later
"""Single-source bibliography handling for the report and CI checks."""

from __future__ import annotations

import re
import unicodedata
from pathlib import Path
from typing import Iterable

BIB_PATH = Path(__file__).resolve().parents[2] / "references.bib"

# Every key used in a method paragraph must appear here; a test checks both
# directions (used -> exists, exists -> used).
CITATIONS_USED: tuple[str, ...] = (
    "wadell1932",
    "powers1953",
    "krumbein1941",
    "riley1941",
    "folk1980",
    "barrett1980",
    "roussillon2009",
    "freeman1975",
    "douglas1973",
    "sneed1958",
    "purinton2019",
    "wentworth1922",
    "blair1999",
    "toussaint1983",
)

_ENTRY_RE = re.compile(r"@\w+\{([^,]+),(.*?)\n\}", re.S)


def _parse_fields(body: str) -> dict[str, str]:
    """Legge i campi rispettando le graffe annidate (es. ``Pi{\\'e}gay``)."""
    fields: dict[str, str] = {}
    index = 0
    length = len(body)
    while index < length:
        match = re.match(r"\s*,?\s*(\w+)\s*=\s*\{", body[index:])
        if match is None:
            break
        start = index + match.end()
        depth = 1
        cursor = start
        while cursor < length and depth:
            char = body[cursor]
            if char == "{":
                depth += 1
            elif char == "}":
                depth -= 1
            cursor += 1
        if depth:
            break
        fields[match.group(1).lower()] = body[start : cursor - 1].strip()
        index = cursor
    return fields


def parse_bib(text: str | None = None) -> dict[str, dict[str, str]]:
    source = BIB_PATH.read_text(encoding="utf-8") if text is None else text
    entries: dict[str, dict[str, str]] = {}
    for match in _ENTRY_RE.finditer(source):
        key = match.group(1).strip()
        entries[key] = _parse_fields(match.group(2))
    return entries


def citation_keys(text: str | None = None) -> set[str]:
    return set(parse_bib(text))


def missing_identifiers(entries: dict[str, dict[str, str]]) -> list[str]:
    return [
        key
        for key, fields in entries.items()
        if not (fields.get("doi") or fields.get("handle") or fields.get("url"))
    ]


def unverified_entries(entries: dict[str, dict[str, str]]) -> list[str]:
    return [key for key, fields in entries.items() if not fields.get("verified")]


def has_placeholder(text: str) -> bool:
    return "[" + "DA VERIFICARE]" in text


_ACCENT_MARKS = {
    "'": "\u0301",
    "`": "\u0300",
    '"': "\u0308",
    "~": "\u0303",
    "\\^": "\u0302",
    "=": "\u0304",
    ".": "\u0307",
}


def _latex_to_text(value: str) -> str:
    """Converte accenti e comandi LaTeX del .bib in testo Unicode leggibile.

    Il .bib resta la fonte unica; la conversione avviene solo qui, così il PDF
    non mostra sequenze come ``Pi{'e}gay`` o parentesi graffe.
    """
    text = str(value or "")

    def accented(match: re.Match[str]) -> str:
        mark, base = match.group(1), match.group(2)
        return unicodedata.normalize("NFC", base + _ACCENT_MARKS[mark])

    text = re.sub(r"\{\\(['`\"~^=.])\s*([A-Za-z])\}", accented, text)
    text = re.sub(r"\\(['`\"~^=.])\s*([A-Za-z])", accented, text)

    def cedilla(match: re.Match[str]) -> str:
        return unicodedata.normalize("NFC", match.group(1) + "\u0327")

    text = re.sub(r"\{\\c\s*([A-Za-z])\}", cedilla, text)
    text = re.sub(r"\\c\s*([A-Za-z])", cedilla, text)
    text = text.replace("\\&", "&")
    text = text.replace("---", "\u2014").replace("--", "\u2013")
    text = text.replace("{", "").replace("}", "")
    text = re.sub(r"\s+", " ", text)
    return text.strip()


def format_reference(fields: dict[str, str]) -> str:
    authors = _latex_to_text(fields.get("author", "")).replace(" and ", ", ")
    title = _latex_to_text(fields.get("title", ""))
    year = _latex_to_text(fields.get("year", ""))
    venue = _latex_to_text(fields.get("journal") or fields.get("booktitle") or fields.get("publisher") or "")
    pages = _latex_to_text(fields.get("pages", ""))
    volume = _latex_to_text(fields.get("volume", ""))
    detail = ", ".join(part for part in (venue, volume, pages) if part)
    identifier = ""
    if fields.get("doi"):
        identifier = f" doi:{fields['doi']}"
    elif fields.get("handle"):
        identifier = f" hdl:{fields['handle']}"
    elif fields.get("url"):
        identifier = f" {fields['url']}"
    return f"{authors} ({year}). {title}. {detail}.{identifier}".replace("..", ".")


def references_for(keys: Iterable[str]) -> list[str]:
    entries = parse_bib()
    return [format_reference(entries[key]) for key in keys if key in entries]
