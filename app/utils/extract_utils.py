# app/utils/extract_utils.py
import json
import os
import logging
from typing import Optional, List, Tuple
from jsonschema import validate, ValidationError
from pathlib import Path
from transformers import AutoTokenizer

# Import the appropriate LLM backend based on configuration
USE_BEDROCK = os.getenv("USE_BEDROCK", "false").lower() == "true"
USE_SAGEMAKER = os.getenv("USE_SAGEMAKER", "false").lower() == "true"
USE_OPENAI = os.getenv("USE_OPENAI", "false").lower() == "true"
USE_CISCO = os.getenv("USE_CISCO", "false").lower() == "true"

logger = logging.getLogger("airisk")

if USE_BEDROCK:
    from app.llm.bedrock_llm import generate_json
    logger.info("✅ Using AWS Bedrock LLM backend")
elif USE_SAGEMAKER:
    from app.llm.sagemaker_llm import generate_json
    logger.info("✅ Using SageMaker LLM backend")
elif USE_OPENAI:
    from app.llm.openai_llm import generate_json
    logger.info("✅ Using OpenAI LLM backend")
elif USE_CISCO:
    from app.llm.cisco_llm import generate_json
    logger.info("✅ Using Cisco (HuggingFace) LLM backend")
else:
    from app.llm.local_llm import generate_json
    logger.info("✅ Using local LLM backend")


def get_current_model_name() -> str:
    """Return the name of the currently active model for tracking"""
    if USE_BEDROCK:
        return os.getenv("BEDROCK_MODEL", "claude-haiku-4-5")
    elif USE_SAGEMAKER:
        return os.getenv("SAGEMAKER_MODEL_NAME", "foundation-sec-8b")
    elif USE_OPENAI:
        return os.getenv("OPENAI_MODEL", "gpt-5-mini")
    elif USE_CISCO:
        return os.getenv("CISCO_MODEL_NAME", "foundation-sec-8b")
    else:
        return os.getenv("LOCAL_MODEL_ID", "qwen-2.5-3b")

from app.llm.repair import _repair_against_schema
from app.risk_quality import (
    verify_and_trim_evidence,
    strip_boilerplate,
    enhance_risk_fields,
)

logger = logging.getLogger("airisk")

# ---------------------------------------------------------
# Tokenizer cache (avoids reloading for every chunk)
# ---------------------------------------------------------
_TOKENIZERS = {}

def get_tokenizer(model_id: str):
    if model_id not in _TOKENIZERS:
        _TOKENIZERS[model_id] = AutoTokenizer.from_pretrained(model_id)
    return _TOKENIZERS[model_id]


# ---------------------------------------------------------
# CHUNKING (merged from chunking.py)
# ---------------------------------------------------------
def tokenize_and_chunk(
    text: str,
    model_id: str,
    max_tokens: int = 1024,
    overlap_tokens: int = 100,
) -> List[Tuple[int, int, str]]:
    """
    Split long text into overlapping token chunks for local LLM extraction.
    Returns a list of (start_char, end_char, chunk_text) tuples.
    """

    tokenizer = get_tokenizer(model_id)

    tokens = tokenizer(
        text,
        return_offsets_mapping=True,
        add_special_tokens=False
    )

    offsets = tokens["offset_mapping"]
    chunks: List[Tuple[int, int, str]] = []

    i = 0
    while i < len(offsets):
        j = min(i + max_tokens, len(offsets))
        start_char = offsets[i][0]
        end_char = offsets[j - 1][1]
        chunk_text = text[start_char:end_char].strip()

        if chunk_text:
            chunks.append((start_char, end_char, chunk_text))

        if j >= len(offsets):
            break

        i = max(0, j - overlap_tokens)

    return chunks


