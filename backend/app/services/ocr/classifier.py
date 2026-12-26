from dataclasses import dataclass
import re

from app.services.ocr.profiles import load_ocr_profiles


@dataclass
class ClassificationResult:
    insurer_code: str | None
    insurer_name: str | None
    document_type: str  # QUOTATION | ISSUED_POLICY | OTHER
    document_subtype: str  # POLICY_SCHEDULE | POLICY_CERTIFICATE | QUOTATION | PROPOSAL_FORM | RENEWAL_NOTICE | ENDORSEMENT | SUPPORTING_DOCUMENT
    category_code: str  # CAR | TWO_WHEELER | COMMERCIAL_VEHICLE | MOTOR | HEALTH | LIFE | TRAVEL | PROPERTY | OTHER
    confidence: float


QUOTATION_SIGNALS = [
    r"this\s*(?:is\s*a\s*)?quote",
    r"not\s*an?\s*(?:insurance\s*)?policy",
    r"quotation\s*purpose",
    r"\bquote\s*(?:no|number|id)\.?",
    r"\bquotation\b",
    r"\bpremium\s*quote\b",
    r"\bproforma\b",
]

PROPOSAL_SIGNALS = [
    r"\bproposal\s*form\b",
    r"\bproposer\s*declaration\b",
]

RENEWAL_NOTICE_SIGNALS = [
    r"\brenewal\s*notice\b",
    r"\brenewal\s*reminder\b",
    r"\bdue\s*for\s*renewal\b",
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
    profiles = load_ocr_profiles()
    insurers = profiles.get("insurers", [])

    # 1. Detect Insurer (prioritize first page header/top 2000 chars over previous-insurer mentions)
    header_slice = lower[:2000]
    insurer_code: str | None = None
    insurer_name: str | None = None
    for ins in insurers:
        if any(re.search(pat, header_slice) for pat in ins.get("patterns", [])):
            insurer_code = ins["code"]
            insurer_name = ins["name"]
            break
    if not insurer_code:
        for ins in insurers:
            if any(re.search(pat, lower) for pat in ins.get("patterns", [])):
                insurer_code = ins["code"]
                insurer_name = ins["name"]
                break

    # 2. Detect Granular Subtype & Never classify Quotation/Proposal/Renewal Notice as Issued Policy
    quote_score = sum(1 for pat in QUOTATION_SIGNALS if re.search(pat, lower))
    policy_score = sum(1 for pat in ISSUED_POLICY_SIGNALS if re.search(pat, lower))
    proposal_only = any(re.search(pat, lower) for pat in PROPOSAL_SIGNALS) and policy_score == 0
    renewal_notice = any(re.search(pat, lower) for pat in RENEWAL_NOTICE_SIGNALS) and policy_score == 0

    if quote_score > 0 and (
        re.search(r"not\s*an?\s*(?:insurance\s*)?policy", lower)
        or re.search(r"quotation\s*purpose", lower)
        or quote_score >= policy_score
    ):
        document_type = "QUOTATION"
        document_subtype = "QUOTATION"
    elif proposal_only:
        document_type = "OTHER"
        document_subtype = "PROPOSAL_FORM"
    elif renewal_notice:
        document_type = "OTHER"
        document_subtype = "RENEWAL_NOTICE"
    elif policy_score > 0:
        document_type = "ISSUED_POLICY"
        if re.search(r"\bcertificate\s+of\s+insurance\b", lower):
            document_subtype = "POLICY_CERTIFICATE"
        else:
            document_subtype = "POLICY_SCHEDULE"
    else:
        document_type = "OTHER"
        document_subtype = "SUPPORTING_DOCUMENT"

    # 3. Detect Insurance Category (prioritize Page 1 / header_slice before full-doc fallback)
    def _detect_cat(txt: str) -> str:
        c_txt = re.sub(r"\s+", "", txt)
        if any(k in c_txt for k in ("sookshmaudyam", "businesssecure", "fireinsurance", "propertyinsurance", "homeinsurance", "burglary", "plantandmachinery", "contractorsplant", "contractor’splant")):
            return "PROPERTY"
        if any(k in c_txt for k in ("privatecar", "carshield", "carpackage", "fourwheeler")):
            return "CAR"
        if any(k in c_txt for k in ("twowheeler", "motorcycle", "scooter")):
            return "TWO_WHEELER"
        if any(k in c_txt for k in ("commercialvehicle", "goodscarrying", "passengercarrying", "miscellaneousvehicle")) or re.search(r"\btractor\b", txt):
            return "COMMERCIAL_VEHICLE"
        if any(k in txt for k in ("health", "mediclaim", "sum insured", "hospitalization", "floater")):
            return "HEALTH"
        if any(k in txt for k in ("term plan", "sum assured", "life assured", "endowment", "ulip")):
            return "LIFE"
        if any(k in txt for k in ("travel", "overseas", "trip", "baggage")):
            return "TRAVEL"
        if any(k in txt for k in ("chassis", "engine no", "idv", "registration no", "motor")):
            return "MOTOR"
        return "OTHER"

    category_code = _detect_cat(header_slice)
    if category_code == "OTHER":
        category_code = _detect_cat(lower)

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
        document_subtype=document_subtype,
        category_code=category_code,
        confidence=round(min(conf, 0.99), 4),
    )
