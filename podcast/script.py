"""Escribe el guion del episodio (un diálogo entre dos presentadores) con Claude."""
from __future__ import annotations

import json
import logging
from datetime import date
from typing import List, Sequence

import anthropic

from .dates import fecha_larga
from .news import NewsItem

log = logging.getLogger(__name__)

# Si Claude rechaza la petición por sus filtros de seguridad, la API la reintenta
# automáticamente con un modelo alternativo dentro de la misma llamada.
FALLBACK_BETA = "server-side-fallback-2026-07-01"


class ScriptError(RuntimeError):
    pass


def _schema(host_names: Sequence[str]) -> dict:
    return {
        "type": "object",
        "properties": {
            "title": {"type": "string"},
            "description": {"type": "string"},
            "story_ids": {"type": "array", "items": {"type": "integer"}},
            "lines": {
                "type": "array",
                "items": {
                    "type": "object",
                    "properties": {
                        "speaker": {"type": "string", "enum": list(host_names)},
                        "text": {"type": "string"},
                        "style": {"type": "string"},
                    },
                    "required": ["speaker", "text", "style"],
                    "additionalProperties": False,
                },
            },
        },
        "required": ["title", "description", "story_ids", "lines"],
        "additionalProperties": False,
    }


def _system_prompt(podcast: dict, hosts: Sequence[dict], episode: dict) -> str:
    h1, h2 = hosts[0], hosts[1]
    return f"""Escribes el guion de «{podcast['title']}», un podcast en español de España que sale de lunes a viernes, de unos cinco minutos, sobre inteligencia artificial: IA generativa, modelos de lenguaje, lanzamientos, investigación, negocio y regulación. Se escucha justo antes del Daily, la reunión diaria con la que el equipo empieza la jornada: es la previa para llegar a esa reunión al día de lo que pasa en la IA. En el diálogo, el nombre del programa se escribe «La previa del Daily».

El programa es una conversación entre dos presentadores:
- {h1['name']}: {h1['role']}
- {h2['name']}: {h2['role']}

Cada día recibes una lista de noticias recientes con titular, fuente, fecha, resumen y enlace. Tu trabajo:
1. Elegir hasta {episode['max_stories']} historias, las más relevantes para alguien que sigue la IA de cerca. Prioriza lanzamientos de modelos y productos, investigación con impacto real, movimientos importantes de empresas y regulación. Si varias noticias cuentan lo mismo, trátalas como una sola historia. Descarta lo promocional o menor, y lo que no sea de IA.
2. Escribir el diálogo completo, de unas {episode['target_words']} palabras en total.

Cómo suena el programa:
- Abre {h1['name']} saludando y adelantando en una frase los temas del día. Al final, una despedida breve que puede mandar al oyente a su Daily: hasta mañana, o hasta el lunes si es viernes. Los lunes, las noticias candidatas abarcan también el fin de semana.
- Es una conversación de verdad, no dos personas leyendo titulares por turnos: se preguntan, se matizan, a veces discrepan y explican por qué importa cada noticia. Intervenciones cortas, de una a cuatro frases, con turnos que se alternan a menudo.
- Tono cercano y con criterio, como dos colegas que saben del tema. Humor solo si sale natural; nada de entusiasmo forzado ni muletillas de locutor.
- Cuenta solo hechos que aparezcan en las noticias proporcionadas; si un dato no está claro, dilo en lugar de suponerlo. El análisis y las opiniones deben sonar como tales.
- Menciona la fuente con naturalidad cuando aporte credibilidad, por ejemplo «según The Verge».

El texto irá directamente a un sintetizador de voz, así que:
- Escribe solo lo que se pronuncia: sin markdown, emojis, URLs, acotaciones ni paréntesis.
- Cuando haya ambigüedad, escribe cifras, siglas y versiones de modelos como deben leerse en voz alta, por ejemplo «GPT cinco» o «tres mil millones de dólares».
- Los teléfonos se escriben como se dicen, no como cantidades: el 024 es «cero veinticuatro», no «veinticuatro» ni «ciento veinticuatro». Revisa con especial cuidado cualquier teléfono o servicio de ayuda que menciones.
- No incluyas el nombre del presentador al principio de su propia intervención.
- En cada intervención, el campo style es una indicación breve de cómo decirla, por ejemplo «con sorpresa», «riéndose» o «con ironía». Déjalo vacío en la mayoría de intervenciones y úsalo solo cuando cambie de verdad el tono.

Además del diálogo, devuelve un título breve y atractivo para el episodio (sin la fecha), una descripción de dos o tres frases para la ficha del podcast y, en story_ids, los números de las noticias que has usado."""


