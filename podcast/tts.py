"""Convierte el guion en audio y lo monta en un MP3.

Proveedores de voz (TTS_PROVIDER):

- "gemini" (recomendado, el más natural): Gemini 3.8 Flash TTS lee el diálogo entero
  con las dos voces a la vez, así que los turnos, las preguntas y las reacciones suenan
  a conversación real. Necesita GEMINI_API_KEY (tiene plan gratuito en Google AI Studio).
- "edge": las voces neuronales de Microsoft Edge vía edge-tts. Gratis y sin cuenta,
  pero menos naturales y no es un servicio oficial (Microsoft podría cortarlo).
- "azure": Azure AI Speech, el servicio oficial con las mismas voces que "edge".
"""
from __future__ import annotations

import base64
import hashlib
import io
import logging
import time
import unicodedata
import wave
from pathlib import Path
from typing import Callable, Dict, List, Sequence, Tuple
from xml.sax.saxutils import escape, quoteattr

import requests

log = logging.getLogger(__name__)


class TTSError(RuntimeError):
    """Error que no se arregla reintentando (clave inválida, voz inexistente...)."""


def _with_retries(fn: Callable[[], bytes], what: str, waits: Sequence[int] = (5, 15, 45)) -> bytes:
    for attempt in range(len(waits) + 1):
        try:
            return fn()
        except TTSError:
            raise
        except Exception as exc:
            if attempt == len(waits):
                raise TTSError(f"No se pudo generar {what}: {exc}") from exc
            log.warning("Fallo al generar %s (%s); reintento en %ss", what, exc, waits[attempt])
            time.sleep(waits[attempt])
    raise AssertionError("inalcanzable")


def _cache_key(*parts: str) -> str:
    return hashlib.sha1("|".join(parts).encode("utf-8")).hexdigest()[:16]


# --- Gemini: el diálogo completo con dos voces --------------------------------

GEMINI_URL = "https://generativelanguage.googleapis.com/v1beta/interactions"
MP3_BITRATE_KBPS = 64
PAUSE_BETWEEN_BLOCKS_S = 0.35


def _speaker_label(name: str) -> str:
    """Etiqueta interna sin tildes ('Lucía' → 'Lucia'); no se pronuncia."""
    return unicodedata.normalize("NFKD", name).encode("ascii", "ignore").decode() or "Host"


def _blocks(lines: Sequence[dict], max_chars: int) -> List[List[dict]]:
    """Agrupa intervenciones consecutivas en bloques de hasta max_chars caracteres."""
    blocks: List[List[dict]] = [[]]
    size = 0
    for line in lines:
        if blocks[-1] and size + len(line["text"]) > max_chars:
            blocks.append([])
            size = 0
        blocks[-1].append(line)
        size += len(line["text"])
    return blocks


def _decode_audio(raw: bytes) -> Tuple[bytes, int]:
    """Devuelve (PCM 16 bits mono, frecuencia de muestreo) a partir de WAV o PCM crudo."""
    if raw[:4] != b"RIFF":
        return raw, 24000  # audio/l16 sin cabecera
    with wave.open(io.BytesIO(raw)) as wav:
        if wav.getsampwidth() != 2 or wav.getnchannels() != 1:
            raise TTSError(f"Formato de audio inesperado de Gemini: {wav.getparams()}")
        return wav.readframes(wav.getnframes()), wav.getframerate()


def _gemini_block(session: requests.Session, block: Sequence[dict], voices: Dict[str, str], cfg: dict) -> bytes:
    body = {
        "model": cfg["gemini_model"],
        "input": [{
            "type": "user_input",
            "content": [
                {
                    "type": "text",
                    "text": line["text"],
                    "annotations": [{
                        "type": "speech_metadata",
                        "speaker": _speaker_label(line["speaker"]),
                        "style": line.get("style", ""),
                    }],
                }
                for line in block
            ],
        }],
        "response_format": {"type": "audio"},
        "generation_config": {
            "speech_config": {
                "speakers": [{"speaker": _speaker_label(name), "voice": voice} for name, voice in voices.items()],
            },
        },
    }
    response = session.post(GEMINI_URL, json=body, timeout=300)
    if response.status_code == 429 or response.status_code >= 500:
        raise RuntimeError(f"Gemini respondió {response.status_code}")  # se reintenta
    if response.status_code != 200:
        raise TTSError(f"Gemini respondió {response.status_code}: {response.text[:400]}")
    data = response.json()
    audio = [
        item for step in data.get("steps", []) if step.get("type") == "model_output"
        for item in step.get("content", []) if item.get("type") == "audio"
    ]
    if not audio:
        raise RuntimeError(f"la respuesta no trae audio: {str(data)[:300]}")
    return base64.b64decode(audio[-1]["data"])