# ---------------------------------------------------------
# Extraction fallback stub
# ---------------------------------------------------------
def _is_stub_object(obj: dict) -> bool:
    """Detect if an extraction object is actually a stub/fallback.

    Stubs are marked with `_source = "stub"` (canonical), or as a fallback
    detection use the well-known stub titles. This is checked at every
    return point so stubs never reach the database.
    """
    if not isinstance(obj, dict):
        return True
    if obj.get("_source") == "stub":
        return True
    risk = obj.get("risk") or {}
    title = (risk.get("risk_title") or "").strip()
    return title in {
        "Failed Risk Extraction",
        "AI Risk Extraction Fallback",
    }


def _stub(text: str) -> dict:
    """Fallback risk object if model fails (always schema-valid with new format)."""
    from datetime import datetime
    logger.warning(f"🚨 STUB: Creating fallback object - extraction completely failed")
    logger.debug(f"   Input text length: {len(text)} chars")
    return {
        "_source": "stub",
        "risk": {
            "risk_title": "AI Risk Extraction Fallback",
            "domains": "7. AI System Safety, Failures, & Limitations",
            "description": text[:500] if text else "Risk extraction failed, using fallback",
            "attack_vector": "To be determined through manual review",
            "observable_indicators": "Extraction failure indicator",
            "data_to_identify_risk": "Manual review of source content",
            "evidence_sources": "Source article",
            "intent": "Unknown",
            "timing": "Unknown",
            "risk_type_detected": "Extraction Fallback",
            "primary_risk": "Technical Risks",
            "secondary_risks": "Technical/Performance Risk",
            "sector": "Private",
            "industry": "Technology & Software"
        },
        "controls": [
            {
                "control_ref": "STUB-001",
                "name": "Manual Review Required",
                "why": "Automated extraction failed, human review needed",
                "score": 0.1,
            }
        ],
        "analysis": {
            "risk_identified": "Extraction process failed completely",
            "article_context": "Unable to process article content automatically",
            "alignment_reasoning": "Manual review required to properly extract and classify risk"
        },
        "justification": {
            "decision_rationale": "Extraction failed, using fallback object",
            "taxonomy_mapping": {
                "domain_match": {
                    "chosen_domain": "7. AI System Safety, Failures, & Limitations",
                    "evidence_excerpts": [],
                    "keyword_matches": [],
                    "confidence_reasoning": "Fallback classification"
                },
                "primary_risk_match": {
                    "chosen_primary": "Technical Risks",
                    "evidence_excerpts": [],
                    "keyword_matches": [],
                    "confidence_reasoning": "Fallback classification"
                },
                "secondary_risk_match": {
                    "chosen_secondary": "Technical/Performance Risk",
                    "evidence_excerpts": [],
                    "keyword_matches": [],
                    "confidence_reasoning": "Fallback classification"
                }
            },
            "evidence_breakdown": [],
            "self_assessment": {
                "total_score": 0,
                "confidence_level": "low"
            }
        }
    }


# ---------------------------------------------------------
# Main extraction pipeline
# ---------------------------------------------------------

def extract_over_chunks(text: str, schema: dict, model_id: str = None,
                         system_prompt_override: Optional[str] = None) -> list:
    """
    Extract over chunks and return list of extraction objects.
    This is the function that was missing and causing import errors.

    `system_prompt_override` (Phase 5 router agent) is forwarded to each
    per-chunk `generate_json` call.
    """
    # Use the generate_json that was imported at the top (respects USE_SAGEMAKER)
    from app.llm.local_llm import MODEL_ID

    if not model_id:
        model_id = MODEL_ID

    CHUNK_MAX_TOKENS = int(os.getenv("CHUNK_MAX_TOKENS", "1024"))
    CHUNK_OVERLAP = int(os.getenv("CHUNK_OVERLAP", "100"))

    chunks = tokenize_and_chunk(
        text,
        model_id=model_id,
        max_tokens=CHUNK_MAX_TOKENS,
        overlap_tokens=CHUNK_OVERLAP
    )

    objs = []
    for idx, (start_char, end_char, chunk_text) in enumerate(chunks, 1):
        try:
            o = generate_json(
                chunk_text, schema,
                chunk_index=idx,
                chunk_count=len(chunks),
                global_offset=start_char,
                system_prompt_override=system_prompt_override,
            )
            o = _repair_against_schema(o, chunk_text)
            validate(o, schema)
        except ValidationError:
            o = _repair_against_schema(o, chunk_text)
            validate(o, schema)
        except Exception:
            o = _stub(chunk_text)
            validate(o, schema)
        
        objs.append(o)
    
    return objs


