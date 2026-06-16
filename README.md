# rol_hackaton_v1 — Master de rol conversacional (IA)

Una IA dirige una partida de rol de horror *techy* (hackers, cripto, conspiraciones,
horror cósmico) con la que juegas. Inspirado en **La Llamada de Cthulhu**: usa sus
mecánicas, reglas y lore, pero para historias actuales. El Master genera historias
profundas "en capas", lleva tu ficha, resuelve acciones con tiradas reales y narra
mientras todo queda en un log.

Reutiliza la tecnología de [`installation_v2`](https://github.com/pepeelmudu/installation_v2)
(cara 3D, FastAPI + WebSocket, ElevenLabs, Deepgram) y sustituye el cerebro por **Claude**.

## Arquitectura

- **Cerebro:** Claude — Opus 4.8 genera la historia; Sonnet 4.6 lleva los turnos (streaming + **tool use**).
- **Tiradas y estado:** deterministas en código (`app/game/`). Claude llama a herramientas
  (`tirar_habilidad`, `modificar_cordura`, …); nunca inventa PV/Cordura/resultados.
- **Conocimiento:** RAG sobre tus PDFs (`app/rag/`) + resumen de reglas en el prompt.
- **Frontend:** UI de partida en `face/index.html` (log editable, ficha, tiradas, voz).

```
app/
  config.py  ws_server.py  main.py
  llm/   claude_client.py · prompts.py · tools.py
  game/  dice.py · character.py · skills.py · state.py · persistence.py
  rag/   ingest.py · retriever.py
  tts_client.py · stt_client.py        # reutilizados de installation_v2
face/    index.html (juego) · cara3d.html (avatar 3D) · *.js
books/   ← tus PDFs (gitignored, uso local)
tests/   pytest
```

## Puesta en marcha

```bash
python3 -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
cp .env.example .env          # rellena ANTHROPIC_API_KEY (y ELEVENLABS_API_KEY si usas voz)
python -m app.main            # abre http://localhost:8000
```

## Indexar los libros (RAG)

El RAG es **opcional** (arrastra `torch`, pesa mucho). Instálalo aparte:

```bash
pip install -r requirements-rag.txt
```

Mete los PDFs (manual, campañas, bestiario…) en `books/` y ejecuta:

```bash
python -m app.rag.ingest          # detecta PDFs escaneados y les aplica OCR
python -m app.rag.ingest --reset  # reindexa desde cero
```

**PDFs escaneados (solo imágenes):** se detectan automáticamente y se leen con OCR.
Requiere Tesseract con español instalado en el sistema:

```bash
brew install tesseract tesseract-lang
```

> El OCR es más lento y la calidad depende del escaneo (tablas/stats salen regular).
> Si puedes, usa el Manual Básico en PDF *con texto* para un RAG más limpio.

## Despliegue (web)

Es un servidor persistente con WebSockets → **no usar Vercel** (serverless). Usa un
servicio web en contenedor: **Render** (incluye `render.yaml` + `Dockerfile`), Railway o Fly.io.

En Render: New → Web Service → conecta el repo → detecta el `Dockerfile`/`render.yaml`.
Pon las claves como variables de entorno (secretas) en el panel:
`ANTHROPIC_API_KEY`, `ELEVENLABS_API_KEY`, `DEEPGRAM_API_KEY`. El RAG queda desactivado
en el deploy (se degrada solo); reactívalo en una instancia con RAM suficiente.

> Nota: el plan gratis duerme tras inactividad y el disco es efímero (las partidas
> guardadas se pierden al reiniciar). Para persistencia real, monta un disco o usa BD.

## Tests

```bash
pytest          # mecánicas: dados, personaje, estado, tool-use
```

## Notas

- Los modelos Opus 4.8 / Sonnet 4.6 **no aceptan `temperature`/`top_p`** (devuelven 400);
  el Master se guía por prompt.
- Las **notas del director** (capas ocultas, giros) nunca viajan al frontend (`to_player_dict`).
- La voz-out usa **ElevenLabs** (audio PCM por WebSocket; voz en `ELEVENLABS_VOICE_ID`).
  Si falta la clave, cae a la síntesis del navegador. Integrar la cara 3D (`face/cara3d.html`)
  como avatar con visemes es la siguiente mejora.
- Los PDFs con copyright se usan **solo localmente**; no se suben al repo.
