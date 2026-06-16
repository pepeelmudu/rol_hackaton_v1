# Plan: rol_hackaton_v1 — Master de rol conversacional (IA)

## Context

Queremos un **agente conversacional que haga de Director de Juego (Master) de rol**, con el que el
usuario juega partidas. Está inspirado en *La Llamada de Cthulhu* (CoC): usaremos sus **mecánicas,
reglas y parte del lore** como base, pero para generar historias más actuales y "techy" (hackers,
criptomonedas, conspiraciones digitales). El Master debe generar historias con mucha profundidad
("tipo cebolla", varias capas reveladas progresivamente), llevar la ficha del personaje, resolver
acciones con tiradas randomizadas (emulando los dados de CoC) y narrar por voz mientras todo queda
registrado en un log.

Partimos de la tecnología del proyecto `installation_v2` (de pepeelmudu), que ya funciona: una "cara"
3D que habla, backend FastAPI+WebSocket, STT (Deepgram), TTS (ElevenLabs) y LLM en streaming. Lo
reutilizamos y lo reorientamos de "instalación artística" a "mesa de rol".

### Decisiones tomadas con el usuario
- **Cerebro (LLM):** Claude (Anthropic). Opus 4.8 para generación pesada de la historia; Sonnet 4.6
  para los turnos en partida.
- **Conocimiento:** RAG sobre los PDFs (reglas, bestiario, campañas, lore) **+ resumen curado** de
  mecánicas clave siempre presente en el system prompt. NO fine-tuning.
- **Interacción:** texto in por defecto, con **toggle para activar voz in** (Deepgram) para pruebas;
  voz out (la cara habla con ElevenLabs); log con **edición/borrado de entradas** mal capturadas.
- **Idioma:** español por defecto (selector de idioma queda como mejora futura).
- **Alcance v1:** MVP enfocado — Master IA + 1 jugador (el usuario). Jugadores-agente con
  personalidades = futuro.
- **Dados y estado vía TOOL USE:** Claude llama a herramientas de nuestro código (`tirar_habilidad`,
  `modificar_cordura`, `actualizar_ficha`, `revelar_pista`…). El azar lo genera `dice.py` (real y
  determinista) y el **estado vive en el código como fuente de verdad** — el modelo no inventa
  PV/Cordura/ficha. Claude decide *cuándo* hace falta tirar; el código resuelve el *cómo*.

### Mejoras incorporadas tras el repaso (skill brainstorming)
- **Prompt caching de Anthropic** para el bloque estático (resumen de reglas + "biblia" de la
  historia): baja coste y latencia por turno.
- **Resumen continuo de la sesión** ("lo que ha pasado hasta ahora") para no reventar el contexto en
  partidas largas; se regenera cada N turnos.
- **Separación estricta player-view / keeper-notes:** las capas ocultas de la historia NUNCA viajan
  al frontend (canal/estructura separada) para evitar filtrar spoilers.
- **Parsing robusto de PDFs** (PyMuPDF) con troceo cuidadoso de tablas/columnas/bloques de stats —
  es el punto técnico más frágil del RAG.

## Tecnología reutilizada de installation_v2 (mapa)

| installation_v2 | En rol_hackaton_v1 |
|---|---|
| `main.py` (bootstrap async, ThreadPoolExecutor) | Bootstrap adaptado (sin loops "proactive/glitch/credit") |
| `ws_server.py` (FastAPI, `/audio`, `/ws`, broadcast) | Base del servidor; añadir eventos de partida |
| `llm_client.py` (Groq streaming, history, system prompt) | **Reemplazar por `llm_client.py` con Anthropic SDK** |
| `tts_client.py` (ElevenLabs, mood, visemes) | Reutilizar tal cual para la voz del Master |
| `stt_client.py` (Deepgram) | Reutilizar, pero **opcional** (toggle voz in) |
| `mood_machine.py` (personalidades, prompts, expresiones) | Base para **personas** (Master; jugadores futuros) |
| `face/` (Three.js, visemes, glitch/matrix, scanlines) | Reutilizar la cara como avatar del Master; añadir UI de partida |
| `config.py`, `.env.example`, `Dockerfile`, `render.yaml` | Reutilizar y ampliar (claves Anthropic/Voyage) |

La estética glitch/matrix encaja perfecto con la temática hacker/cripto.

## Arquitectura propuesta