def extract_with_auto_chunking(
    text: str,
    schema: dict,
    model_id: Optional[str] = None,
    *,
    title: str = "",
    source_url: str = "",
    system_prompt_override: Optional[str] = None,
):
    """
    Returns (obj, source_flag). Uses chunking for long texts and merges results.
    Preserves evidence spans with global character indices.

    `system_prompt_override` is forwarded to the underlying `generate_json`
    call (Phase 5 router agent uses this to inject a content-class-specific
    specialist prompt). When None, the default active prompt (PromptVersion
    or static fallback) is used.
    """
    from app.llm.local_llm import MODEL_ID as DEFAULT_MODEL
    from app.risk_processing.merge import merge_extractions

    USE_CHUNKING = os.getenv("USE_CHUNKING", "true").lower() in ("1", "true", "yes")
    CHUNK_THRESHOLD_CHARS = int(os.getenv("CHUNK_THRESHOLD_CHARS", "6000"))
    CHUNK_MAX_TOKENS = int(os.getenv("CHUNK_MAX_TOKENS", "1024"))
    CHUNK_OVERLAP = int(os.getenv("CHUNK_OVERLAP", "100"))

    mid = model_id or os.getenv("LOCAL_MODEL_ID", DEFAULT_MODEL)
    
    logger.info(f"📄 EXTRACT: Text length={len(text)} chars, chunking={'enabled' if USE_CHUNKING else 'disabled'}")
    if title:
        logger.info(f"   Title: {title[:80]}...")
    if source_url:
        logger.info(f"   URL: {source_url[:80]}...")

    # --- Short documents -------------------------------------------------------
    if not (USE_CHUNKING and len(text) > CHUNK_THRESHOLD_CHARS):
        logger.info(f"📝 EXTRACT: Using single-pass extraction (text < {CHUNK_THRESHOLD_CHARS} chars)")
        try:
            obj = generate_json(text, schema, title=title, url=source_url,
                                system_prompt_override=system_prompt_override)
            # Detect stub-from-LLM (e.g. Bedrock fallback): bail out before
            # repair/validate so we don't persist a "Failed Risk Extraction" row.
            if _is_stub_object(obj):
                logger.warning("🚨 EXTRACT: LLM returned stub/fallback (single-pass) — rejecting")
                return obj, "stub"
            obj = _repair_against_schema(obj, text)
            validate(obj, schema)
            obj.setdefault("_meta", {})["chunked"] = {"used": False}
            logger.info(f"✅ EXTRACT: Single-pass SUCCESS")
            return obj, "local-llm"
        except ValidationError as ve:
            logger.warning(f"⚠️  EXTRACT: Validation failed, attempting repair...")
            logger.debug(f"   Validation error: {str(ve)[:200]}")
            repaired = _repair_against_schema(obj, text)  # type: ignore
            validate(repaired, schema)
            repaired.setdefault("_meta", {})["chunked"] = {"used": False, "repaired": True}
            logger.info(f"✅ EXTRACT: Single-pass SUCCESS (after repair)")
            return repaired, "local-llm-repaired"
        except Exception as e:
            logger.error(f"❌ EXTRACT: Single-pass FAILED: {str(e)[:200]}")
            logger.exception("Full exception:")
            stub = _stub(text)
            validate(stub, schema)
            stub.setdefault("_meta", {})["chunked"] = {"used": False, "stub": True}
            return stub, "stub"

    # --- Long documents (chunking path) ---------------------------------------
    logger.info(f"📚 EXTRACT: Using chunked extraction (text > {CHUNK_THRESHOLD_CHARS} chars)")
    try:
        try:
            objs = extract_over_chunks(text, schema, mid,
                                        system_prompt_override=system_prompt_override)
            merge_fn = merge_extractions
            strategy = "pipeline"
            logger.info(f"✅ EXTRACT: Chunked extraction completed, {len(objs)} chunks")
        except Exception as chunk_err:
            logger.warning(f"⚠️  EXTRACT: Pipeline chunking failed, using inline: {str(chunk_err)[:100]}")
            from app.risk_processing.merge import merge_extractions as merge_fn
            objs = []
            strategy = "inline"

        if not objs:
            chunks = tokenize_and_chunk(
                text,
                model_id=mid,
                max_tokens=CHUNK_MAX_TOKENS,
                overlap_tokens=CHUNK_OVERLAP
            )
            
            logger.info(f"📦 EXTRACT: Processing {len(chunks)} chunks...")

            for idx, (start_char, end_char, chunk_text) in enumerate(chunks, 1):
                logger.info(f"   Chunk {idx}/{len(chunks)}: chars {start_char}-{end_char} ({len(chunk_text)} chars)")
                try:
                    o = generate_json(
                        chunk_text, schema,
                        title=title, url=source_url,
                        chunk_index=idx, chunk_count=len(chunks), global_offset=start_char,
                        system_prompt_override=system_prompt_override,
                    )
                    o = _repair_against_schema(o, chunk_text)
                    validate(o, schema)
                    logger.info(f"   ✅ Chunk {idx} SUCCESS")
                except ValidationError as ve:
                    logger.warning(f"   ⚠️  Chunk {idx} validation failed, repairing...")
                    o = _repair_against_schema(o, chunk_text)
                    validate(o, schema)
                    logger.info(f"   ✅ Chunk {idx} SUCCESS (after repair)")
                except Exception as e:
                    logger.error(f"   ❌ Chunk {idx} FAILED: {str(e)[:100]}")
                    o = _stub(chunk_text)
                    validate(o, schema)

                objs.append(o)

        # If ALL chunks were stubs, the merge is meaningless — reject as stub.
        # If SOME chunks are stubs, proceed with merge but log how many.
        stub_chunks = sum(1 for o in objs if _is_stub_object(o))
        if objs and stub_chunks == len(objs):
            logger.warning("🚨 EXTRACT: All %d chunks returned stub — rejecting", len(objs))
            return objs[0], "stub"
        if stub_chunks:
            logger.warning("⚠️  EXTRACT: %d/%d chunks were stubs (will merge surviving chunks)",
                           stub_chunks, len(objs))

        logger.info(f"🔀 EXTRACT: Merging {len(objs)} chunk results...")
        merged = merge_fn(objs)
        final = merged[0] if isinstance(merged, list) else merged

        final.setdefault("_meta", {})["chunked"] = {
            "used": True,
            "count": len(objs),
            "strategy": strategy,
            "stub_chunks": stub_chunks,
        }
        # Final guard: if the merged output STILL looks like a stub (e.g. all
        # surviving chunks merged into a "Failed Risk Extraction" title),
        # reject it rather than persist garbage.
        if _is_stub_object(final):
            logger.warning("🚨 EXTRACT: Merged output is a stub — rejecting")
            return final, "stub"
        logger.info(f"✅ EXTRACT: Chunked extraction SUCCESS")
        return final, "chunked"

    except Exception as e:
        logger.error(f"❌ EXTRACT: Chunked extraction FAILED: {str(e)[:200]}")
        logger.exception("Full exception:")
        stub = _stub(text)
        validate(stub, schema)
        stub.setdefault("_meta", {})["chunked"] = {"used": True, "failed": True}
        return stub, "stub"
