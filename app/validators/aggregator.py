"""Validation aggregator — combines results from all 5 validators.

Called from job_worker.py AFTER critic agent, BEFORE final persistence.
Collects validation results from each enabled validator, computes a
cross-source agreement score, and returns the union of namespace tags
to attach to the Risk record.

Validators:
  V.1  AIID            — full implementation, public GraphQL API
  V.2  MIT AI Risk     — full implementation, local taxonomy
  V.3  MITRE ATLAS     — full implementation, local STIX-derived catalog
  V.4  NIST AI 600-1   — full implementation, local catalog
  V.5  OECD AIM        — full implementation, rule-based classifier

Each is feature-flagged independently; aggregator gracefully skips
disabled validators. Cost: $0 for V.2-V.5, $0 + cached for V.1.
"""

from __future__ import annotations

import logging
from typing import Any, Dict, List

from . import aiid_validator
from . import mit_validator
from . import atlas_validator
from . import nist_validator
from . import oecd_validator

logger = logging.getLogger("airisk")


def validate_all(risk: dict) -> Dict[str, Any]:
    """Run all enabled validators and return aggregated results.

    Returns a dict with one key per validator, plus a `_summary` block
    and a `tags` list ready for attachment to the Risk record.
    """
    results: Dict[str, Any] = {}
    tags: List[Dict[str, str]] = []

    # V.1 — AIID
    if aiid_validator.is_enabled():
        try:
            match = aiid_validator.cross_reference(risk)
            results["aiid"] = {
                "matched": match.matched,
                "incident_id": match.incident_id,
                "similarity": match.similarity_score,
                "novelty_flag": match.novelty_flag,
            }
            if match.matched and match.incident_id:
                tags.append({
                    "namespace": "aiid_known_incident",
                    "name": str(match.incident_id),
                })
            elif match.novelty_flag:
                tags.append({"namespace": "validation", "name": "aiid_novel"})
        except Exception as e:
            logger.warning("aggregator: aiid failed: %s", e)
            results["aiid"] = {"error": str(e)}

    # V.2 — MIT AI Risk Repository
    if mit_validator.is_enabled():
        try:
            mit_result = mit_validator.validate(risk)
            results["mit"] = mit_result
            if mit_result.get("matched") and mit_result.get("subdomain_id"):
                tags.append({
                    "namespace": "mit_airisk",
                    "name": mit_result["subdomain_id"],
                })
                if mit_result.get("domain_disagreement"):
                    tags.append({"namespace": "validation", "name": "mit_domain_drift"})
        except Exception as e:
            logger.warning("aggregator: mit failed: %s", e)
            results["mit"] = {"error": str(e)}

    # V.3 — MITRE ATLAS
    if atlas_validator.is_enabled():
        try:
            atlas_result = atlas_validator.validate(risk)
            results["mitre_atlas"] = atlas_result
            for technique in atlas_result.get("techniques", []):
                tags.append({
                    "namespace": "mitre_atlas",
                    "name": technique["id"],
                })
        except Exception as e:
            logger.warning("aggregator: atlas failed: %s", e)
            results["mitre_atlas"] = {"error": str(e)}

    # V.4 — NIST AI 600-1 GenAI Profile
    if nist_validator.is_enabled():
        try:
            nist_result = nist_validator.validate(risk)
            results["nist_genai"] = nist_result
            if nist_result.get("matched") and nist_result.get("category_id"):
                tags.append({
                    "namespace": "nist_genai",
                    "name": nist_result["category_id"],
                })
        except Exception as e:
            logger.warning("aggregator: nist failed: %s", e)
            results["nist_genai"] = {"error": str(e)}

    # V.5 — OECD AIM harm taxonomy
    if oecd_validator.is_enabled():
        try:
            oecd_result = oecd_validator.classify_harm(risk)
            results["oecd"] = oecd_result
            if oecd_result.get("matched"):
                # Tag the incident vs hazard distinction.
                if oecd_result.get("type"):
                    tags.append({"namespace": "oecd_aim_type", "name": oecd_result["type"]})
                # Tag the primary harm category.
                if oecd_result.get("primary_category"):
                    tags.append({
                        "namespace": "oecd_harm_category",
                        "name": oecd_result["primary_category"],
                    })
        except Exception as e:
            logger.warning("aggregator: oecd failed: %s", e)
            results["oecd"] = {"error": str(e)}

    # Cross-source agreement: count validators that returned a positive match.
    agreement_count = sum(
        1 for v in results.values()
        if isinstance(v, dict) and v.get("matched") is True
    )
    results["_summary"] = {
        "validators_run": len(results),
        "agreement_count": agreement_count,
        "high_confidence": agreement_count >= 3,
    }
    results["tags"] = tags
    return results
