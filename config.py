"""Configuración del podcast.

Casi todo se puede cambiar con variables de entorno (en local, en el archivo .env;
en GitHub Actions, como secrets o variables del repositorio). Lo que no tiene
variable, como las fuentes de noticias o la personalidad de los presentadores,
se edita directamente aquí.
"""
from __future__ import annotations

import os
from pathlib import Path

ROOT = Path(__file__).resolve().parent


def _load_dotenv(path: Path = ROOT / ".env") -> None:
    """Carga un .env sencillo (CLAVE=valor) sin depender de librerías externas."""
    if not path.exists():
        return
    for raw in path.read_text(encoding="utf-8").splitlines():
        line = raw.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, value = line.split("=", 1)
        os.environ.setdefault(key.strip(), value.strip().strip('"').strip("'"))


_load_dotenv()


def env(name: str, default: str = "") -> str:
    """Lee una variable de entorno; si está vacía, usa el valor por defecto."""
    return os.environ.get(name, "").strip() or default


# --- El programa -------------------------------------------------------------

PODCAST = {
    "title": env("PODCAST_TITLE", "La prevIA del Daily"),
    "description": env(
        "PODCAST_DESCRIPTION",
        "La previa de tu Daily: de lunes a viernes, en unos cinco minutos, dos "
        "presentadores repasan y comentan las novedades más importantes de la "
        "inteligencia artificial (IA generativa, modelos de lenguaje, lanzamientos, "
        "investigación y negocio) para que llegues a la reunión al día.",
    ),
    "author": env("PODCAST_AUTHOR", "La prevIA del Daily"),
    "email": env("PODCAST_EMAIL", ""),  # opcional; algunos directorios lo piden
    "language": "es-es",
    "category": "Technology",
    "explicit": False,
    # URL pública donde se sirve la carpeta del sitio (feed.xml, episodios...).
    "base_url": env("PODCAST_BASE_URL", "http://localhost:8000").rstrip("/"),
}

TIMEZONE = env("PODCAST_TIMEZONE", "Europe/Madrid")

# --- Los presentadores -------------------------------------------------------
# gemini_voice: voz de Gemini con acento castellano (lista completa: python probar_voces.py --listar).
# voice: voz de Microsoft para los proveedores edge/azure (`edge-tts --list-voices | grep es-`).
# Conviene que las dos voces se distingan bien (por ejemplo, una femenina y otra masculina).

HOSTS = [
    {
        "name": env("HOST_1_NAME", "Lucía"),
        "gemini_voice": env("GEMINI_VOICE_HOST_1", "es-es-commercial-3"),
        "voice": env("VOICE_HOST_1", "es-ES-ElviraNeural"),
        "role": (
            "Presentadora principal e ingeniera de machine learning. Lleva el ritmo "
            "del programa y explica lo técnico con claridad, con ejemplos y analogías."
        ),
    },
    {
        "name": env("HOST_2_NAME", "Dani"),
        "gemini_voice": env("GEMINI_VOICE_HOST_2", "es-es-training-11"),
        "voice": env("VOICE_HOST_2", "es-ES-AlvaroNeural"),
        "role": (
            "Copresentador, periodista tecnológico curioso y algo escéptico. Hace las "
            "preguntas que se haría el oyente, aporta el ángulo de negocio e impacto, "
            "busca la letra pequeña y pone el punto de humor."
        ),
    },
]

# --- El episodio -------------------------------------------------------------

# Proveedor de voz: gemini si hay GEMINI_API_KEY; si no, edge (ver TTS más abajo).
TTS_PROVIDER = env("TTS_PROVIDER", "gemini" if env("GEMINI_API_KEY") else "edge")

EPISODE = {
    # Gemini habla a ~170 palabras/min y las voces de Microsoft a ~145:
    # el valor por defecto apunta a unos 5 minutos en cada caso.
    "target_words": int(env("TARGET_WORDS", "900" if TTS_PROVIDER == "gemini" else "750")),
    "max_stories": int(env("MAX_STORIES", "5")),
    # Ventana de noticias: 36 h cubre bien los fines de semana y husos horarios.
    "lookback_hours": int(env("LOOKBACK_HOURS", "36")),
    "max_candidates": 40,  # noticias que se le pasan a Claude para elegir
    "per_feed_limit": 8,  # para que ninguna fuente acapare la lista
    "keep_episodes": int(env("KEEP_EPISODES", "30")),  # episodios que se publican
}

# --- Servicios ---------------------------------------------------------------

CLAUDE = {
    "model": env("PODCAST_CLAUDE_MODEL", "claude-opus-5-5"),
    "effort": env("PODCAST_CLAUDE_EFFORT", "medium"),  # low | medium | high | xhigh | max
}

TTS = {
    # "gemini": el más natural; lee el diálogo entero con las dos voces. Necesita GEMINI_API_KEY.
    # "edge": gratis y sin cuenta (servicio no oficial de Microsoft Edge), menos natural.
    # "azure": Azure AI Speech, oficial, mismas voces que edge; necesita clave.
    "provider": TTS_PROVIDER,
    "gemini_key": env("GEMINI_API_KEY"),
    "gemini_model": env("GEMINI_TTS_MODEL", "gemini-3.8-flash-tts"),
    "gemini_block_chars": 2500,  # el guion se envía en bloques de este tamaño
    "rate": env("TTS_RATE", "+0%"),  # velocidad (solo edge/azure), p. ej. "+10%"
    "azure_key": env("AZURE_SPEECH_KEY"),
    "azure_region": env("AZURE_SPEECH_REGION", "westeurope"),
}

# --- Fuentes de noticias (RSS/Atom) ------------------------------------------

FEEDS = [
    {"name": "OpenAI", "url": "https://openai.com/news/rss.xml"},
    {"name": "Google DeepMind", "url": "https://deepmind.google/blog/rss.xml"},
    {"name": "Google AI", "url": "https://blog.google/technology/ai/rss/"},
    {"name": "Hugging Face", "url": "https://huggingface.co/blog/feed.xml"},
    {"name": "The Verge", "url": "https://www.theverge.com/rss/ai-artificial-intelligence/index.xml"},
    {"name": "TechCrunch", "url": "https://techcrunch.com/category/artificial-intelligence/feed/"},
    {"name": "MIT Technology Review", "url": "https://www.technologyreview.com/topic/artificial-intelligence/feed"},
    {"name": "Ars Technica", "url": "https://arstechnica.com/ai/feed/"},
    {"name": "Simon Willison", "url": "https://simonwillison.net/atom/everything/"},
    {
        "name": "Hacker News",
        "url": "https://hnrss.org/newest?q=AI+OR+LLM+OR+OpenAI+OR+Anthropic+OR+Gemini+OR+Claude&points=150",
    },
]

# --- Carpetas ----------------------------------------------------------------

SITE_DIR = Path(env("SITE_DIR", str(ROOT / "site")))  # lo que se publica
WORK_DIR = Path(env("WORK_DIR", str(ROOT / "work")))  # guiones y audios parciales
