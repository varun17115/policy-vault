from dataclasses import dataclass
from datetime import datetime
import re
from typing import Any


@dataclass
class FieldMatch:
    value: Any
    confidence: float
    source_page: int | None = None
    source_snippet: str | None = None
    extraction_method: str = "regex_context"


def clean_str(val: str | None) -> str | None:
    if not val:
        return None
    cleaned = re.sub(r"\s+", " ", val.replace("\xad", "")).strip(" :-\t\r\n")
    return cleaned if cleaned else None


def parse_date_str(val: str | None) -> str | None:
    """Parse common Indian/ISO date formats into ISO YYYY-MM-DD string."""
    if not val:
        return None
    s = re.sub(r"\s+", " ", val.replace(",", " ")).strip()
    for fmt in (
        "%d/%m/%Y",
        "%d-%m-%Y",
        "%Y-%m-%d",
        "%d/%m/%y",
        "%d-%m-%y",
        "%d %b %Y",
        "%d %B %Y",
        "%d-%b-%Y",
        "%d-%B-%Y",
    ):
        try:
            dt = datetime.strptime(s, fmt).date()
            return dt.isoformat()
        except ValueError:
            continue
    return None


def parse_amount_str(val: str | None) -> float | None:
    if not val:
        return None
    cleaned = re.sub(r"[₹`$€,\s]", "", val)
    cleaned = re.sub(r"(?i)^(rs\.?|inr)\s*", "", cleaned)
    m = re.search(r"\d+(?:\.\d{1,2})?", cleaned)
    if not m:
        return None
    try:
        return round(float(m.group(0)), 2)
    except ValueError:
        return None


def search_pages_patterns(
    pages: list[tuple[int, str]],
    patterns: list[str],
    *,
    confidence: float = 0.88,
    flags: int = re.IGNORECASE | re.MULTILINE,
    method: str = "regex_context",
) -> FieldMatch | None:
    for page_num, text in pages:
        for pat in patterns:
            m = re.search(pat, text, flags)
            if m:
                raw = m.group(1) if m.lastindex else m.group(0)
                cleaned = clean_str(raw)
                if cleaned:
                    snippet = clean_str(m.group(0))
                    return FieldMatch(
                        value=cleaned,
                        confidence=confidence,
                        source_page=page_num,
                        source_snippet=snippet[:220] if snippet else None,
                        extraction_method=method,
                    )
    return None
