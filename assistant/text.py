"""Text normalization shared by every component."""
from __future__ import annotations

import re
import unicodedata


def normalize(text: str) -> str:
    """Lowercase, strip accents and collapse whitespace: 'Juárez ' -> 'juarez'."""
    text = unicodedata.normalize("NFKD", text)
    text = "".join(ch for ch in text if not unicodedata.combining(ch))
    text = re.sub(r"[^\w\s]", " ", text.lower())
    return re.sub(r"\s+", " ", text).strip()


def contains_phrase(text_norm: str, phrase: str) -> bool:
    """Whole-word phrase match on normalized text."""
    return re.search(rf"\b{re.escape(normalize(phrase))}\b", text_norm) is not None
