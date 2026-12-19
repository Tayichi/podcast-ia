"""Genera una muestra de un minuto con las voces configuradas, sin usar Claude.

  python probar_voces.py            → work/muestra-<proveedor>.mp3
  python probar_voces.py --listar   → voces de Gemini con acento de España

Sirve para escuchar las voces (y probar otras con GEMINI_VOICE_HOST_1/2) antes de
generar episodios.
"""
import logging
import sys

import requests

import config
from podcast.tts import synthesize_episode

L, D = config.HOSTS[0]["name"], config.HOSTS[1]["name"]
LINES = [
    (L, f"Buenos días y bienvenidos a {config.PODCAST['title']}. Soy {L} y, como cada mañana, repasamos en cinco minutos lo más importante de la inteligencia artificial.", ""),
    (D, f"Y yo soy {D}. Aunque hoy, siendo sinceros, es una prueba: estamos comprobando cómo suenan nuestras voces.", ""),
    (L, "Exacto. A partir de mañana el programa se escribirá solo, a partir de las noticias del día, y nosotros lo comentaremos.", ""),
    (D, "Oye, ¿y quién decide qué noticias entran? Porque cada día salen decenas de anuncios, y no todos merecen la pena.", "con curiosidad"),
    (L, "Buena pregunta. Un modelo de lenguaje lee los titulares de más de diez fuentes, descarta lo promocional y se queda con las historias que de verdad importan.", ""),
    (D, "Me gusta. Mientras no nos haga leer notas de prensa con entusiasmo forzado, yo firmo.", "con ironía"),
    (L, "Prometido. Nos escuchamos mañana con las primeras noticias de verdad.", ""),
    (D, "¡Hasta mañana!", ""),
]


def listar_voces(language_code: str = "es-ES") -> None:
    """Muestra las voces de Gemini de la biblioteca para ese idioma y región."""
    session = requests.Session()
    session.headers["x-goog-api-key"] = config.TTS["gemini_key"]
    url, params, voices = "https://generativelanguage.googleapis.com/v1beta/voices", {"language_code": language_code, "page_size": 100}, []
    while True:
        response = session.get(url, params=params, timeout=30)
        response.raise_for_status()
        data = response.json()
        voices += data.get("voices", [])
        if not data.get("next_page_token"):
            break
        params["page_token"] = data["next_page_token"]
    for v in voices:
        print(f"{v['id']:<22} {v.get('gender', ''):<8} {v.get('description', '')}")


if __name__ == "__main__":
    if "--listar" in sys.argv:
        listar_voces()
        sys.exit()
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(message)s", datefmt="%H:%M:%S")
    provider = config.TTS["provider"]
    out = config.WORK_DIR / f"muestra-{provider}.mp3"
    lines = [{"speaker": s, "text": t, "style": st} for s, t, st in LINES]
    duration = synthesize_episode(lines, config.HOSTS, config.TTS, out_path=out, cache_dir=config.WORK_DIR / "muestra-cache")
    print(f"\nMuestra lista ({duration:.0f} s, {provider}): {out}")
