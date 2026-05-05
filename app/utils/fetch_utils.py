# app/utils/fetch_utils.py
import io
import ipaddress
import time
import socket
from urllib.parse import urlparse
import requests
import logging
from fastapi import HTTPException
from app.ingestion.filters import looks_like_soft_404

logger = logging.getLogger("airisk")


def validate_url(url: str) -> None:
    """Validate URL scheme and reject private/reserved IP ranges (SSRF prevention)."""
    parsed = urlparse(url)
    if parsed.scheme not in ("http", "https"):
        raise ValueError(f"Invalid URL scheme: {parsed.scheme}")
    if not parsed.hostname:
        raise ValueError("URL has no hostname")
    if parsed.username or parsed.password:
        raise ValueError("URLs with credentials are not allowed")
    try:
        resolved = socket.getaddrinfo(parsed.hostname, None)
        for _, _, _, _, sockaddr in resolved:
            ip = ipaddress.ip_address(sockaddr[0])
            if ip.is_private or ip.is_reserved or ip.is_loopback or ip.is_link_local:
                raise ValueError(f"URL resolves to a private/reserved IP: {ip}")
    except socket.gaierror:
        raise ValueError(f"Cannot resolve hostname: {parsed.hostname}")

UA = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0 Safari/537.36"

# Create a session for connection pooling and cookie persistence
session = requests.Session()
session.headers.update({
    "User-Agent": UA,
    "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,image/webp,*/*;q=0.8",
    "Accept-Language": "en-US,en;q=0.5",
    "Accept-Encoding": "gzip, deflate",
    "Connection": "keep-alive",
    "Upgrade-Insecure-Requests": "1",
})


def fetch_html(url: str, timeout: int = 15):
    """
    Fetch HTML with basic soft-404 detection.
    Returns (html, extracted_text) or (None, None) if unfit for ingestion.
    """
    try:
        # HEAD first
        try:
            r_head = session.head(url, allow_redirects=True, timeout=timeout)
            if r_head.status_code in (404, 410, 451):
                logger.info(f"fetch skip (status={r_head.status_code}) {url}")
                return None, None
        except Exception:
            pass

        r = session.get(url, allow_redirects=True, timeout=timeout)
        
        # Small delay to be respectful to servers
        time.sleep(0.5)
        if r.status_code >= 400:
            logger.info(f"fetch skip (status={r.status_code}) {url}")
            return None, None

        html = r.text or ""
        extracted = ""
        try:
            from trafilatura import extract
            extracted = extract(html, include_comments=False, include_tables=False) or ""
        except Exception:
            pass

        if looks_like_soft_404(html, r.status_code, extracted_text=extracted, min_text_bytes=500):
            logger.info(f"fetch skip (soft-404) {url}")
            return None, None

        return html, extracted

    except Exception as e:
        logger.warning(f"fetch error {url}: {e}")
        return None, None


def fetch_pdf_text(url: str, timeout: int = 30) -> str:
    """Fetch and extract text from a PDF URL."""
    try:
        from pdfminer.high_level import extract_text as pdf_extract_text
        PDF_SUPPORT = True
    except ImportError:
        PDF_SUPPORT = False
    
    if not PDF_SUPPORT:
        raise HTTPException(status_code=501, detail="PDF ingestion not enabled. Install pdfminer.six.")

    r = session.get(url, timeout=timeout)
    if r.status_code >= 400:
        raise HTTPException(status_code=400, detail=f"Failed to fetch PDF (HTTP {r.status_code})")

    ct = (r.headers.get("Content-Type") or "").lower()
    if "pdf" not in ct and not url.lower().endswith(".pdf"):
        raise HTTPException(status_code=400, detail="URL does not look like a PDF.")

    try:
        return pdf_extract_text(io.BytesIO(r.content))
    except Exception:
        raise HTTPException(status_code=400, detail="Could not extract text from PDF.")