```
rol_hackaton_v1/
├── app/
│   ├── main.py                # bootstrap servidor + wiring
│   ├── config.py              # env vars + constantes
│   ├── ws_server.py           # FastAPI + WebSocket + endpoints REST de partida
│   ├── llm/
│   │   ├── claude_client.py   # Anthropic SDK: stream() turnos (Sonnet) + generate() historia (Opus)
│   │   └── prompts.py         # system prompts: Master, generador de historia, resumen de reglas
│   ├── tts_client.py          # ElevenLabs (de installation_v2)
│   ├── stt_client.py          # Deepgram (opcional)
│   ├── game/
│   │   ├── state.py           # modelo de Session (historia, capas ocultas, personaje, log)
│   │   ├── character.py       # atributos tipo CoC + skills reskineadas (hacking, etc.)
│   │   ├── dice.py            # tiradas d100, niveles de éxito (normal/difícil/extremo/crítico/pifia)
│   │   ├── story.py           # generación "cebolla": outline + capas + NPCs + pistas + giros
│   │   └── persistence.py     # guardar/cargar sesiones (SQLite o JSON)
│   └── rag/
│       ├── ingest.py          # PDFs -> chunks -> embeddings -> vector store
│       ├── retriever.py       # recupera fragmentos relevantes por turno/tema
│       └── store/             # índice vectorial (Chroma) — gitignored
├── books/                     # PDFs del usuario (gitignored, no se sube por copyright)
├── face/                      # frontend (de installation_v2) + nueva UI de partida
├── tests/
├── requirements.txt
├── .env.example
├── Dockerfile, render.yaml
└── README.md
```

## Componentes clave

### 1. LLM — `app/llm/claude_client.py`
- Anthropic Python SDK. Dos rutas:
  - `stream_turn(...)` con **Sonnet 4.6**: respuesta del Master turno a turno (streaming a TTS+log),
    con **tool use** habilitado (dados/estado) y **prompt caching** del bloque estático.
  - `generate_story(...)` con **Opus 4.8**: generación profunda de la historia (no streaming, JSON
    estructurado). Se le da "tiempo suficiente" (max_tokens alto, prompt que exige varias capas).
- Mantiene historia de conversación + inyecta: system prompt del Master + resumen de reglas +
  contexto RAG del turno + ficha de personaje + notas de la capa actual + resumen continuo de sesión.
- **Herramientas (tool use):** `tirar_habilidad(habilidad, dificultad)`, `tirar_caracteristica`,
  `modificar_cordura(delta, motivo)`, `actualizar_ficha(campo, valor)`, `revelar_pista(id)`,
  `avanzar_capa()`. Cada una ejecuta lógica determinista en `app/game/` y devuelve el resultado al
  modelo para que narre en consecuencia.
- Consultar la skill **claude-api** durante la implementación para IDs de modelo, params, tool use,
  prompt caching y SDK.

### 2. RAG — `app/rag/`
- `ingest.py`: lee PDFs de `books/`, los trocea (chunks con solape), genera embeddings y los guarda
  en **Chroma** (local, sin servicio externo). Embeddings: modelo multilingüe local
  (p.ej. `intfloat/multilingual-e5-base` vía sentence-transformers) para que funcione bien en
  español y sin coste/API; alternativa: Voyage AI.
- `retriever.py`: dado el momento de juego (acción del jugador, tema, capa actual), recupera los
  fragmentos de reglas/lore/campaña más relevantes para inyectarlos en el prompt.
- Comando CLI para (re)indexar cuando el usuario añada libros.

### 3. Mecánicas de juego — `app/game/`
- **Personaje (`character.py`):** características tipo CoC (FUE, CON, TAM, DES, APA, INT, POD, EDU) +
  derivadas (PV, PM, **Cordura/Estabilidad**, Suerte). Habilidades reskineadas a la temática techy
  (Hacking, Criptografía, Electrónica, OSINT, Ingeniería Social, Sigilo, Persuasión, etc.) además de
  las clásicas. Creación guiada por el Master tras la intro.
- **Dados (`dice.py`):** tirada percentil d100 contra el valor de habilidad → éxito normal / difícil
  (½) / extremo (⅕) / crítico (01) / pifia (96-100). Esto es la "decisión randomizada" que emula los
  dados. Mecánica de Cordura para sustos/horrores.