def _gemini_episode(lines: Sequence[dict], hosts: Sequence[dict], cfg: dict, cache_dir: Path) -> Tuple[bytes, float]:
    import lameenc

    voices = {h["name"]: h["gemini_voice"] for h in hosts}
    session = requests.Session()
    session.headers.update({"x-goog-api-key": cfg["gemini_key"]})

    pcm_parts: List[bytes] = []
    rate = 24000
    blocks = _blocks(lines, cfg["gemini_block_chars"])
    for i, block in enumerate(blocks):
        key = _cache_key(cfg["gemini_model"], repr(sorted(voices.items())), repr(block))
        cached = cache_dir / f"gemini_{i:02d}_{key}.audio"
        if cached.exists():
            raw = cached.read_bytes()
        else:
            raw = _with_retries(lambda: _gemini_block(session, block, voices, cfg),
                                f"el bloque {i + 1} con Gemini", waits=(20, 40, 60))
            cached.write_bytes(raw)
        pcm, rate = _decode_audio(raw)
        if pcm_parts:
            pcm_parts.append(b"\x00\x00" * int(rate * PAUSE_BETWEEN_BLOCKS_S))
        pcm_parts.append(pcm)
        log.info("Audio: bloque %d/%d (%d intervenciones)", i + 1, len(blocks), len(block))

    pcm = b"".join(pcm_parts)
    encoder = lameenc.Encoder()
    encoder.set_bit_rate(MP3_BITRATE_KBPS)
    encoder.set_in_sample_rate(rate)
    encoder.set_channels(1)
    encoder.set_quality(2)
    mp3 = encoder.encode(pcm) + encoder.flush()
    return mp3, len(pcm) / 2 / rate


# --- Edge y Azure: una petición por intervención -----------------------------

PER_LINE_BITRATE_KBPS = {"edge": 48, "azure": 96}
AZURE_URL = "https://{region}.tts.speech.microsoft.com/cognitiveservices/v1"
AZURE_FORMAT = "audio-24khz-96kbitrate-mono-mp3"


def _edge(text: str, voice: str, cfg: dict, session: requests.Session) -> bytes:
    import edge_tts

    communicate = edge_tts.Communicate(text, voice, rate=cfg["rate"])
    audio = b"".join(chunk["data"] for chunk in communicate.stream_sync() if chunk["type"] == "audio")
    if not audio:
        raise RuntimeError("el servicio devolvió un audio vacío")
    return audio


def _azure(text: str, voice: str, cfg: dict, session: requests.Session) -> bytes:
    lang = "-".join(voice.split("-")[:2])  # "es-ES-ElviraNeural" → "es-ES"
    ssml = (
        f"<speak version='1.0' xml:lang={quoteattr(lang)}><voice name={quoteattr(voice)}>"
        f"<prosody rate={quoteattr(cfg['rate'])}>{escape(text)}</prosody></voice></speak>"
    )
    response = session.post(
        AZURE_URL.format(region=cfg["azure_region"]),
        data=ssml.encode("utf-8"),
        headers={
            "Ocp-Apim-Subscription-Key": cfg["azure_key"],
            "Content-Type": "application/ssml+xml",
            "X-Microsoft-OutputFormat": AZURE_FORMAT,
            "User-Agent": "podcast-ia",
        },
        timeout=60,
    )
    if response.status_code == 200:
        return response.content
    if response.status_code == 429 or response.status_code >= 500:
        raise RuntimeError(f"Azure respondió {response.status_code}")  # se reintenta
    raise TTSError(f"Azure Speech respondió {response.status_code}: {response.text[:300]}")


PER_LINE = {"edge": _edge, "azure": _azure}


def _strip_id3(data: bytes) -> bytes:
    """Quita la cabecera ID3v2 (si la hay) para que no quede en mitad del audio."""
    if data[:3] != b"ID3" or len(data) < 10:
        return data
    size = (data[6] << 21) | (data[7] << 14) | (data[8] << 7) | data[9]
    return data[10 + size:]


def _per_line_episode(lines: Sequence[dict], hosts: Sequence[dict], cfg: dict, cache_dir: Path) -> Tuple[bytes, float]:
    provider = cfg["provider"]
    synth = PER_LINE[provider]
    voices = {h["name"]: h["voice"] for h in hosts}
    session = requests.Session()

    chunks: List[bytes] = []
    for i, line in enumerate(lines):
        voice = voices[line["speaker"]]
        cached = cache_dir / f"{provider}_{i:03d}_{_cache_key(voice, cfg['rate'], line['text'])}.mp3"
        if cached.exists():
            audio = cached.read_bytes()
        else:
            audio = _with_retries(lambda: synth(line["text"], voice, cfg, session), f"la intervención {i + 1}")
            cached.write_bytes(audio)
        chunks.append(_strip_id3(audio))
        log.info("Audio %d/%d (%s)", i + 1, len(lines), line["speaker"])

    data = b"".join(chunks)
    return data, len(data) * 8 / (PER_LINE_BITRATE_KBPS[provider] * 1000)


# --- Punto de entrada ---------------------------------------------------------

def synthesize_episode(lines: Sequence[dict], hosts: Sequence[dict], cfg: dict,
                       out_path: Path, cache_dir: Path) -> float:
    """Genera el MP3 del episodio y devuelve su duración en segundos.

    Los fragmentos se guardan en cache_dir: si algo falla a mitad, al reintentar no se
    vuelven a generar (ni a pagar) los que ya estaban hechos.
    """
    cache_dir.mkdir(parents=True, exist_ok=True)
    provider = cfg["provider"]
    log.info("Generando el audio con %s", provider)
    if provider == "gemini":
        mp3, duration = _gemini_episode(lines, hosts, cfg, cache_dir)
    elif provider in PER_LINE:
        mp3, duration = _per_line_episode(lines, hosts, cfg, cache_dir)
    else:
        raise TTSError(f"TTS_PROVIDER desconocido: {provider!r} (usa 'gemini', 'edge' o 'azure')")
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_bytes(mp3)
    return duration
