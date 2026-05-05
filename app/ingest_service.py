# app/ingest_service.py

from app.utils.fetch_utils import fetch_html, fetch_pdf_text
from app.ingestion.filters import SkipIngest
from app.ingestion.pipeline import ingest_html, ingest_pdf, ingest_raw_text

def ingest_url(url: str, *, aiid_context=None):
    """
    Worker-safe ingestion of URLs.
    NOT tied to FastAPI.
    """
    # Try HTML first
    html, extracted = fetch_html(url)
    if html:
        try:
            return ingest_html(html, source_url=url)
        except SkipIngest:
            raise

    # Maybe it's a PDF?
    try:
        pdf_text = fetch_pdf_text(url)
        if pdf_text:
            return ingest_pdf(pdf_text.encode("utf-8"), source_url=url)
    except Exception:
        pass

    raise SkipIngest("fetch failed or soft-404")
