from typing import Optional, Tuple, List
import re
from urllib.parse import urlparse

# Controlled vocab (feel free to expand)
SECTORS = {
    "Information Technology",
    "Communication Services",
    "Financials",
    "Health Care",
    "Industrials",
    "Energy",
    "Utilities",
    "Materials",
    "Consumer Staples",
    "Consumer Discretionary",
    "Real Estate",
}

INDUSTRIES_BY_SECTOR = {
    "Information Technology": ["Semiconductors", "Software", "IT Services", "Cybersecurity", "AI/ML", "Hardware"],
    "Communication Services": ["Social Media", "Telecom", "Media", "Gaming"],
    "Financials": ["Banking", "Insurance", "Payments", "Asset Management", "Fintech"],
    "Health Care": ["Biotech", "Pharma", "Medical Devices", "Digital Health"],
    "Industrials": ["Aerospace & Defense", "Manufacturing", "Robotics", "Transportation"],
    "Energy": ["Oil & Gas", "Renewables", "Grid"],
    "Utilities": ["Electric Utilities", "Water Utilities"],
    "Materials": ["Chemicals", "Metals & Mining"],
    "Consumer Staples": ["Food & Beverage", "Household Products", "Tobacco"],
    "Consumer Discretionary": ["Auto", "E-commerce", "Apparel", "Leisure"],
    "Real Estate": ["REITs", "Commercial Real Estate"],
}

DOMAIN_HINTS = {
    "openai.com": ("Information Technology", "AI/ML"),
    "nvidia.com": ("Information Technology", "Semiconductors"),
    "meta.com": ("Communication Services", "Social Media"),
    "pfizer.com": ("Health Care", "Pharma"),
    "lockheedmartin.com": ("Industrials", "Aerospace & Defense"),
}

_PATTS: List[Tuple[re.Pattern, Tuple[str, str]]] = [
    (re.compile(r"\bsemiconductor(s)?|chip(s)?\b", re.I), ("Information Technology", "Semiconductors")),
    (re.compile(r"\bcybersecurity|ransomware|SOC\b", re.I), ("Information Technology", "Cybersecurity")),
    (re.compile(r"\bpharma(|ceutical)|clinical trial|FDA\b", re.I), ("Health Care", "Pharma")),
    (re.compile(r"\binsurance policy|underwriting\b", re.I), ("Financials", "Insurance")),
    (re.compile(r"\bpayment(s)?|card network|issuer\b", re.I), ("Financials", "Payments")),
    (re.compile(r"\btelecom|5G|carrier\b", re.I), ("Communication Services", "Telecom")),
    (re.compile(r"\be-?commerce|retail\b", re.I), ("Consumer Discretionary", "E-commerce")),
    (re.compile(r"\baerospace|missile|satellite\b", re.I), ("Industrials", "Aerospace & Defense")),
    (re.compile(r"\boil|natural gas|refinery\b", re.I), ("Energy", "Oil & Gas")),
    (re.compile(r"\bwind farm|solar|renewable\b", re.I), ("Energy", "Renewables")),
]

def _clip(sector: Optional[str], industry: Optional[str]) -> Tuple[Optional[str], Optional[str]]:
    if sector not in SECTORS:
        return None, None
    if industry and industry not in set(INDUSTRIES_BY_SECTOR.get(sector, [])):
        industry = None
    return sector, industry

def classify(title: str, body: str, url: Optional[str] = None, llm=None) -> Tuple[Optional[str], Optional[str], list]:
    """Return (sector, industry, industries_list_jsonready)."""
    # domain hint
    host = None
    try:
        if url:
            host = urlparse(url).hostname or ""
            parts = host.split(".")
            host = ".".join(parts[-2:]) if len(parts) >= 2 else host
            if host in DOMAIN_HINTS:
                s, i = DOMAIN_HINTS[host]
                s, i = _clip(s, i)
                if s:
                    return s, i, [i] if i else []
    except Exception:
        pass

    blob = f"{title}\n{(body or '')[:8000]}"
    for pat, (s, i) in _PATTS:
        if pat.search(blob):
            s, i = _clip(s, i)
            if s:
                return s, i, [i] if i else []

    # optional LLM fallback
    if llm:
        schema = {
            "type": "object",
            "properties": {
                "sector": {"type": ["string", "null"]},
                "industry": {"type": ["string", "null"]},
            },
            "required": ["sector", "industry"],
            "additionalProperties": False,
        }
        res = llm({
            "instruction": "Classify into one sector + industry from allowed vocab; else nulls.",
            "allowed_sectors": sorted(list(SECTORS)),
            "allowed_industries_by_sector": INDUSTRIES_BY_SECTOR,
            "title": title,
            "text_snippet": (body or "")[:6000],
        }, schema=schema)
        s = res.get("sector")
        i = res.get("industry")
        s, i = _clip(s, i)
        return s, i, [i] if i else []

    return None, None, []
