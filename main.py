"""Genera el episodio del día: noticias → guion (Claude) → audio (Gemini TTS) → feed.

Uso:
  python main.py               episodio completo de hoy
  python main.py --dry-run     solo muestra las noticias candidatas (no usa ninguna API)
  python main.py --no-audio    escribe el guion pero no genera el audio
  python main.py --script work/2026-12-19/script.json   genera el audio de un guion ya escrito
"""
from __future__ import annotations

import argparse
import json
import logging
import sys
from datetime import date, datetime
from pathlib import Path
from zoneinfo import ZoneInfo

import config
from podcast.dates import fecha_corta
from podcast.feed import add_episode, copy_cover, load_episodes, prune, save_episodes, write_feed, write_index
from podcast.news import fetch_news

log = logging.getLogger("podcast")


def parse_args() -> argparse.Namespace:
    p = argparse.ArgumentParser(description="Genera el episodio diario del podcast de IA.")
    p.add_argument("--dry-run", action="store_true", help="solo muestra las noticias candidatas")
    p.add_argument("--no-audio", action="store_true", help="escribe el guion pero no genera el audio")
    p.add_argument("--script", type=Path, help="usa un guion JSON ya escrito en lugar de llamar a Claude")
    p.add_argument("--date", help="fecha del episodio, AAAA-MM-DD (por defecto, hoy)")
    p.add_argument("--force", action="store_true", help="regenera el episodio aunque ya exista")
    return p.parse_args()


def check_audio_config() -> None:
    tts = config.TTS
    if tts["provider"] == "gemini" and not tts["gemini_key"]:
        sys.exit("TTS_PROVIDER=gemini necesita GEMINI_API_KEY (o usa TTS_PROVIDER=edge, sin clave).")
    if tts["provider"] == "azure" and not tts["azure_key"]:
        sys.exit("TTS_PROVIDER=azure necesita AZURE_SPEECH_KEY (o usa TTS_PROVIDER=edge, sin clave).")
    if tts["provider"] not in ("gemini", "edge", "azure"):
        sys.exit(f"TTS_PROVIDER desconocido: {tts['provider']!r} (usa 'gemini', 'edge' o 'azure').")


def publish_site(site_dir: Path, episodes: list) -> None:
    """Regenera feed.xml e index.html y copia la portada."""
    site_dir.mkdir(parents=True, exist_ok=True)
    cover = copy_cover(config.ROOT / "assets", site_dir)
    write_feed(site_dir, config.PODCAST, episodes, cover)
    write_index(site_dir, config.PODCAST, episodes, cover)


def main() -> int:
    args = parse_args()
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s", datefmt="%H:%M:%S")
    for noisy in ("httpx", "httpx2"):  # el SDK de Anthropic registra cada petición HTTP
        logging.getLogger(noisy).setLevel(logging.WARNING)

    tz = ZoneInfo(config.TIMEZONE)
    episode_date = date.fromisoformat(args.date) if args.date else datetime.now(tz).date()
    site_dir, work_dir = config.SITE_DIR, config.WORK_DIR / episode_date.isoformat()
    episodes = load_episodes(site_dir)

    if not (args.force or args.dry_run or args.no_audio) and any(e["date"] == episode_date.isoformat() for e in episodes):
        log.info("El episodio del %s ya existe (usa --force para regenerarlo); solo se actualiza el feed.", episode_date)
        publish_site(site_dir, episodes)
        return 0

    if episode_date.weekday() >= 5 and not (args.force or args.date or args.dry_run):
        log.info("El %s es fin de semana: no hay episodio (usa --force para generarlo); solo se actualiza el feed.", episode_date)
        publish_site(site_dir, episodes)
        return 0

    # Sale de lunes a viernes: el lunes recoge también las noticias del fin de semana.
    episode_cfg = dict(config.EPISODE)
    if episode_date.weekday() == 0:
        episode_cfg["lookback_hours"] += 48

    # 1. Noticias y guion ------------------------------------------------------
    if args.script:
        script = json.loads(args.script.read_text(encoding="utf-8"))
        sources = script.get("sources", [])
    else:
        covered = [s["link"] for e in episodes[:7] for s in e.get("sources", [])]
        items = fetch_news(
            config.FEEDS,
            lookback_hours=episode_cfg["lookback_hours"],
            max_items=config.EPISODE["max_candidates"],
            per_feed_limit=config.EPISODE["per_feed_limit"],
            exclude_links=covered,
        )
        if args.dry_run:
            print(f"\n{len(items)} noticias candidatas para el {episode_date}:\n")
            for i, item in enumerate(items, 1):
                print(f"[{i:2}] {item.published:%d/%m %H:%M} {item.source:<22} {item.title}")
            return 0
        if not items:
            log.error("No se encontró ninguna noticia reciente; revisa las fuentes en config.py.")
            return 1
        if not args.no_audio:
            check_audio_config()  # antes de pagar el guion, comprobamos que habrá audio

        from podcast.script import ScriptError, generate_script
        try:
            script = generate_script(
                items,
                episode_date=episode_date,
                podcast=config.PODCAST,
                hosts=config.HOSTS,
                episode=episode_cfg,
                claude=config.CLAUDE,
                recent_titles=[e["script_title"] for e in episodes[:5]],
            )
        except ScriptError as exc:
            log.error("%s", exc)
            return 1
        sources = [
            {"title": items[i - 1].title, "link": items[i - 1].link, "source": items[i - 1].source}
            for i in script.get("story_ids", []) if 1 <= i <= len(items)
        ]
        script["sources"] = sources
        work_dir.mkdir(parents=True, exist_ok=True)
        script_path = work_dir / "script.json"
        script_path.write_text(json.dumps(script, ensure_ascii=False, indent=2), encoding="utf-8")
        log.info("Guion guardado en %s", script_path)

    if args.no_audio:
        print(f"\n{script['title']}\n{script['description']}\n")
        for line in script["lines"]:
            print(f"{line['speaker'].upper()}: {line['text']}\n")
        return 0

    # 2. Audio -----------------------------------------------------------------
    check_audio_config()
    from podcast.tts import TTSError, synthesize_episode
    audio_rel = f"episodes/{episode_date.isoformat()}.mp3"
    try:
        duration = synthesize_episode(
            script["lines"], config.HOSTS, config.TTS,
            out_path=site_dir / audio_rel, cache_dir=work_dir / "audio",
        )
    except TTSError as exc:
        log.error("%s", exc)
        return 1

    # 3. Feed y web ------------------------------------------------------------
    episode = {
        "date": episode_date.isoformat(),
        "title": f"{script['title']} | {fecha_corta(episode_date)}",
        "script_title": script["title"],
        "description": script["description"],
        "file": audio_rel,
        "bytes": (site_dir / audio_rel).stat().st_size,
        "duration": round(duration, 1),
        "published": datetime.now(tz).isoformat(timespec="seconds"),
        "sources": sources,
    }
    episodes = prune(site_dir, add_episode(episodes, episode), config.EPISODE["keep_episodes"])
    save_episodes(site_dir, episodes)
    publish_site(site_dir, episodes)
    log.info("Listo: %s (%d:%02d min) → %s", episode["title"], duration // 60, duration % 60, site_dir / audio_rel)
    return 0


if __name__ == "__main__":
    sys.exit(main())
