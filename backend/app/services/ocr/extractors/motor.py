import re
from typing import Any

from app.services.ocr.extractors.base import (
    FieldMatch,
    clean_str,
    parse_amount_str,
    parse_date_str,
    search_pages_patterns,
)
from app.services.ocr.layout_parser import LayoutCandidate

# Configurable alias registry for layout-aware extraction
FIELD_ALIASES: dict[str, dict[str, Any]] = {
    "policy_number": {
        "include": ["policy no", "policy number", "policy ref no", "policyref no", "policy reference", "certificate no", "certificate number"],
        "exclude": ["previous", "proposal", "invoice", "cover", "covernote", "old"],
    },
    "quote_number": {
        "include": ["quote no", "quote number", "quotation no", "quotation number", "quote id"],
        "exclude": ["previous"],
    },
    "policyholder_name": {
        "include": ["name of insured", "insured name", "proposer name", "name of proposer", "policyholder name", "insured", "name"],
        "exclude": ["nominee", "agent", "partner", "bank", "appointee", "financier", "previous", "product", "plan", "make", "model"],
    },
    "registration_number": {
        "include": ["registration mark & no", "vehicle registration no", "registration number", "registration no", "regn. no", "reg. no", "vehicle no"],
        "exclude": ["trailer", "irda", "gst", "cin"],
    },
    "engine_number": {
        "include": ["engine no", "engine number"],
        "exclude": ["capacity", "safe", "gear"],
    },
    "chassis_number": {
        "include": ["chassis no", "chassis number"],
        "exclude": ["trailer"],
    },
    "vehicle_make_model": {
        "include": ["make/model/ type of vehicle", "make/model/type of vehicle", "make / model", "model/vehicle variant", "make of the vehicle"],
        "exclude": [],
    },
    "vehicle_make": {
        "include": ["make", "vehicle make", "manufacturer"],
        "exclude": ["model", "decision"],
    },
    "vehicle_model": {
        "include": ["model", "model description", "vehicle model", "model/vehicle"],
        "exclude": ["year", "sub", "make/model"],
    },
    "fuel_type": {
        "include": ["fuel type", "fuel"],
        "exclude": ["bi-fuel", "cng/lpg"],
    },
    "registration_city": {
        "include": ["rto location", "registration city", "rto city", "rto"],
        "exclude": ["state", "authority"],
    },
    "registration_state": {
        "include": ["registration state", "rto state"],
        "exclude": [],
    },
    "seating_capacity": {
        "include": ["seating capacity", "licensed carrying capacity", "seats"],
        "exclude": [],
    },
    "cubic_capacity": {
        "include": ["cubic capacity", "cc/hp/gvw", "engine capacity"],
        "exclude": [],
    },
    "total_premium": {
        "include": ["final premium", "total premium payable", "total policy premium", "total premium", "gross premium"],
        "exclude": ["a+b", "od", "act", "basic"],
    },
    "net_premium": {
        "include": ["net premium", "net own damage premium", "package premium"],
        "exclude": [],
    },
}

ROLE_PRIORITY = {"PRIMARY_SCHEDULE": 0, "OTHER": 1, "PROPOSAL_FORM": 2, "ENDORSEMENT": 3}


def _norm_label(lbl: str) -> str:
    return re.sub(r"\s+", " ", lbl.lower().replace(":", "").strip())


def _find_layout_match(
    candidates: list[LayoutCandidate],
    field_key: str,
    *,
    validator_fn=None,
    confidence: float = 0.92,
) -> FieldMatch | None:
    cfg = FIELD_ALIASES[field_key]
    includes = cfg["include"]
    excludes = cfg["exclude"]

    ordered = sorted(candidates, key=lambda c: (ROLE_PRIORITY.get(c.page_role, 9), c.page_number))
    for c in ordered:
        if c.method == "table_header":
            continue
        nl = _norm_label(c.label)
        if any(ex in nl for ex in excludes):
            continue
        if any(nl == inc or nl.startswith(inc) or inc in nl for inc in includes):
            val = clean_str(c.value)
            if not val or val.upper() in ("NA", "N/A", "--", "-", "NIL"):
                continue
            if validator_fn:
                val = validator_fn(val)
                if val is None:
                    continue
            return FieldMatch(
                value=val,
                confidence=confidence if c.page_role == "PRIMARY_SCHEDULE" else round(confidence - 0.05, 2),
                source_page=c.page_number,
                source_snippet=c.snippet,
                extraction_method=c.method,
            )
    return None


