# app/routes/ingest_routes.py

from fastapi import APIRouter, Body, Query, Depends, HTTPException
from fastapi.responses import JSONResponse
from sqlalchemy.orm import Session
from app.db import get_db
from app.models import Article, Extraction, Risk, Tag
from app.schemas_helper import load_risk_schema
from app.utils.extract_utils import extract_with_auto_chunking
from app.utils.fetch_utils import fetch_html, fetch_pdf_text, validate_url
from app.ingestion.filters import SkipIngest
import json
import io
import logging

logger = logging.getLogger("airisk")

router = APIRouter()
RISK_SCHEMA = load_risk_schema()


@router.post("/extract")
def extract_local(text: str = Body(..., embed=True), db: Session = Depends(get_db)):
    obj, source = extract_with_auto_chunking(text, RISK_SCHEMA)
    obj.setdefault("_meta", {})["source"] = source
    obj["_meta"]["model_id"] = "Qwen/Qwen2.5-3B-Instruct"
    return obj


@router.post("/extract_chunked")
def extract_chunked(text: str = Body(..., embed=True), model_id: str = Query(None)):
    from app.utils.extract_utils import extract_over_chunks
    from app.risk_processing.merge import merge_extractions

    objs = extract_over_chunks(text, RISK_SCHEMA, model_id)
    if not objs:
        return extract_local(text)
    merged = merge_extractions(objs)
    return {"results": merged, "_meta": {"mode": "chunked", "count": len(merged)}}


@router.post("/ingest/raw")
async def ingest_raw(body: dict = Body(...)):
    text = body.get("text", "")
    from app.ingestion.pipeline import ingest_raw_text

    try:
        art = ingest_raw_text(text)
        return {"status": "ok", "article_id": getattr(art, "id", None)}
    except SkipIngest as s:
        return JSONResponse({"status": "skipped", "reason": s.reason}, status_code=200)


@router.post("/ingest/url")
async def ingest_url_route(url: str = Query(...)):
    try:
        validate_url(url)
    except ValueError as e:
        return JSONResponse({"status": "error", "reason": str(e)}, status_code=400)
    html, extracted = fetch_html(url)
    if not html:
        return JSONResponse({"status": "skipped", "reason": "fetch failed or soft-404"}, status_code=200)

    try:
        from app.ingestion.pipeline import ingest_html
        art = ingest_html(html, url=url)
        return {"status": "ok", "article_id": getattr(art, "id", None)}
    except SkipIngest as s:
        return JSONResponse({"status": "skipped", "reason": s.reason}, status_code=200)


@router.post("/ingest/pdf")
async def ingest_pdf_endpoint(url: str = Query(...)):
    try:
        validate_url(url)
    except ValueError as e:
        return JSONResponse({"status": "error", "reason": str(e)}, status_code=400)
    try:
        text = fetch_pdf_text(url)
        from app.ingestion.pipeline import ingest_pdf
        art = ingest_pdf(io.BytesIO(text.encode("utf-8")), url=url)
        return {"status": "ok", "article_id": getattr(art, "id", None)}
    except SkipIngest as s:
        return JSONResponse({"status": "skipped", "reason": s.reason}, status_code=200)
    except Exception as e:
        logger.error("PDF ingestion failed for %s: %s", url, e)
        return JSONResponse({"status": "error", "reason": str(e)}, status_code=500)


@router.get("/articles")
def list_articles(limit: int = 25, db: Session = Depends(get_db)):
    q = db.query(Article).order_by(Article.created_at.desc()).limit(limit).all()
    return [{"id": a.id, "title": a.title, "url": a.url, "created_at": a.created_at.isoformat()} for a in q]


@router.get("/articles/{article_id}")
def get_article(article_id: int, db: Session = Depends(get_db)):
    a = db.query(Article).get(article_id)
    if not a:
        raise HTTPException(status_code=404, detail="Article not found")
    return {
        "id": a.id,
        "title": a.title,
        "url": a.url,
        "created_at": a.created_at.isoformat(),
        "extractions": [e.id for e in a.extractions],
    }


@router.get("/risks")
def list_risks(
    risk_type: str | None = None,
    primary_risk: str | None = None,
    tag: str | None = None,
    limit: int = 50,
    db: Session = Depends(get_db),
):
    q = db.query(Risk)
    if risk_type:
        q = q.filter(Risk.risk_type_detected == risk_type)
    if primary_risk:
        q = q.filter(Risk.primary_risk == primary_risk)
    if tag:
        ns, name = tag.split(":", 1)
        q = q.join(Risk.tags).filter(Tag.namespace == ns, Tag.name == name)

    risks = q.order_by(Risk.created_at.desc()).limit(limit).all()
    return [
        {
            "risk_id": r.risk_id,
            "risk_title": r.risk_title,
            "risk_type_detected": r.risk_type_detected,
            "primary_risk": r.primary_risk,
            "tags": [f"{t.namespace}:{t.name}" for t in r.tags],
            "created_at": r.created_at.isoformat(),
        }
        for r in risks
    ]


@router.get("/risks/{risk_id}")
def get_risk(risk_id: int, db: Session = Depends(get_db)):
    r = db.query(Risk).filter(Risk.risk_id == risk_id).first()
    if not r:
        raise HTTPException(status_code=404, detail="Risk not found")
    return {
        "risk_id": r.risk_id,
        "risk_title": r.risk_title,
        "description": r.description,
        "attack_vector": r.attack_vector,
        "observable_indicators": r.observable_indicators,
        "data_to_identify_risk": r.data_to_identify_risk,
        "evidence_sources": r.evidence_sources,
        "intent": r.intent,
        "timing": r.timing,
        "risk_type_detected": r.risk_type_detected,
        "primary_risk": r.primary_risk,
        "secondary_risks": r.secondary_risks,
        "tags": [f"{t.namespace}:{t.name}" for t in r.tags],
        "created_at": r.created_at.isoformat(),
    }
