# app/ingestion/pipeline.py

from .extract_text import extract_from_html, extract_from_pdf, extract_from_raw
from .filters import SkipIngest, looks_like_soft_404, classify_ai_related
from .persist import persist_article


def ingest_html(html: str, *, url: str = "", title: str = ""):
    if not html.strip():
        raise SkipIngest("empty html")

    text = extract_from_html(html)

    if looks_like_soft_404(html, 200, extracted_text=text):
        raise SkipIngest("soft-404 or too little text")

    ok, details = classify_ai_related(text, title=title, url=url)
    if not ok:
        raise SkipIngest(f"not ai-related (inc={details['include_hits']}, exc={details['exclude_hits']})")

    return persist_article(text=text, html=html, url=url, title=title)


def ingest_pdf(pdf_bytes: bytes, *, url: str = "", title: str = ""):
    text = extract_from_pdf(pdf_bytes)
    if len(text.strip()) < 500:
        raise SkipIngest("pdf text too small")

    ok, details = classify_ai_related(text, title=title, url=url)
    if not ok:
        raise SkipIngest(f"not ai-related (inc={details['include_hits']}, exc={details['exclude_hits']})")

    return persist_article(text=text, html=None, url=url, title=title)


def ingest_raw_text(text: str, *, url: str = "", title: str = ""):
    text = extract_from_raw(text)
    if len(text.strip()) < 200:
        raise SkipIngest("raw text too small")

    ok, details = classify_ai_related(text, title=title, url=url)
    if not ok:
        raise SkipIngest(f"not ai-related (inc={details['include_hits']}, exc={details['exclude_hits']})")

    return persist_article(text=text, html=None, url=url, title=title)
