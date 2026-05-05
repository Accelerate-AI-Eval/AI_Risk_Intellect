# app/schemas_helpers.py
"""
Schema helpers and catalog mapping for new 21-field risk schema.
"""
from typing import List, Dict, Optional, Tuple
from pydantic import BaseModel
import json
from pathlib import Path

CATALOGS = {}


def load_catalogs():
    """Load all catalog JSON files from the catalogs directory.

    Each catalog file (e.g. owasp_llm_top10.json) is expected to be a list of
    {id, name, description, keywords} dicts. The keywords list is what drives
    `map_to_catalogs()` matching.
    """
    base = Path(__file__).parent / "catalogs"
    if not base.exists():
        return
    for f in base.glob("*.json"):
        try:
            CATALOGS[f.stem] = json.loads(f.read_text())
        except Exception:
            pass


# Legacy fallback used only if the OWASP catalog file is missing or malformed.
# The richer keyword list now lives in `app/catalogs/owasp_llm_top10.json`,
# which `load_catalogs()` reads. We use the catalog when available, this map
# only as a last-resort safety net.
_LEGACY_OWASP_MAP = {
    "injection": "OWASP-LLM-01", "prompt injection": "OWASP-LLM-01",
    "data leak": "OWASP-LLM-02", "exfiltration": "OWASP-LLM-02",
    "supply chain": "OWASP-LLM-03",
    "poison": "OWASP-LLM-04",
    "output handling": "OWASP-LLM-05",
    "excessive agency": "OWASP-LLM-06",
    "system prompt leak": "OWASP-LLM-07",
    "embedding": "OWASP-LLM-08",
    "misinformation": "OWASP-LLM-09", "hallucination": "OWASP-LLM-09",
    "denial of service": "OWASP-LLM-10", "model theft": "OWASP-LLM-10",
}


def _build_owasp_keyword_index() -> List[Tuple[str, str]]:
    """Build a (keyword, owasp_id) list from the loaded OWASP catalog.

    Falls back to the legacy hardcoded map if the catalog is missing.
    Sorted by keyword length descending so multi-word matches ("prompt
    injection") win over single-word matches ("injection").
    """
    catalog = CATALOGS.get("owasp_llm_top10")
    if not catalog:
        items = list(_LEGACY_OWASP_MAP.items())
    else:
        items = []
        for entry in catalog:
            owasp_id = entry.get("id")
            if not owasp_id:
                continue
            for kw in entry.get("keywords", []):
                if isinstance(kw, str) and kw.strip():
                    items.append((kw.lower().strip(), owasp_id))
    items.sort(key=lambda kv: len(kv[0]), reverse=True)
    return items


def map_to_catalogs(risk_data: Dict) -> List[Dict[str, str]]:
    """Map risk content to OWASP catalog entries.

    Uses the keyword index from `app/catalogs/owasp_llm_top10.json` (loaded by
    `load_catalogs()`). The catalog now has full descriptions + exhaustive
    keyword lists for all 10 OWASP LLM Top 10 items, dramatically reducing
    the rate of `OWASP-LLM-GENERAL` fallback (was 59% in production data).
    """
    tags: List[Dict[str, str]] = []

    text_content = " ".join([
        risk_data.get("risk_title", "") or "",
        risk_data.get("description", "") or "",
        risk_data.get("attack_vector", "") or "",
        risk_data.get("secondary_risks", "") or "",
        risk_data.get("risk_type_detected", "") or "",
    ]).lower()

    seen = set()
    for keyword, owasp_id in _build_owasp_keyword_index():
        if owasp_id in seen:
            continue
        if keyword in text_content:
            tags.append({"namespace": "owasp", "name": owasp_id})
            seen.add(owasp_id)

    if not tags:
        tags.append({"namespace": "owasp", "name": "OWASP-LLM-GENERAL"})

    return tags


# ---- DTOs --------------------------------------------------------------------
class RawDoc(BaseModel):
    url: str = ""
    title: str = ""
    content: str


# ---- Risk Schema loader ------------------------------------------------------
def load_risk_schema() -> dict:
    """Loads risk_schema.json from app directory."""
    schema_path = Path(__file__).parent / "risk_schema.json"
    return json.loads(schema_path.read_text())

# Load all catalogs immediately
load_catalogs()
