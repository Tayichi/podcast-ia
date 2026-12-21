# La prevIA del Daily — podcast de IA de lunes a viernes, generado automáticamente

De lunes a viernes, cada mañana, este proyecto produce un episodio de unos 5 minutos en el que dos presentadores, **Lucía** y **Dani**, comentan las noticias más importantes de IA generativa, LLMs e inteligencia artificial en general, y lo publica como podcast con su feed RSS.

```
Fuentes RSS ──► noticias de las últimas 36 h ──► Claude elige 4-5 y escribe el diálogo
                                                        │
       feed.xml + web ◄── MP3 del episodio ◄── Gemini lee el diálogo con una voz para cada presentador
```

| Paso | Archivo | Qué hace |
|---|---|---|
| Noticias | `podcast/news.py` | Lee ~10 fuentes (OpenAI, Google, Hugging Face, The Verge, TechCrunch, Ars Technica, MIT Tech Review, Hacker News…), filtra por fecha y quita duplicados y temas ya tratados. |
| Guion | `podcast/script.py` | Claude (`claude-opus-5-5`) selecciona las historias y escribe el diálogo en español como JSON estructurado. Solo usa los hechos de las noticias recibidas. |
| Audio | `podcast/tts.py` | Gemini 3.8 Flash TTS lee el diálogo entero con las dos voces a la vez, así que suena a conversación real. Se codifica en MP3 sin necesitar ffmpeg. |
| Publicación | `podcast/feed.py` | Genera `feed.xml` (compatible con Apple Podcasts, Spotify, Pocket Casts, Overcast…) y una web con reproductor. Conserva los últimos 30 episodios. |
| Programación | `.github/workflows/daily.yml` | GitHub Actions lo ejecuta de lunes a viernes y lo publica en GitHub Pages. |

---

## 1. Las voces

Por defecto el audio lo genera **Gemini 3.8 Flash TTS** de Google. A diferencia de leer frase a frase, recibe el diálogo completo con las dos voces, así que las preguntas, reacciones y cambios de turno suenan naturales. Claude puede añadir a cada intervención una breve indicación de tono («con sorpresa», «con ironía») que Gemini interpreta.

