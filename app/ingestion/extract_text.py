# app/ingestion/extract_text.py
import re
from pdfminer.high_level import extract_text as pdfminer_extract
from trafilatura import extract as trafilatura_extract

def extract_from_html(html: str) -> str:
    try:
        return trafilatura_extract(
            html,
            include_comments=False,
            include_tables=False
        ) or ""
    except Exception:
        return re.sub(r"<[^>]+>", " ", html or "")

def extract_from_pdf(pdf_bytes: bytes) -> str:
    try:
        return pdfminer_extract(pdf_bytes) or ""
    except Exception:
        return ""

def extract_from_raw(text: str) -> str:
    return text or ""
