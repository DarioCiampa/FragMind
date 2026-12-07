# SPDX-License-Identifier: GPL-3.0-or-later
"""Riduzione dei percorsi personali al solo nome del file.

Il report e gli export promettono di non contenere percorsi assoluti.  Questa
funzione viene applicata sia al momento della scrittura (import, cronologia)
sia in lettura, così anche i progetti creati con versioni precedenti vengono
ripuliti senza perdere il riferimento al file.
"""

from __future__ import annotations

import re
from typing import Any

# Percorso Windows con lettera di unità, percorso UNC e percorso POSIX tipico.
_WINDOWS_PATH = re.compile(r"(?<![\w:/])(?:[A-Za-z]:[\\/]|\\\\[^\\/\s]+[\\/])[^\s\"'<>|]*")
_POSIX_PATH = re.compile(r"(?<![\w:/])/(?:home|Users|mnt|media|tmp|var|opt)/[^\s\"'<>|]*")


def basename(value: Any) -> str:
    """Restituisce il nome del file, senza directory né virgolette."""
    text = str(value or "").strip().strip('"').strip("'")
    if not text:
        return ""
    normalized = text.replace("\\", "/").rstrip("/")
    name = normalized.rsplit("/", 1)[-1]
    return name or text


def _replace_path(match: re.Match[str]) -> str:
    return basename(match.group(0))


def scrub_text(value: str) -> str:
    """Sostituisce i percorsi assoluti presenti in una stringa con il basename."""
    text = _WINDOWS_PATH.sub(_replace_path, str(value))
    return _POSIX_PATH.sub(_replace_path, text)


def scrub_paths(value: Any) -> Any:
    """Applica :func:`scrub_text` ricorsivamente a dizionari e liste."""
    if isinstance(value, str):
        return scrub_text(value)
    if isinstance(value, dict):
        return {key: scrub_paths(item) for key, item in value.items()}
    if isinstance(value, (list, tuple)):
        return [scrub_paths(item) for item in value]
    return value
