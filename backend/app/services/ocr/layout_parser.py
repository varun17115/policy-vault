from dataclasses import dataclass, field
import re


@dataclass
class LayoutCandidate:
    label: str
    value: str
    page_number: int
    page_role: str  # PRIMARY_SCHEDULE | PROPOSAL_FORM | ENDORSEMENT | OTHER
    method: str  # table_header | table_kv | line_kv
    snippet: str


PROSE_BLACKLIST = (
    "i/we hereby",
    "hereby declare",
    "appearing in the",
    "terms and conditions",
    "prohibition of rebates",
    "driving license",
    "standard terms",
)


def classify_page_role(text: str, page_number: int) -> str:
    lower = re.sub(r"\s+", " ", text.lower())
    if "proposal form" in lower or "transcript declaration" in lower or "proposer declaration" in lower:
        if "certificate of insurance" not in lower and "policy schedule" not in lower:
            return "PROPOSAL_FORM"
    if "endorsement" in lower and "gross premium" in lower and "0.00" in lower and "final premium" not in lower:
        return "ENDORSEMENT"
    if page_number == 1 or "certificate of insurance" in lower or "policy schedule" in lower or "your policy details" in lower:
        return "PRIMARY_SCHEDULE"
    return "OTHER"


def _clean_cell(cell: str | None) -> str:
    if not cell:
        return ""
    return re.sub(r"\s+", " ", cell.replace("\xad", "")).strip()


def _is_prose(text: str) -> bool:
    low = text.lower()
    return len(text) > 180 or any(p in low for p in PROSE_BLACKLIST)


def extract_layout_candidates(
    *,
    page_number: int,
    text: str,
    tables: list[list[list[str | None]]],
) -> tuple[str, list[LayoutCandidate]]:
    page_role = classify_page_role(text, page_number)
    candidates: list[LayoutCandidate] = []

    for table in tables:
        if not table:
            continue
        cleaned_rows = [[_clean_cell(c) for c in row] for row in table if any(_clean_cell(c) for c in row)]
        if not cleaned_rows:
            continue

        # 1. Header-to-Data row mapping (only when row 0 is purely column headers, not already KV pairs)
        if len(cleaned_rows) >= 2:
            headers = cleaned_rows[0]
            non_empty_headers = [h for h in headers if h]
            # If row 0 has 4+ columns and looks like [Label, Value, Label, Value] (e.g. Make | HONDA), skip header-to-data
            looks_like_kv_row = len(cleaned_rows[0]) >= 2 and any(
                k in cleaned_rows[0][0].lower() for k in ("name", "rto", "address", "mobile", "email")
            ) and len(cleaned_rows[0]) <= 5 and not any(
                k in (cleaned_rows[0][1] or "").lower() for k in ("year", "engine", "chassis", "type", "idv")
            )
            if not looks_like_kv_row and len(non_empty_headers) >= 2 and all(len(h) < 70 for h in non_empty_headers):
                for data_row in cleaned_rows[1:]:
                    for idx, h in enumerate(headers):
                        if h and idx < len(data_row):
                            val = data_row[idx]
                            if val and val != h and not _is_prose(val):
                                candidates.append(
                                    LayoutCandidate(
                                        label=h,
                                        value=val,
                                        page_number=page_number,
                                        page_role=page_role,
                                        method="table_header",
                                        snippet=f"{h}: {val}"[:220],
                                    )
                                )

        # 2. Adjacent Key-Value pairs in table rows (e.g. [Label, Value, Label2, Value2])
        for row in cleaned_rows:
            for idx in range(len(row) - 1):
                lbl = row[idx]
                val = row[idx + 1]
                if lbl and val and len(lbl) < 60 and not _is_prose(val):
                    candidates.append(
                        LayoutCandidate(
                            label=lbl,
                            value=val,
                            page_number=page_number,
                            page_role=page_role,
                            method="table_kv",
                            snippet=f"{lbl} | {val}"[:220],
                        )
                    )

    # 3. Line-level Label: Value pairs
    for line in text.splitlines():
        clean_line = _clean_cell(line)
        if not clean_line or _is_prose(clean_line):
            continue
        m = re.match(r"^([A-Za-z0-9\s\./\(\)&'\-]{2,45}?)\s*[:\-]\s+(.{1,120})$", clean_line)
        if m:
            lbl, val = _clean_cell(m.group(1)), _clean_cell(m.group(2))
            if lbl and val and not _is_prose(val):
                candidates.append(
                    LayoutCandidate(
                        label=lbl,
                        value=val,
                        page_number=page_number,
                        page_role=page_role,
                        method="line_kv",
                        snippet=clean_line[:220],
                    )
                )

    return page_role, candidates
