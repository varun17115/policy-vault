import re

from app.services.ocr.extractors.base import (
    FieldMatch,
    clean_str,
    parse_amount_str,
    parse_date_str,
    search_pages_patterns,
)
from app.services.ocr.layout_parser import LayoutCandidate
from app.services.ocr.profiles import load_ocr_profiles

ROLE_PRIORITY = {"PRIMARY_SCHEDULE": 0, "OTHER": 1, "PROPOSAL_FORM": 2, "ENDORSEMENT": 3}


def _find_alias_match(
    candidates: list[LayoutCandidate],
    field_key: str,
    *,
    confidence: float = 0.91,
) -> FieldMatch | None:
    aliases = load_ocr_profiles().get("field_aliases", {}).get(field_key)
    if not aliases:
        return None
    includes = aliases.get("include", [])
    excludes = aliases.get("exclude", [])

    ordered = sorted(candidates, key=lambda c: (ROLE_PRIORITY.get(c.page_role, 9), c.page_number))
    for c in ordered:
        if c.method == "table_header":
            continue
        nl = re.sub(r"\s+", " ", c.label.lower().replace(":", "").strip())
        if any(ex in nl for ex in excludes):
            continue
        if any(nl == inc or nl.startswith(inc) or inc in nl for inc in includes):
            val = clean_str(c.value)
            if val and val.upper() not in ("NA", "N/A", "--", "-", "NIL"):
                if field_key == "policyholder_name":
                    val = re.sub(r"\s+Insurer\s+Name.*$", "", val, flags=re.I).strip()
                    low_val = val.lower()
                    if low_val in (
                        "name",
                        "insured",
                        "proposer",
                        "policyholder",
                        "customer",
                        "covered",
                        "not covered",
                        "opted",
                        "not opted",
                        "yes",
                        "no",
                        "included",
                        "excluded",
                    ) or any(
                        b in low_val
                        for b in (
                            "premium",
                            "sum insured",
                            "excess",
                            "deductible",
                            "section",
                            "description",
                            "intermediary",
                            "broker",
                            "partner",
                        )
                    ):
                        continue
                return FieldMatch(
                    value=val,
                    confidence=confidence if c.page_role == "PRIMARY_SCHEDULE" else round(confidence - 0.05, 2),
                    source_page=c.page_number,
                    source_snippet=c.snippet,
                    extraction_method=c.method,
                )
    return None


