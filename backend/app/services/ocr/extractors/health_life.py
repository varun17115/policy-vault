from app.services.ocr.extractors.base import (
    FieldMatch,
    parse_amount_str,
    parse_date_str,
    search_pages_patterns,
)


def extract_health_life_other_fields(pages: list[tuple[int, str]]) -> dict[str, FieldMatch]:
    fields: dict[str, FieldMatch] = {}

    m = search_pages_patterns(
        pages,
        [r"(?:Policy\s*(?:No|Number))\s*[:\-]?\s*([A-Z0-9][A-Z0-9/\-]{5,35})"],
        confidence=0.91,
    )
    if m:
        fields["policy_number"] = m

    m = search_pages_patterns(
        pages,
        [r"(?:Quote\s*(?:No|Number))\s*[:\-]?\s*([A-Z0-9][A-Z0-9/\-]{4,30})"],
        confidence=0.91,
    )
    if m:
        fields["quote_number"] = m

    m = search_pages_patterns(
        pages,
        [r"(?:Product\s*Name|Plan\s*Name)\s*[:\-]\s*([^\n\r]{4,100})"],
        confidence=0.85,
    )
    if m:
        fields["product_name"] = m

    m = search_pages_patterns(
        pages,
        [r"(?:Proposer\s*Name|Insured\s*Name|Life\s*Assured|Policyholder\s*Name)\s*[:\-]\s*([A-Za-z][A-Za-z\s\.]{2,80}?)(?:\s{2,}|\n|$)"],
        confidence=0.85,
    )
    if m:
        fields["policyholder_name"] = m

    m = search_pages_patterns(
        pages,
        [r"(?:Sum\s*Insured|Sum\s*Assured|Coverage\s*Amount)\s*[:\-]?\s*(?:Rs\.?|INR|₹)?\s*([\d,]+(?:\.\d{1,2})?)"],
        confidence=0.88,
    )
    if m:
        amt = parse_amount_str(str(m.value))
        if amt is not None:
            fields["sum_insured"] = FieldMatch(amt, m.confidence, m.source_page)

    m = search_pages_patterns(
        pages,
        [r"(?:Nominee\s*Name|Nominee)\s*[:\-]\s*([A-Za-z][A-Za-z\s\.]{2,80}?)(?:\s{2,}|\n|$)"],
        confidence=0.83,
    )
    if m:
        fields["nominee_name"] = m

    m = search_pages_patterns(
        pages,
        [r"(?:Policy\s*Start\s*Date|Commencement\s*Date|Risk\s*Start\s*Date)\s*[:\-]?\s*(\d{1,2}[/\-]\d{1,2}[/\-]\d{2,4})"],
        confidence=0.88,
    )
    if m:
        iso = parse_date_str(str(m.value))
        if iso:
            fields["start_date"] = FieldMatch(iso, m.confidence, m.source_page)

    m = search_pages_patterns(
        pages,
        [r"(?:Policy\s*Expiry\s*Date|Maturity\s*Date|Valid\s*Upto)\s*[:\-]?\s*(\d{1,2}[/\-]\d{1,2}[/\-]\d{2,4})"],
        confidence=0.88,
    )
    if m:
        iso = parse_date_str(str(m.value))
        if iso:
            fields["expiry_date"] = FieldMatch(iso, m.confidence, m.source_page)

    m = search_pages_patterns(
        pages,
        [r"(?:Net\s*Premium|Modal\s*Premium)\s*[:\-]?\s*(?:Rs\.?|INR|₹)?\s*([\d,]+(?:\.\d{1,2})?)"],
        confidence=0.87,
    )
    if m:
        amt = parse_amount_str(str(m.value))
        if amt is not None:
            fields["net_premium"] = FieldMatch(amt, m.confidence, m.source_page)

    m = search_pages_patterns(
        pages,
        [r"(?:Total\s*Premium\s*Payable|Total\s*Premium|Gross\s*Premium)\s*[:\-]?\s*(?:Rs\.?|INR|₹)?\s*([\d,]+(?:\.\d{1,2})?)"],
        confidence=0.89,
    )
    if m:
        amt = parse_amount_str(str(m.value))
        if amt is not None:
            fields["total_premium"] = FieldMatch(amt, m.confidence, m.source_page)

    return fields
