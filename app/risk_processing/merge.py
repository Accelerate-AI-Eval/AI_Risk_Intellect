# app/risk_processing/merge.py
"""
Merge duplicate risk extractions based on similarity.
Updated for new 21-field schema.
"""
from typing import List, Dict, Tuple


def _span(obj) -> Tuple[int, int]:
    """Extract evidence span from extraction object (not used in new schema)."""
    # In new schema, we don't store evidence_span in the risk object
    # This is kept for backwards compatibility but returns (0, 0)
    return (0, 0)


def _iou(a: Tuple[int, int], b: Tuple[int, int]) -> float:
    """Calculate intersection over union for two spans."""
    s1, e1 = a
    s2, e2 = b
    inter = max(0, min(e1, e2) - max(s1, s2))
    union = max(e1, e2) - min(s1, s2)
    return inter / union if union else 0.0


def _similarity_score(risk_a: dict, risk_b: dict) -> float:
    """
    Calculate similarity between two risks based on content.
    Returns a score between 0 and 1.
    """
    # Compare risk titles
    title_a = (risk_a.get("risk_title") or "").lower()
    title_b = (risk_b.get("risk_title") or "").lower()
    
    if not title_a or not title_b:
        return 0.0
    
    # Simple word overlap similarity
    words_a = set(title_a.split())
    words_b = set(title_b.split())
    
    if not words_a or not words_b:
        return 0.0
    
    intersection = len(words_a & words_b)
    union = len(words_a | words_b)
    
    return intersection / union if union > 0 else 0.0


def merge_extractions(objs: List[dict], similarity_thresh: float = 0.5) -> List[dict]:
    """
    Merge similar risk extractions to avoid duplicates.
    Uses content similarity instead of evidence span overlap.
    
    Args:
        objs: List of extraction objects with 'risk' and 'controls' keys
        similarity_thresh: Threshold for considering risks similar (0-1)
    
    Returns:
        List of merged extraction objects
    """
    merged: List[dict] = []

    for obj in objs:
        risk_new = obj.get("risk") or {}
        primary_new = risk_new.get("primary_risk")
        secondary_new = risk_new.get("secondary_risks")

        match = None
        for m in merged:
            risk_old = m.get("risk") or {}
            
            # Must match on primary and secondary categories
            if risk_old.get("primary_risk") != primary_new:
                continue
            if risk_old.get("secondary_risks") != secondary_new:
                continue
            
            # Check content similarity
            if _similarity_score(risk_new, risk_old) >= similarity_thresh:
                match = m
                break

        if match:
            # Merge into existing risk
            r_old = match["risk"]
            
            # Keep longer/better descriptions
            if len(risk_new.get("description", "")) > len(r_old.get("description", "")):
                r_old["description"] = risk_new["description"]
            
            if len(risk_new.get("technical_description", "")) > len(r_old.get("technical_description", "")):
                r_old["technical_description"] = risk_new["technical_description"]
            
            # Merge controls (dedupe by control_ref)
            seen = {c.get("control_ref") for c in match.get("controls", [])}
            for c in obj.get("controls", []):
                if c.get("control_ref") not in seen:
                    match["controls"].append(c)
                    seen.add(c.get("control_ref"))

        else:
            # Add as new risk
            merged.append(obj)

    return merged
