"""Recopila noticias recientes de IA desde fuentes RSS/Atom."""
from __future__ import annotations

import calendar
import html
import logging
import re
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from typing import Iterable, List, Optional
from urllib.parse import urlsplit, urlunsplit

import feedparser
import requests

log = logging.getLogger(__name__)

USER_AGENT = "Mozilla/5.0 (compatible; podcast-ia/1.0; +https://github.com)"


@dataclass
class NewsItem:
    title: str
    link: str
    source: str
    published: datetime
    summary: str


def _clean_text(text: str, limit: int = 600) -> str:
    text = re.sub(r"<[^>]+>", " ", text or "")
    text = re.sub(r"\s+", " ", html.unescape(text)).strip()
    return text if len(text) <= limit else text[:limit].rsplit(" ", 1)[0] + "…"


def _published(entry) -> Optional[datetime]:
    for key in ("published_parsed", "updated_parsed", "created_parsed"):
        value = entry.get(key)
        if value:
            return datetime.fromtimestamp(calendar.timegm(value), tz=timezone.utc)
    return None


def normalize_link(link: str) -> str:
    """Quita parámetros de seguimiento y barras finales para detectar duplicados."""
    parts = urlsplit(link.strip())
    return urlunsplit((parts.scheme, parts.netloc.lower(), parts.path.rstrip("/"), "", ""))


def _title_key(title: str) -> str:
    return re.sub(r"[^\w ]", "", title.lower()).strip()


def _fetch_feed(url: str):
    response = requests.get(url, headers={"User-Agent": USER_AGENT}, timeout=20)
    response.raise_for_status()
    return feedparser.parse(response.content)


def fetch_news(
    feeds: Iterable[dict],
    lookback_hours: int,
    max_items: int = 40,
    per_feed_limit: int = 8,
    exclude_links: Iterable[str] = (),
    now: Optional[datetime] = None,
) -> List[NewsItem]:
    """Devuelve las noticias de la ventana de tiempo, sin duplicados, más recientes primero."""
    now = now or datetime.now(timezone.utc)
    cutoff = now - timedelta(hours=lookback_hours)
    seen_links = {normalize_link(link) for link in exclude_links}
    seen_titles = set()
    items: List[NewsItem] = []

    for feed in feeds:
        try:
            parsed = _fetch_feed(feed["url"])
        except Exception as exc:  # una fuente caída no debe parar el episodio
            log.warning("No se pudo leer %s: %s", feed["name"], exc)
            continue
        if not parsed.entries:
            log.warning("%s no devolvió noticias", feed["name"])
            continue

        taken = 0
        for entry in parsed.entries:
            published = _published(entry)
            title = _clean_text(entry.get("title", ""), limit=200)
            link = entry.get("link", "")
            if not (published and title and link) or not (cutoff <= published <= now + timedelta(hours=1)):
                continue
            link_key, title_key = normalize_link(link), _title_key(title)
            if link_key in seen_links or title_key in seen_titles:
                continue
            seen_links.add(link_key)
            seen_titles.add(title_key)
            summary = _clean_text(entry.get("summary") or entry.get("description") or "")
            items.append(NewsItem(title, link, feed["name"], published, summary))
            taken += 1
            if taken >= per_feed_limit:
                break
        log.info("%s: %d noticias en la ventana", feed["name"], taken)

    items.sort(key=lambda item: item.published, reverse=True)
    return items[:max_items]
