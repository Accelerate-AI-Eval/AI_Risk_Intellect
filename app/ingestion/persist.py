# app/ingestion/persist.py

from app.db import SessionLocal
from app.models import Article

def persist_article(
    *,
    text: str,
    html: str | None,
    url: str = "",
    title: str = "",
):
    db = SessionLocal()
    try:
        art = Article(
            url=url,
            title=title,
            raw_text=text,
            html=html
        )
        db.add(art)
        db.commit()
        db.refresh(art)
        return art
    finally:
        db.close()