1. Crea una clave gratis en [Google AI Studio](https://aistudio.google.com/apikey) y ponla en `GEMINI_API_KEY`.
2. Voces por defecto, ambas con **acento castellano** (de la biblioteca de voces de Gemini, etiquetadas como *Castilian Spanish*): **es-es-commercial-3** para Lucía (mujer de 30 años, cálida y cercana) y **es-es-training-11** para Dani (hombre de 31 años, natural y claro). Para ver las 22 voces de España: `python probar_voces.py --listar`. Se cambian con `GEMINI_VOICE_HOST_1` / `GEMINI_VOICE_HOST_2`; por ejemplo, un tono más de radio veterana: `es-es-podcaster-5` y `es-es-podcaster-7`.
3. Si quieres abaratarlo, `GEMINI_TTS_MODEL=gemini-3.8-flash-lite-tts`.
4. Para escuchar las voces sin generar un episodio: `python probar_voces.py` (crea `work/muestra-gemini.mp3`).

**Coste:** con el plan gratuito de la API de Gemini no pagas nada, pero Google puede usar esos datos para mejorar sus productos (aquí son solo guiones de noticias públicas) y tiene límites de uso. Si activas la facturación, un episodio de 5 minutos cuesta unos 0,07 $ hasta el 31 de diciembre de 2026 y unos 0,14 $ desde el 1 de enero de 2027, según la tarifa publicada.

**Alternativa sin cuenta:** si no defines `GEMINI_API_KEY`, se usan las voces neuronales de Microsoft Edge (`es-ES-ElviraNeural` y `es-ES-AlvaroNeural`) con la librería `edge-tts`: gratis, pero menos naturales, y no es un servicio oficial. Las mismas voces existen de forma oficial en Azure AI Speech (`TTS_PROVIDER=azure`, `AZURE_SPEECH_KEY`, `AZURE_SPEECH_REGION`).

## 2. Pruébalo en tu Mac

Tu Mac trae Python 3.9 y el SDK de Anthropic necesita **Python 3.10 o superior**. Instala la última versión desde [python.org](https://www.python.org/downloads/macos/) (al acabar, ejecuta *Install Certificates.command*) y luego, en la carpeta del proyecto:

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
cp .env.example .env        # y rellena tus claves de Claude y Gemini
```

Para Claude tienes dos opciones en local: iniciar sesión con `ant auth login` (la CLI de Anthropic, con una cuenta de la Claude Console; no hace falta crear ninguna clave) o poner una API key de la Console en `ANTHROPIC_API_KEY` dentro de `.env`.

Después, de menos a más:

```bash
python main.py --dry-run     # solo lista las noticias candidatas (gratis)
python main.py --no-audio    # escribe el guion y lo muestra (usa Claude)
python main.py               # episodio completo → site/episodes/AAAA-MM-DD.mp3
```

Si el guion te gusta pero quieres repetir solo el audio: `python main.py --script work/AAAA-MM-DD/script.json --force`.
Para ver la web en local: `python -m http.server -d site 8000` y abre http://localhost:8000.

## 3. Publícalo con GitHub Actions

1. Crea un repositorio en GitHub (por ejemplo `podcast-ia`) y sube esta carpeta:
   ```bash
   git init -b main && git add -A && git commit -m "Podcast La prevIA del Daily"
   git remote add origin https://github.com/TU_USUARIO/podcast-ia.git
   git push -u origin main
   ```
   GitHub Pages es gratis en repositorios **públicos**; en privados necesita un plan de pago. Las claves nunca se suben: van como *secrets*.
2. En *Settings → Secrets and variables → Actions*:
   - **Secrets**: `ANTHROPIC_API_KEY` (una API key de la Claude Console) y `GEMINI_API_KEY`. Solo si usas Azure: `AZURE_SPEECH_KEY`.
   - **Variables** opcionales: `PODCAST_TITLE`, `HOST_1_NAME`, `HOST_2_NAME`, `GEMINI_VOICE_HOST_1`, `GEMINI_VOICE_HOST_2`, `GEMINI_TTS_MODEL`, `TTS_PROVIDER`, `PODCAST_EMAIL`, `PODCAST_BASE_URL`.
3. En *Actions → Episodio diario → Run workflow*, lanza el primer episodio a mano. Creará la rama `gh-pages`.
4. En *Settings → Pages*, elige *Deploy from a branch* → `gh-pages` / `(root)`.

A partir de ahí se publica solo de lunes a viernes, de madrugada. Hay tres intentos, a las 01:17, 03:17 y 05:17 hora de Madrid (una hora más tarde en verano), porque GitHub a veces retrasa las ejecuciones programadas. El primero que arranca crea el episodio y los demás no lo repiten. Tu feed queda en:

```
https://TU_USUARIO.github.io/podcast-ia/feed.xml
```

## 4. Escúchalo

- **Apple Podcasts** (iPhone/Mac): *Biblioteca → ··· → Seguir un programa por URL* y pega el feed.
- **Pocket Casts / Overcast**: añadir podcast por URL.
- **Spotify**: da de alta el feed en [Spotify for Creators](https://creators.spotify.com) (necesitarás `PODCAST_EMAIL` y una portada).
- O directamente en la web: `https://TU_USUARIO.github.io/podcast-ia/`.

**Portada:** los directorios piden una imagen cuadrada de 1400 a 3000 px. Guárdala como `assets/cover.jpg` (o `.png`) y se añadirá sola al feed.

## Alternativa: ejecutarlo en tu Mac en lugar de GitHub

`scheduling/com.iaaldia.podcast.plist` lo lanza de lunes a viernes a las 07:00 con launchd (el Mac tiene que estar encendido). Genera los episodios en `site/`, pero no los publica en internet.

```bash
sed "s|RUTA_DEL_PROYECTO|$PWD|" scheduling/com.iaaldia.podcast.plist > ~/Library/LaunchAgents/com.iaaldia.podcast.plist
launchctl load ~/Library/LaunchAgents/com.iaaldia.podcast.plist
```

Para desactivarlo: `launchctl unload ~/Library/LaunchAgents/com.iaaldia.podcast.plist`. Los registros quedan en `logs/`.

## Personalizar

Todo está en `config.py`:

- **Presentadores**: nombres (`HOST_1_NAME`, `HOST_2_NAME`) y personalidad (campo `role`).
- **Duración**: `TARGET_WORDS` (900 palabras ≈ 5 min con Gemini) y `MAX_STORIES`.
- **Fuentes**: añade o quita feeds RSS en `FEEDS`.
- **Estilo del guion**: las instrucciones a Claude están en `_system_prompt()` de `podcast/script.py`.
- **Calidad/coste del guion**: `PODCAST_CLAUDE_EFFORT` (`low`, `medium` por defecto, `high`…).
- **Voces**: `GEMINI_VOICE_HOST_1`, `GEMINI_VOICE_HOST_2`, `GEMINI_TTS_MODEL` y `TTS_PROVIDER` (ver el apartado 1).

## Costes aproximados por episodio

- **Claude**: unos 8.000 tokens de entrada y 2.000–5.000 de salida → del orden de 0,10 $ (≈ 3 $/mes).
- **Voces (Gemini)**: gratis en el plan gratuito; con facturación, unos 0,07 $ por episodio (0,14 $ desde 2027).
- **GitHub Actions y Pages**: gratis en repositorios públicos.

## Notas

- Si los filtros de seguridad de Claude declinaran la petición, la API la reintenta automáticamente con un modelo alternativo (*server-side fallbacks*, activado en `podcast/script.py`).
- Si un día falla algo (una API caída, sin crédito…), el workflow aparece en rojo en *Actions* y GitHub te avisa por correo. Volver a lanzarlo no duplica episodios. En local, además, se reutilizan las frases de audio ya generadas, así que no se pagan dos veces.
- GitHub desactiva los workflows programados de repositorios públicos sin actividad durante 60 días; si ocurre, te avisa y basta con reactivarlo en *Actions*.
- El contenido lo genera una IA a partir de los titulares y resúmenes de las fuentes: escucha los primeros episodios con espíritu crítico y ajusta el prompt a tu gusto.