def extract_health_life_other_fields(
    pages: list[tuple[int, str]],
    candidates: list[LayoutCandidate] | None = None,
    page_roles: dict[int, str] | None = None,
) -> dict[str, FieldMatch]:
    candidates = candidates or []
    page_roles = page_roles or {}
    ordered_pages = sorted(
        pages,
        key=lambda p: (ROLE_PRIORITY.get(page_roles.get(p[0], "OTHER"), 1), p[0]),
    )
    fields: dict[str, FieldMatch] = {}

    m = _find_alias_match(candidates, "policy_number", confidence=0.93) or search_pages_patterns(
        ordered_pages,
        [r"(?<!Previous\s)(?:Policy|Certificate)\s*(?:No|Number|Ref\.?\s*No\.?)\.?\s*[:\-]?\s*([A-Z0-9](?:[A-Z0-9/\- ]{5,35}[A-Z0-9]))(?=\s*\n|\s+Policy|\s+Period|$)"],
        confidence=0.91,
    )
    if m:
        m.value = re.sub(r"\s+", "", str(m.value))
        fields["policy_number"] = m

    m = _find_alias_match(candidates, "quote_number", confidence=0.92) or search_pages_patterns(
        ordered_pages,
        [r"(?:Quote|Quotation)\s*(?:No|Number|ID)\.?\s*[:\-]?\s*([A-Z0-9][A-Z0-9/\-]{4,30})"],
        confidence=0.91,
    )
    if m and m.value != fields.get("policy_number", FieldMatch(None, 0)).value:
        fields["quote_number"] = m

    m = search_pages_patterns(
        ordered_pages,
        [r"(?:Product\s*Name|Plan\s*Name|Scheme\s*Name)\s*[:\-]\s*([^\n\r]{4,100})"],
        confidence=0.85,
    )
    if m:
        fields["product_name"] = m

    m = _find_alias_match(candidates, "policyholder_name", confidence=0.91) or search_pages_patterns(
        ordered_pages,
        [
            r"(?<!Intermediary\s)(?:Proposer\s*Name|Insured\s*Name|Life\s*Assured|Policyholder\s*Name|Customer\s*Name)\s*[:\-]\s*([A-Za-z0-9][A-Za-z0-9\s\.&]{2,80}?)(?:\s{2,}|\n|$)",
            r"(?m)^Name\s*[:\-]?\s*([A-Z][A-Za-z0-9\s\.&]{2,70}?)(?:\s+Policy\s+Number|\s+Address|\s{2,}|\n|$)",
            r"^((?:M/S|MR|MRS|MS|SHRI|SMT)\.?\s+[A-Z][A-Z0-9\s\.&]{3,65}|[A-Z][A-Z0-9\s\.&]{4,65}(?:PVT\.?\s*LTD\.?|LIMITED))\s*\n\s*(?:Communication\s+Address|SURVEY\s+NO|PLOT\s+NO|\d{2,6}\s+[A-Z])",
        ],
        confidence=0.85,
    )
    if m:
        fields["policyholder_name"] = m

    m = search_pages_patterns(
        ordered_pages,
        [r"(?:Mobile|Phone|Contact)\s*(?:No|Number)?\s*[:\-]?\s*(\+?\d[\dxX\-\s]{8,14})"],
        confidence=0.86,
    )
    if m:
        fields["mobile_number"] = m

    m = search_pages_patterns(
        ordered_pages,
        [r"(?:Email|E-mail)\s*(?:ID|Address)?\s*[:\-]?\s*([A-Za-z0-9._%+\-xX]+@[A-Za-z0-9.\-xX]+\.[A-Za-z]{2,})"],
        confidence=0.88,
    )
    if m:
        fields["email"] = m

    m = _find_alias_match(candidates, "sum_insured", confidence=0.90)
    if m:
        amt = parse_amount_str(str(m.value))
        if amt is not None:
            fields["sum_insured"] = FieldMatch(amt, m.confidence, m.source_page, m.source_snippet, m.extraction_method)
    else:
        m = search_pages_patterns(
            ordered_pages,
            [r"(?:Sum\s*Insured|Sum\s*Assured|Coverage\s*Amount)\s*[:\-]?\s*(?:Rs\.?|INR|₹)?\s*([\d,]+(?:\.\d{1,2})?)"],
            confidence=0.88,
        )
        if m:
            amt = parse_amount_str(str(m.value))
            if amt is not None:
                fields["sum_insured"] = FieldMatch(amt, m.confidence, m.source_page, m.source_snippet, m.extraction_method)

    m = _find_alias_match(candidates, "nominee_name", confidence=0.88) or search_pages_patterns(
        ordered_pages,
        [r"(?:Nominee\s*Name|Name\s*of\s*Nominee|Nominee)\s*[:\-]\s*([A-Za-z][A-Za-z\s\.]{2,80}?)(?:\s{2,}|\n|$)"],
        confidence=0.83,
    )
    if m:
        fields["nominee_name"] = m

    DATE_PAT = r"(\d{1,2}[/\-]\d{1,2}[/\-]\d{2,4}|\d{1,2}[-\s]+(?:Jan|Feb|Mar|Apr|May|Jun|Jul|Aug|Sep|Oct|Nov|Dec)[a-z]*[,\s\-]+\d{4})"
    m = search_pages_patterns(
        ordered_pages,
        [rf"(?:Policy\s*Period\s*(?:of\s*)?Insurance\s*[:\-]?\s*From|Policy\s*Start\s*Date|Commencement\s*Date|Risk\s*Start\s*Date|From)\s*[:\-]?\s*{DATE_PAT}"],
        confidence=0.88,
    )
    if m:
        iso = parse_date_str(str(m.value))
        if iso:
            fields["start_date"] = FieldMatch(iso, m.confidence, m.source_page, m.source_snippet, m.extraction_method)

    m = search_pages_patterns(
        ordered_pages,
        [rf"(?:Policy\s*Expiry\s*Date|Maturity\s*Date|Valid\s*Upto|Policy\s*Valid\s*Until|To)\s*[:\-]?\s*{DATE_PAT}"],
        confidence=0.88,
    )
    if m:
        iso = parse_date_str(str(m.value))
        if iso:
            fields["expiry_date"] = FieldMatch(iso, m.confidence, m.source_page, m.source_snippet, m.extraction_method)

    m = search_pages_patterns(
        ordered_pages,
        [r"(?:Net\s*Premium|Modal\s*Premium|Basic\s*Premium)\s*[:\-]?\s*(?:Rs\.?|INR|₹)?\s*([\d,]+(?:\.\d{1,2})?)"],
        confidence=0.87,
    )
    if m:
        amt = parse_amount_str(str(m.value))
        if amt is not None:
            fields["net_premium"] = FieldMatch(amt, m.confidence, m.source_page, m.source_snippet, m.extraction_method)

    m = search_pages_patterns(
        ordered_pages,
        [
            r"(?:Final\s*Premium\s*Payable|Total\s*Premium\s*Payable|Final\s*Premium)\s*[:\-]?\s*(?:Rs\.?|INR|₹)?\s*([\d,]+(?:\.\d{1,2})?)",
            r"(?:Gross\s*Premium|Total\s*Premium)\s*[:\-]?\s*(?:Rs\.?|INR|₹)?\s*([\d,]+(?:\.\d{1,2})?)",
        ],
        confidence=0.89,
    )
    if m:
        amt = parse_amount_str(str(m.value))
        if amt is not None:
            fields["total_premium"] = FieldMatch(amt, m.confidence, m.source_page, m.source_snippet, m.extraction_method)

    return fields