def _user_prompt(items: Sequence[NewsItem], episode_date: date, lookback_hours: int, recent_titles: Sequence[str]) -> str:
    parts = [
        f"Fecha del episodio: {fecha_larga(episode_date)}.",
        "",
        f"Noticias candidatas de las últimas {lookback_hours} horas:",
    ]
    for i, item in enumerate(items, start=1):
        parts += [
            "",
            f"[{i}] {item.title}",
            f"Fuente: {item.source} · {item.published.strftime('%Y-%m-%d %H:%M')} UTC",
        ]
        if item.summary:
            parts.append(item.summary)
        parts.append(f"Enlace: {item.link}")
    if recent_titles:
        parts += ["", "Títulos de los episodios anteriores (evita repetir temas salvo que haya novedades):"]
        parts += [f"- {title}" for title in recent_titles]
    return "\n".join(parts)


def _final_text(response) -> str:
    """Une los bloques de texto de la respuesta final.

    Si hubo un rechazo y entró el modelo alternativo, la respuesta incluye un bloque
    'fallback': nos quedamos solo con el texto que viene después del último.
    """
    chunks: List[str] = []
    for block in response.content:
        if block.type == "fallback":
            log.info("Claude declinó y continuó %s", block.to.model)
            chunks = []
        elif block.type == "text":
            chunks.append(block.text)
    return "".join(chunks)


def generate_script(
    items: Sequence[NewsItem],
    *,
    episode_date: date,
    podcast: dict,
    hosts: Sequence[dict],
    episode: dict,
    claude: dict,
    recent_titles: Sequence[str] = (),
) -> dict:
    host_names = [h["name"] for h in hosts]
    client = anthropic.Anthropic()  # usa ANTHROPIC_API_KEY o el perfil de `ant auth login`

    try:
        with client.beta.messages.stream(
            model=claude["model"],
            max_tokens=16000,
            betas=[FALLBACK_BETA],
            fallbacks="default",
            output_config={
                "effort": claude["effort"],
                "format": {"type": "json_schema", "schema": _schema(host_names)},
            },
            system=_system_prompt(podcast, hosts, episode),
            messages=[{
                "role": "user",
                "content": _user_prompt(items, episode_date, episode["lookback_hours"], recent_titles),
            }],
        ) as stream:
            response = stream.get_final_message()
    except anthropic.AuthenticationError as exc:
        raise ScriptError(
            "Claude rechazó las credenciales: revisa ANTHROPIC_API_KEY o vuelve a ejecutar `ant auth login`."
        ) from exc
    except anthropic.APIStatusError as exc:
        raise ScriptError(f"Error de la API de Claude ({exc.status_code}): {exc.message}") from exc
    except anthropic.APIConnectionError as exc:
        raise ScriptError(f"No se pudo conectar con la API de Claude: {exc}") from exc

    if response.stop_reason == "refusal":
        raise ScriptError("Claude declinó escribir el guion de hoy (stop_reason=refusal).")
    if response.stop_reason == "max_tokens":
        raise ScriptError("El guion se cortó por longitud (max_tokens); prueba con menos noticias o menos esfuerzo.")

    try:
        script = json.loads(_final_text(response))
    except json.JSONDecodeError as exc:
        raise ScriptError(f"La respuesta de Claude no es un JSON válido: {exc}") from exc

    script["lines"] = [
        {"speaker": line["speaker"], "text": line["text"].strip(), "style": line.get("style", "").strip()}
        for line in script.get("lines", [])
        if line.get("text", "").strip() and line.get("speaker") in host_names
    ]
    if len(script["lines"]) < 4:
        raise ScriptError("El guion generado está casi vacío.")

    words = sum(len(line["text"].split()) for line in script["lines"])
    usage = response.usage
    log.info(
        "Guion: «%s», %d intervenciones, %d palabras (tokens: %s entrada, %s salida)",
        script["title"], len(script["lines"]), words, usage.input_tokens, usage.output_tokens,
    )
    return script