def _split_make_model_variant(raw: str) -> tuple[str | None, str | None, str | None]:
    parts = [clean_str(p) for p in re.split(r"[/\-]+", raw) if clean_str(p)]
    if not parts:
        return None, None, None
    if len(parts) == 1:
        return None, parts[0], None
    if len(parts) == 2:
        return parts[0], parts[1], None
    return parts[0], parts[1], " ".join(parts[2:])


def extract_motor_fields(
    pages: list[tuple[int, str]],
    candidates: list[LayoutCandidate] | None = None,
    page_roles: dict[int, str] | None = None,
) -> dict[str, FieldMatch]:
    candidates = candidates or []
    page_roles = page_roles or {}
    fields: dict[str, FieldMatch] = {}

    # Prioritize primary schedule pages for regex fallback
    ordered_pages = sorted(
        pages,
        key=lambda p: (ROLE_PRIORITY.get(page_roles.get(p[0], "OTHER"), 1), p[0]),
    )

    # 1. Quote Number
    m = _find_layout_match(
        candidates,
        "quote_number",
        validator_fn=lambda v: v.split()[0] if re.match(r"^[A-Z0-9/\-]{5,30}$", v.split()[0], re.I) else None,
        confidence=0.93,
    ) or search_pages_patterns(
        ordered_pages,
        [r"(?:Quote\s*(?:No|Number|ID)\.?|Quotation\s*(?:No|Number|Ref)\.?)\s*[:\-]?\s*([A-Z0-9][A-Z0-9/\-]{4,30})"],
        confidence=0.92,
    )
    if m:
        fields["quote_number"] = m

    # 2. Policy Number (never confuse with Previous Policy / Proposal / Invoice)
    def _clean_policy_no(v: str) -> str | None:
        # Handle spaced digits like "2302 2080 5859 0600 000" or "D300707349 / 14122026" while keeping "3379/04897684/000/00"
        head = v.split(" / ")[0].strip()
        compact = re.sub(r"\s+", "", head)
        if re.match(r"^[A-Z0-9/\-]{6,32}$", compact, re.I) and any(ch.isdigit() for ch in compact):
            return compact
        return None

    m = _find_layout_match(candidates, "policy_number", validator_fn=_clean_policy_no, confidence=0.95)
    if not m:
        m = search_pages_patterns(
            ordered_pages,
            [
                r"(?<!Previous\s)(?<!Old\s)Policy\s*(?:Ref\.?\s*No\.?|No\.?|Number)\s*[:\-]?\s*([A-Z0-9](?:[A-Z0-9/\s\-]{5,32}[A-Z0-9]))(?:\s+/|\s+Policy|\s+Period|\n|$)",
            ],
            confidence=0.91,
        )
        if m:
            cleaned_p = _clean_policy_no(str(m.value))
            if cleaned_p:
                m.value = cleaned_p
            else:
                m = None
    if m and m.value != fields.get("quote_number", FieldMatch(None, 0)).value:
        fields["policy_number"] = m

    # 3. Product Name
    m = search_pages_patterns(
        ordered_pages,
        [
            r"(?:Product\s*Name|Plan\s*Name)\s*[:\-]\s*([^\n\r]{4,100})",
            r"(Standalone\s+Motor\s+Own\s+Damage\s+Cover[^\n\r]{0,30})",
            r"(Digit\s+Two-Wheeler\s+Insurance)",
            r"([A-Za-z0-9\s\-]*(?:Private\s*Car|Two-Wheeler)\s+Package\s*Policy)",
            r"(Car\s*Shield[^\n\r]{0,60}Policy)",
        ],
        confidence=0.88,
    )
    if m:
        fields["product_name"] = m

    # 4. Policyholder / Proposer Name
    def _valid_person_name(v: str) -> str | None:
        v = re.sub(r"^\([^\)]*\)\s*", "", v).strip()
        v = re.sub(r"\s+Vehicle\s+Registration.*$", "", v, flags=re.I).strip()
        if len(v) < 3 or len(v) > 80:
            return None
        low = v.lower()
        if low in (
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
        ):
            return None
        if any(
            bad in low
            for bad in (
                "appearing",
                "conditions",
                "policy",
                "certificate",
                "vehicle",
                "registration",
                "address",
                "appointee",
                "nominee",
                "relationship",
                "mobile",
                "email",
                "section",
                "posp",
                "code",
                "last known",
                "intermediary",
                "broker",
                "turtlemint",
                "insurance",
            )
        ):
            return None
        if not re.search(r"[A-Za-z]{2,}", v):
            return None
        if re.search(r"\d{3,}", v):
            return None
        return v

    m = _find_layout_match(candidates, "policyholder_name", validator_fn=_valid_person_name, confidence=0.93)
    if not m:
        m = search_pages_patterns(
            ordered_pages,
            [
                r"(?<!Intermediary\s)(?:Name\s*of\s*Insured|Insured\s*Name|Proposer\s*Name|Name\s*of\s*(?:the\s*)?Proposer|Geographical\s*Area\s+India\s+Insured)\s*[:\-]?\s*(?:\([^\)]*\)\s*)?([A-Z][A-Za-z0-9\s\.&]{2,70}?)(?:\s+Address|\s{2,}|\n|$)",
                r"\bInsured\s+((?:M/S|MR|MRS|MS|SHRI|SMT)\.?\s*[A-Z][A-Z0-9\s\.&]{3,65}?)(?:\s+Address|\s+Covernote|\n|$)",
                r"(?:Vehicle\s+Details\s+Policy\s+Details\s*\n\s*)((?:M/S|MR|MRS|MS|SHRI|SMT)\.?\s+[A-Z][A-Z0-9\s\.&]{3,65}?)(?:\s+Make|\n)",
                r"^((?:M/S|MR|MRS|MS|SHRI|SMT)\.?\s+[A-Z][A-Z0-9\s\.&]{3,65}?)\s+(?:Make\s+|Communication\s+Address)",
                r"^((?:M/S|MR|MRS|MS|SHRI|SMT)\.?\s+[A-Z][A-Z0-9\s\.&]{3,65}?)\s*\n\s*(?:Communication\s+Address|\d{2,6}\s+[A-Z]|PLOT\s+NO|SURVEY\s+NO)",
                r"Name\s*(?:&|and)\s*Communication\s*Address\s*[:\-]?\s*\n(?:Name[^\n]*\n)?([A-Z][A-Z0-9\s\.&]{3,65}?)(?:\s+SURVEY\s+NO|\s+PLOT\s+NO|\n|$)",
                r"(?m)^Name\s*[:\-]?\s*([A-Z][A-Za-z0-9\s\.&]{2,70}?)(?:\s+Policy\s+Number|\s+Address|\s+Vehicle\s+Registration|\s{2,}|\n|$)",
                r"^Name\s+([A-Z][A-Z\s\.]{3,60}?)\s+Vehicle\s+Registration",
            ],
            confidence=0.88,
        )
        if m:
            nv = _valid_person_name(str(m.value))
            if nv:
                m.value = nv
            else:
                m = None
    if m:
        fields["policyholder_name"] = m

    # 5. Mobile & Email & Address
    m = search_pages_patterns(
        ordered_pages,
        [r"(?:Contact\s*Number\s*\(M\)|Mobile|Tel\.?)\s*[:\-]?\s*(\+?\d[\dxX]{8,13})"],
        confidence=0.85,
    )
    if m:
        fields["mobile_number"] = m

    m = search_pages_patterns(
        ordered_pages,
        [r"(?:Email\s*(?:ID)?|E-mail)\s*[:\-]?\s*([A-Za-z0-9._%+\-xX]+@[A-Za-z0-9.\-xX]+\.[A-Za-z]{2,})"],
        confidence=0.88,
    )
    if m:
        fields["email"] = m

    # 6. Vehicle Registration Number
    def _clean_reg(v: str) -> str | None:
        compact = re.sub(r"[\s\-]+", "", v.upper())
        if re.match(r"^[A-Z]{2}\d{1,2}[A-Z]{1,3}\d{3,4}$", compact):
            return compact
        return None

    m = _find_layout_match(candidates, "registration_number", validator_fn=_clean_reg, confidence=0.95)
    if not m:
        m = search_pages_patterns(
            ordered_pages,
            [
                r"(?:Registration\s*(?:No|Number|Mark\s*&\s*No\.?)|Vehicle\s*Registration\s*No\.?)\s*[:\-]?\s*([A-Z]{2}[\s\-]?\d{1,2}[\s\-]?[A-Z]{1,3}[\s\-]?\d{3,4})",
                r"\b([A-Z]{2}[\s\-]?\d{2}[\s\-]?[A-Z]{1,3}[\s\-]?\d{4})\b",
            ],
            confidence=0.92,
        )
        if m:
            cr = _clean_reg(str(m.value))
            if cr:
                m.value = cr
            else:
                m = None
    if m:
        fields["registration_number"] = m

    # 7. Engine Number
    def _clean_eng(v: str) -> str | None:
        compact = re.sub(r"\s+", "", v.upper())
        if re.match(r"^[A-Z0-9]{5,25}$", compact) and any(c.isdigit() for c in compact):
            return compact
        return None

    m = _find_layout_match(candidates, "engine_number", validator_fn=_clean_eng, confidence=0.94)
    if not m:
        m = search_pages_patterns(
            ordered_pages,
            [r"Engine\s*(?:No|Number)\.?\s*[:\-]?\s*([A-Z0-9]{5,25})"],
            confidence=0.90,
        )
        if m:
            ce = _clean_eng(str(m.value))
            if ce:
                m.value = ce
            else:
                m = None
    if m:
        fields["engine_number"] = m

    # 8. Chassis Number
    def _clean_chassis(v: str) -> str | None:
        compact = re.sub(r"\s+", "", v.upper())
        if re.match(r"^[A-Z0-9]{10,25}$", compact) and any(c.isdigit() for c in compact):
            return compact
        return None

    m = _find_layout_match(candidates, "chassis_number", validator_fn=_clean_chassis, confidence=0.94)
    if not m:
        m = search_pages_patterns(
            ordered_pages,
            [r"Chassis\s*(?:No|Number)\.?\s*[:\-]?\s*([A-Z0-9]{10,25})"],
            confidence=0.90,
        )
        if m:
            cc = _clean_chassis(str(m.value))
            if cc:
                m.value = cc
            else:
                m = None
    if m:
        fields["chassis_number"] = m

    # 9. Make / Model / Variant
    mmv = _find_layout_match(candidates, "vehicle_make_model", confidence=0.90)
    if mmv:
        mk, md, vr = _split_make_model_variant(str(mmv.value))
        if mk and not fields.get("vehicle_make"):
            fields["vehicle_make"] = FieldMatch(mk, mmv.confidence, mmv.source_page, mmv.source_snippet, mmv.extraction_method)
        if md and not fields.get("vehicle_model"):
            fields["vehicle_model"] = FieldMatch(md, mmv.confidence, mmv.source_page, mmv.source_snippet, mmv.extraction_method)
        if vr and not fields.get("variant"):
            fields["variant"] = FieldMatch(vr, mmv.confidence, mmv.source_page, mmv.source_snippet, mmv.extraction_method)

    if not fields.get("vehicle_make"):
        mk_m = _find_layout_match(candidates, "vehicle_make", confidence=0.90) or search_pages_patterns(
            ordered_pages,
            [r"(?:Make\s*of\s*the\s*Vehicle|Make)\s*[:\-]?\s*([A-Z][A-Za-z0-9\-]{1,30})(?:\s+Policy|\s+Model|\s+Seating|\n|$)"],
            confidence=0.88,
        )
        if mk_m:
            fields["vehicle_make"] = mk_m

    if not fields.get("vehicle_model"):
        md_m = _find_layout_match(candidates, "vehicle_model", confidence=0.90) or search_pages_patterns(
            ordered_pages,
            [
                r"Model\s*Description\s*[:\-]?\s*([A-Za-z0-9\.\-\/\s]{2,60}?)(?:\s{2,}|\n|$|Net\s*Premium)",
                r"Model\s+([A-Za-z0-9\s\.\-]+?)\s+Period\s+of",
                r"Variant\s*\(Sub-[^\n]*?([A-Z0-9]{2,}/[A-Z0-9]{2,})",
            ],
            confidence=0.88,
        )
        if md_m:
            # Handle "THAR ROXX-AX5 L DIESEL AT 2WD" or "ACTIVA/STD"
            raw_md = str(md_m.value)
            if "/" in raw_md:
                p1, p2 = raw_md.split("/", 1)
                fields["vehicle_model"] = FieldMatch(clean_str(p1), md_m.confidence, md_m.source_page, md_m.source_snippet, md_m.extraction_method)
                if clean_str(p2):
                    fields["variant"] = FieldMatch(clean_str(p2), md_m.confidence, md_m.source_page, md_m.source_snippet, md_m.extraction_method)
            elif "-" in raw_md and len(raw_md.split("-", 1)[1].strip()) >= 3:
                p1, p2 = raw_md.split("-", 1)
                fields["vehicle_model"] = FieldMatch(clean_str(p1), md_m.confidence, md_m.source_page, md_m.source_snippet, md_m.extraction_method)
                if clean_str(p2):
                    fields["variant"] = FieldMatch(clean_str(p2), md_m.confidence, md_m.source_page, md_m.source_snippet, md_m.extraction_method)
            else:
                fields["vehicle_model"] = md_m

    # 10. Fuel Type
    m = _find_layout_match(
        candidates,
        "fuel_type",
        validator_fn=lambda v: v.title() if v.lower() in ("diesel", "petrol", "cng", "lpg", "electric", "hybrid", "ev") else None,
        confidence=0.94,
    ) or search_pages_patterns(
        ordered_pages,
        [r"(?:Fuel\s*Type|Fuel)\s*[:\-]?\s*(Diesel|Petrol|CNG|LPG|Electric|Hybrid|EV)\b"],
        confidence=0.90,
    )
    if m:
        fields["fuel_type"] = FieldMatch(str(m.value).title(), m.confidence, m.source_page, m.source_snippet, m.extraction_method)
    else:
        for fk in ("variant", "vehicle_model"):
            if fk in fields:
                val_str = str(fields[fk].value)
                fm_match = re.search(r"\b(Diesel|Petrol|CNG|LPG|Electric|Hybrid)\b", val_str, re.I)
                if fm_match:
                    fields["fuel_type"] = FieldMatch(fm_match.group(1).title(), 0.85, fields[fk].source_page, fields[fk].source_snippet, "inferred_from_model")
                    break
                if re.search(r"\b(TDCI|CRDI|TDI|DDI|CDI)\b", val_str, re.I):
                    fields["fuel_type"] = FieldMatch("Diesel", 0.82, fields[fk].source_page, fields[fk].source_snippet, "inferred_from_variant")
                    break

    # 11. Registration City & State
    m = _find_layout_match(candidates, "registration_city", confidence=0.88) or search_pages_patterns(
        ordered_pages,
        [
            r"(?:RTO\s*Location|Registration\s*City)\s*[:\-]?\s*([A-Za-z\s]{2,40}?)(?:,|\s+Zone|\s+Make|\s+Registration\s*State|\n|$)",
            r"\bRTO\s+([A-Z][A-Za-z]{2,30})\b",
        ],
        confidence=0.85,
    )
    if m:
        city_val = str(m.value).split(",")[0].strip()
        m.value = city_val
        fields["registration_city"] = m

    m = _find_layout_match(candidates, "registration_state", confidence=0.88) or search_pages_patterns(
        ordered_pages,
        [r"Registration\s*State\s*[:\-]?\s*([A-Za-z\s]{2,40}?)(?:\s{2,}|\n|$)"],
        confidence=0.85,
    )
    if m:
        fields["registration_state"] = m

    # 12. Manufacturing Year & Registration Date
    m = search_pages_patterns(
        ordered_pages,
        [
            r"(?:Year\s*of\s*Manufacture|Year\s*of\s*Regn/Year\s*of\s*Mfg\.?|Mfg\.?\s*Year)\s*[:\-]?\s*((?:19|20)\d{2})",
            r"(\b(?:19|20)\d{2})/\d{2}-\d{2}-\d{4}",
        ],
        confidence=0.88,
    )
    if m:
        fields["manufacturing_year"] = FieldMatch(int(m.value), m.confidence, m.source_page, m.source_snippet, m.extraction_method)

    m = search_pages_patterns(
        ordered_pages,
        [
            r"(?:Date\s*of\s*Registration|Registration\s*Date|Regn\.?\s*Date)\s*[:\-]?\s*(\d{1,2}[/\-]\d{1,2}[/\-]\d{2,4})",
            r"(?:19|20)\d{2}/(\d{2}-\d{2}-\d{4})",
        ],
        confidence=0.88,
    )
    if m:
        iso = parse_date_str(str(m.value))
        if iso:
            fields["registration_date"] = FieldMatch(iso, m.confidence, m.source_page, m.source_snippet, m.extraction_method)

    # 13. Seating & Cubic Capacity
    m = _find_layout_match(
        candidates,
        "seating_capacity",
        validator_fn=lambda v: int(re.search(r"\d+", v).group(0)) if re.search(r"\d+", v) else None,
        confidence=0.90,
    ) or search_pages_patterns(ordered_pages, [r"(?:Seating\s*Capacity(?:\s*\([^\)]*\))?|Seats)\s*[:\-]?\s*(\d{1,2})"], confidence=0.86)
    if m:
        fields["seating_capacity"] = FieldMatch(int(m.value), m.confidence, m.source_page, m.source_snippet, m.extraction_method)

    m = _find_layout_match(
        candidates,
        "cubic_capacity",
        validator_fn=lambda v: int(float(re.sub(r",", "", re.search(r"[\d,\.]+", v).group(0)))) if re.search(r"[\d,\.]+", v) else None,
        confidence=0.90,
    ) or search_pages_patterns(ordered_pages, [r"(?:Cubic\s*Capacity(?:\s*/\s*(?:KW|Watts))?)\s*[:\-]?\s*([\d,]{2,6})"], confidence=0.86)
    if m:
        cc_val = int(float(re.sub(r",", "", str(m.value))))
        fields["cubic_capacity"] = FieldMatch(cc_val, m.confidence, m.source_page, m.source_snippet, m.extraction_method)

    # 14. Policy Start & Expiry Dates
    DATE_PAT = r"(\d{1,2}[/\-]\d{1,2}[/\-]\d{2,4}|\d{1,2}[-\s]+(?:Jan|Feb|Mar|Apr|May|Jun|Jul|Aug|Sep|Oct|Nov|Dec)[a-z]*[,\s\-]+\d{4})"
    m = search_pages_patterns(
        ordered_pages,
        [
            rf"(?:Period\s*of\s*Insurance\s*From(?:\s*00:00\s*Hrs\s*of)?|From\s*Date\s*&\s*Time|Inception\s*Date|Policy\s*Start\s*Date|From)\s*[:\-]?\s*{DATE_PAT}",
        ],
        confidence=0.91,
    )
    if m:
        iso = parse_date_str(str(m.value))
        if iso:
            fields["start_date"] = FieldMatch(iso, m.confidence, m.source_page, m.source_snippet, m.extraction_method)

    m = search_pages_patterns(
        ordered_pages,
        [
            rf"(?:To\s*Midnight\s*of|To\s*Date\s*&\s*Time|Expiry\s*Date|Policy\s*Expiry\s*Date|Valid\s*Upto|Insurance\s+To|To)\s*[:\-]?\s*{DATE_PAT}",
            rf"to\s+midnight\s+on[\s\S]{{0,80}}?{DATE_PAT}",
        ],
        confidence=0.91,
    )
    if m:
        iso = parse_date_str(str(m.value))
        if iso:
            fields["expiry_date"] = FieldMatch(iso, m.confidence, m.source_page, m.source_snippet, m.extraction_method)

    # 15. Financials (IDV, Net Premium, Total Premium) — ignore Endorsement 0.00 rows
    m = search_pages_patterns(
        ordered_pages,
        [r"(?:Total\s*IDV|IDV\s*Of\s*Vehicle|Insured\s*Declared\s*Value)\s*(?:\([^\)]*\))?\s*[:\-]?\s*(?:Rs\.?|INR|₹|`)?\s*([\d,]+(?:\.\d{1,2})?)"],
        confidence=0.89,
    )
    if m:
        amt = parse_amount_str(str(m.value))
        if amt is not None and amt > 0:
            fields["idv"] = FieldMatch(amt, m.confidence, m.source_page, m.source_snippet, m.extraction_method)

    m = search_pages_patterns(
        ordered_pages,
        [r"(?:Package\s*Premium(?:\s*\([^\)]*\))?|Net\s*Own\s*Damage\s*Premium(?:\s*\(a\))?|Net\s+Premium\s*(?:\([^\)]*\))?\s*[:\-])\s*(?:Rs\.?|INR|₹|`)?\s*([\d,]+(?:\.\d{1,2})?)"],
        confidence=0.90,
    )
    if not m:
        m = search_pages_patterns(
            ordered_pages,
            [r"(?:Net\s*Premium)\s*(?:\([^\)]*\))?\s*[:\-]?\s*(?:Rs\.?|INR|₹|`)?\s*([\d,]+(?:\.\d{1,2})?)"],
            confidence=0.88,
        )
    if m:
        amt = parse_amount_str(str(m.value))
        if amt is not None and amt > 0:
            fields["net_premium"] = FieldMatch(amt, m.confidence, m.source_page, m.source_snippet, m.extraction_method)

    # Total Premium (search non-endorsement pages first, require > 0)
    non_endorse_pages = [p for p in ordered_pages if page_roles.get(p[0]) != "ENDORSEMENT"]
    m = search_pages_patterns(
        non_endorse_pages or ordered_pages,
        [
            r"(?:Final\s*Premium|Total\s*Policy\s*Premium|Total\s*Premium\s*Payable|Total\s*Payable)[^\d\n]{0,20}([\d,]+(?:\.\d{1,2})?)",
            r"Total\s*Premium(?!\s*\(a\+b\))\s*(?:\([^\)]*\))?\s*[:\-]?\s*(?:Rs\.?|INR|₹|`)?\s*([\d,]{3,}(?:\.\d{1,2})?)",
        ],
        confidence=0.93,
    )
    if m:
        amt = parse_amount_str(str(m.value))
        if amt is not None and amt > 0:
            fields["total_premium"] = FieldMatch(amt, m.confidence, m.source_page, m.source_snippet, m.extraction_method)

    return fields
