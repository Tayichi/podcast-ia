"""Mantiene la lista de episodios y genera el feed RSS del podcast y una web sencilla."""
from __future__ import annotations

import json
import logging
import shutil
from datetime import date, datetime
from email.utils import format_datetime
from html import escape
from pathlib import Path
from typing import List

from .dates import fecha_larga

log = logging.getLogger(__name__)

EPISODES_FILE = "episodes.json"
COVER_NAMES = ("cover.jpg", "cover.png")


def load_episodes(site_dir: Path) -> List[dict]:
    path = site_dir / EPISODES_FILE
    if not path.exists():
        return []
    return json.loads(path.read_text(encoding="utf-8"))


def save_episodes(site_dir: Path, episodes: List[dict]) -> None:
    site_dir.mkdir(parents=True, exist_ok=True)
    (site_dir / EPISODES_FILE).write_text(json.dumps(episodes, ensure_ascii=False, indent=2), encoding="utf-8")


def add_episode(episodes: List[dict], episode: dict) -> List[dict]:
    """Añade (o sustituye, si ya existía esa fecha) un episodio. Más reciente primero."""
    others = [e for e in episodes if e["date"] != episode["date"]]
    return sorted(others + [episode], key=lambda e: e["date"], reverse=True)


def prune(site_dir: Path, episodes: List[dict], keep: int) -> List[dict]:
    """Conserva los `keep` episodios más recientes y borra el audio de los demás."""
    for old in episodes[keep:]:
        audio = site_dir / old["file"]
        if audio.exists():
            audio.unlink()
            log.info("Retirado el episodio antiguo %s", old["date"])
    return episodes[:keep]


def copy_cover(assets_dir: Path, site_dir: Path) -> str:
    """Copia la portada (assets/cover.jpg o .png) al sitio y devuelve su nombre."""
    for name in COVER_NAMES:
        if (assets_dir / name).exists():
            shutil.copyfile(assets_dir / name, site_dir / name)
            return name
    return ""


def _episode_html(episode: dict) -> str:
    sources = "".join(
        f'<li><a href="{escape(s["link"])}">{escape(s["title"])}</a> ({escape(s["source"])})</li>'
        for s in episode.get("sources", [])
    )
    body = f"<p>{escape(episode['description'])}</p>"
    if sources:
        body += f"<p>Fuentes:</p><ul>{sources}</ul>"
    return body


def write_feed(site_dir: Path, podcast: dict, episodes: List[dict], cover: str) -> Path:
    base = podcast["base_url"]
    explicit = "true" if podcast["explicit"] else "false"
    items = []
    for ep in episodes:
        published = datetime.fromisoformat(ep["published"])
        items.append(f"""    <item>
      <title>{escape(ep['title'])}</title>
      <description>{escape(_episode_html(ep))}</description>
      <itunes:summary>{escape(ep['description'])}</itunes:summary>
      <enclosure url="{escape(f"{base}/{ep['file']}")}" length="{ep['bytes']}" type="audio/mpeg"/>
      <guid isPermaLink="false">{escape(f"{base}/{ep['file']}")}</guid>
      <pubDate>{format_datetime(published)}</pubDate>
      <itunes:duration>{int(round(ep['duration']))}</itunes:duration>
      <itunes:episodeType>full</itunes:episodeType>
      <itunes:explicit>{explicit}</itunes:explicit>
    </item>""")

    image = ""
    if cover:
        cover_url = escape(f"{base}/{cover}")
        image = (f'  <itunes:image href="{cover_url}"/>\n'
                 f"  <image><url>{cover_url}</url><title>{escape(podcast['title'])}</title><link>{escape(base)}/</link></image>\n")
    owner = ""
    if podcast["email"]:
        owner = (f"  <itunes:owner><itunes:name>{escape(podcast['author'])}</itunes:name>"
                 f"<itunes:email>{escape(podcast['email'])}</itunes:email></itunes:owner>\n")

    xml = f"""<?xml version="1.0" encoding="UTF-8"?>
<rss version="2.0" xmlns:itunes="http://www.itunes.com/dtds/podcast-1.0.dtd" xmlns:atom="http://www.w3.org/2005/Atom">
<channel>
  <title>{escape(podcast['title'])}</title>
  <link>{escape(base)}/</link>
  <atom:link href="{escape(base)}/feed.xml" rel="self" type="application/rss+xml"/>
  <description>{escape(podcast['description'])}</description>
  <language>{podcast['language']}</language>
  <itunes:author>{escape(podcast['author'])}</itunes:author>
  <itunes:summary>{escape(podcast['description'])}</itunes:summary>
  <itunes:category text="{escape(podcast['category'])}"/>
  <itunes:explicit>{explicit}</itunes:explicit>
  <itunes:type>episodic</itunes:type>
{image}{owner}{chr(10).join(items)}
</channel>
</rss>
"""
    path = site_dir / "feed.xml"
    path.write_text(xml, encoding="utf-8")
    return path


def write_index(site_dir: Path, podcast: dict, episodes: List[dict], cover: str) -> Path:
    """Página web para escuchar los episodios desde el navegador."""
    cards = []
    for ep in episodes:
        d = date.fromisoformat(ep["date"])
        cards.append(f"""<article>
  <p class="date">{escape(fecha_larga(d).capitalize())}</p>
  <h2>{escape(ep['script_title'])}</h2>
  <audio controls preload="none" src="{escape(ep['file'])}"></audio>
  {_episode_html(ep)}
</article>""")
    cover_img = f'<img src="{escape(cover)}" alt="" width="120" height="120">' if cover else ""
    page = f"""<!DOCTYPE html>
<html lang="es">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>{escape(podcast['title'])}</title>
<link rel="alternate" type="application/rss+xml" title="{escape(podcast['title'])}" href="feed.xml">
<style>
  body {{ font: 16px/1.55 system-ui, sans-serif; max-width: 720px; margin: 0 auto; padding: 32px 20px; color: #1d1d1f; }}
  header {{ display: flex; gap: 20px; align-items: center; margin-bottom: 32px; }}
  header img {{ border-radius: 12px; }}
  h1 {{ margin: 0 0 4px; }}
  article {{ border-top: 1px solid #ddd; padding: 20px 0; }}
  h2 {{ font-size: 1.15rem; margin: 0 0 12px; }}
  .date {{ color: #6e6e73; font-size: .875rem; margin: 0 0 4px; }}
  audio {{ width: 100%; }}
  a {{ color: #0a66c2; }}
</style>
</head>
<body>
<header>{cover_img}<div><h1>{escape(podcast['title'])}</h1><p>{escape(podcast['description'])}</p><p><a href="feed.xml">Feed RSS para tu app de podcasts</a></p></div></header>
{chr(10).join(cards) or "<p>Todavía no hay episodios.</p>"}
</body>
</html>
"""
    path = site_dir / "index.html"
    path.write_text(page, encoding="utf-8")
    return path