- **Historia (`story.py`):** el Master genera una estructura en capas y la guarda como **notas
  ocultas del DJ** (no se revelan al jugador): gancho, trama superficial, capas ocultas (2-4),
  facciones, NPCs, pistas, giros, final(es) posibles. Durante la partida se revela progresivamente.
  Se puede sembrar desde una campaña real (vía RAG) o generar original a partir del prompt de tema.
- **Estado/persistencia (`state.py`, `persistence.py`):** una `Session` con tema, historia+capas,
  ficha, y **log completo** (cada mensaje con id, rol, timestamp, audio?). Persistencia en SQLite
  (o JSON por simplicidad de hackathon). El log es **editable/borrable** por entrada.

### 4. Servidor — `app/ws_server.py`
Endpoints REST + eventos WS para el ciclo de partida:
- `POST /session` — crear partida con un prompt de temática + nº jugadores (1 por ahora).
- `POST /session/{id}/generate-story` — dispara `generate_story` (Opus), devuelve resumen/intro.
- `POST /session/{id}/start` — empieza: el Master narra la intro (voz + log) y arranca la creación
  de personaje.
- `WS /game` — turnos de juego: acción del jugador (texto o transcripción) → Master responde
  (stream a TTS + log), resuelve tiradas, actualiza estado.
- `PATCH/DELETE /session/{id}/log/{msgId}` — editar/borrar entradas del log.
- `GET /session/{id}/export` — descargar el log/transcripción.
- Mantiene `/audio` (voz in opcional) y broadcast de eventos (visemes, estado, tiradas).

### 5. Frontend — `face/`
Reutiliza la cara 3D + scanlines/glitch (encaja con lo hacker). Nuevas vistas:
- **Pantalla de inicio:** botón "Nueva partida", input de **temática (prompt)**, (selector de nº de
  jugadores, fijo a 1), botón **"Generar historia"**.
- **Historia generada:** muestra resumen; botón **"Empezar partida"**.
- **En partida:** la cara del Master habla la intro; **panel de log** scrollable con scroll-up para
  ver lo anterior, edición/borrado de entradas, y botón de **descargar**; **ficha de personaje**
  visible (atributos + habilidades + Cordura/PV); **toggle de voz in**; visualización de **tiradas**
  (animación de dado + resultado y nivel de éxito).
- Quitar el gate de password "666" o dejarlo opcional.

## Orden de implementación (hackathon)

1. **Scaffold + repo:** crear estructura, copiar de installation_v2 lo reutilizable (face, tts, stt,
   ws base), `requirements.txt`, `.env.example`, `git init` + repo GitHub `rol_hackaton_v1`.
2. **LLM Claude:** `claude_client.py` + `prompts.py` (Master en español). Smoke test de stream.
3. **Mecánicas core:** `character.py`, `dice.py`, `state.py` + tests unitarios (TDD en dados y éxito).
4. **Generación de historia:** `story.py` (Opus, salida estructurada en capas) + endpoint.
5. **RAG:** `ingest.py`/`retriever.py` con Chroma; indexar los PDFs del usuario; conectar al prompt.
6. **Ciclo de partida en WS:** crear sesión → generar → empezar → turnos → tiradas → log.
7. **Frontend:** pantallas de inicio/historia/partida, panel de log editable, ficha, toggle voz,
   animación de tiradas; integrar voz out (y voz in opcional).
8. **Persistencia + export** del log/sesión.
9. **Pulido + deploy** (Docker/Render), README.

## Verificación
- Tests unitarios de `dice.py` (distribución de niveles de éxito) y `character.py` (creación válida).
- Smoke test del `claude_client` (stream y generate) con una clave real.
- Test de RAG: query de una regla conocida devuelve el fragmento correcto del PDF.
- E2E manual: arrancar servidor (`uvicorn`), abrir la face, crear partida con un tema (p.ej.
  "hackers que destapan una cripto-secta"), generar historia, empezar, crear personaje, jugar varios
  turnos, provocar una tirada, editar una entrada del log y exportarlo.

## Pendiente del usuario (setup)
- Colocar los **PDFs** (reglas + campañas) en `books/` para indexar.
- Claves API: `ANTHROPIC_API_KEY`, `ELEVENLABS_API_KEY`, (opcional) `DEEPGRAM_API_KEY`,
  (opcional) `VOYAGE_API_KEY` si se usan embeddings Voyage en vez del modelo local.
- Nota legal: los PDFs con copyright se usan solo localmente para uso personal; no se suben al repo.
