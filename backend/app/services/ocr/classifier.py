from dataclasses import dataclass
import re


@dataclass
class ClassificationResult:
    insurer_code: str | None
    insurer_name: str | None
    document_type: str  # QUOTATION | ISSUED_POLICY | OTHER
    category_code: str  # CAR | TWO_WHEELER | COMMERCIAL_VEHICLE | MOTOR | HEALTH | LIFE | TRAVEL | PROPERTY | OTHER
    confidence: float


INSURER_PATTERNS: list[tuple[str, str, list[str]]] = [
    ("ROYAL_SUNDARAM", "Royal Sundaram General Insurance", [r"royal\s*sundaram"]),
    ("LIBERTY_GENERAL", "Liberty General Insurance", [r"liberty\s*general\s*insurance", r"liberty\s*videocon"]),
    ("GO_DIGIT", "Go Digit General Insurance", [r"go\s*digit\s*general\s*insurance", r"godigit\.com", r"gdgil"]),
    ("ICICI_LOMBARD", "ICICI Lombard General Insurance", [r"icici\s*lombard"]),
    ("HDFC_ERGO", "HDFC ERGO General Insurance", [r"hdfc\s*ergo"]),
    ("BAJAJ_ALLIANZ", "Bajaj Allianz General Insurance", [r"bajaj\s*allianz"]),
    ("TATA_AIG", "Tata AIG General Insurance", [r"tata\s*aig"]),
    ("NEW_INDIA", "The New India Assurance", [r"new\s+india\s+assurance", r"\bniacl\b"]),
    ("SBI_GENERAL", "SBI General Insurance", [r"sbi\s*general"]),
    ("RELIANCE_GENERAL", "Reliance General Insurance", [r"reliance\s*general"]),
    ("STAR_HEALTH", "Star Health and Allied Insurance", [r"star\s*health"]),
    ("LIC", "Life Insurance Corporation of India", [r"life\s*insurance\s*corporation", r"\blic\s*of\s*india\b"]),
]

QUOTATION_SIGNALS = [
    r"this\s*(?:is\s*a\s*)?quote",
    r"not\s*an?\s*(?:insurance\s*)?policy",
    r"quotation\s*purpose",
    r"\bquote\s*(?:no|number|id)\.?",
    r"\bquotation\b",
    r"\bpremium\s*quote\b",
    r"\bproforma\b",
]

ISSUED_POLICY_SIGNALS = [
    r"\bpolicy\s+schedule\b",
    r"\bcertificate\s+of\s+insurance\b",
    r"\bschedule\s*/\s*certificate\b",
    r"\bpolicy\s*(?:no|number|ref\.?\s*no\.?)\s*[:\-]?\s*[A-Z0-9/\-\s]{6,}",
    r"\byour\s+policy\s+details\b",
]


def classify_document(text: str) -> ClassificationResult:
    lower = text.lower()

    # 1. Detect Insurer (prioritize first page header/top 2000 chars over previous-insurer mentions)
    header_slice = lower[:2000]
    insurer_code: str | None = None
    insurer_name: str | None = None
    for code, name, patterns in INSURER_PATTERNS:
        if any(re.search(pat, header_slice) for pat in patterns):
            insurer_code = code
            insurer_name = name
            break
    if not insurer_code:
        for code, name, patterns in INSURER_PATTERNS:
            if any(re.search(pat, lower) for pat in patterns):
                insurer_code = code
                insurer_name = name
                break

    # 2. Detect Quotation vs Issued Policy
    quote_score = sum(1 for pat in QUOTATION_SIGNALS if re.search(pat, lower))
    policy_score = sum(1 for pat in ISSUED_POLICY_SIGNALS if re.search(pat, lower))

    if quote_score > 0 and (
        re.search(r"not\s*an?\s*(?:insurance\s*)?policy", lower)
        or re.search(r"quotation\s*purpose", lower)
        or quote_score >= policy_score
    ):
        document_type = "QUOTATION"
    elif policy_score > 0:
        document_type = "ISSUED_POLICY"
    else:
        document_type = "OTHER"

    # 3. Detect Insurance Category
    compact = re.sub(r"\s+", "", lower)
    if any(k in compact for k in ("privatecar", "carshield", "carpackage", "fourwheeler")):
        category_code = "CAR"
    elif any(k in compact for k in ("twowheeler", "motorcycle", "scooter")):
        category_code = "TWO_WHEELER"
    elif any(k in compact for k in ("commercialvehicle", "goodscarrying", "passengercarrying")):
        category_code = "COMMERCIAL_VEHICLE"
    elif any(k in lower for k in ("chassis", "engine no", "idv", "registration no", "motor")):
        category_code = "MOTOR"
    elif any(k in lower for k in ("health", "mediclaim", "sum insured", "hospitalization", "floater")):
        category_code = "HEALTH"
    elif any(k in lower for k in ("term plan", "sum assured", "life assured", "nominee", "endowment", "ulip")):
        category_code = "LIFE"
    elif any(k in lower for k in ("travel", "overseas", "trip", "baggage")):
        category_code = "TRAVEL"
    elif any(k in lower for k in ("property", "fire", "burglary", "home insurance")):
        category_code = "PROPERTY"
    else:
        category_code = "OTHER"

    conf = 0.65
    if insurer_code:
        conf += 0.15
    if document_type != "OTHER":
        conf += 0.10
    if category_code != "OTHER":
        conf += 0.08
    return ClassificationResult(
        insurer_code=insurer_code,
        insurer_name=insurer_name,
        document_type=document_type,
        category_code=category_code,
        confidence=round(min(conf, 0.99), 4),
    )
