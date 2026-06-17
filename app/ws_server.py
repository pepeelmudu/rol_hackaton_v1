"""Servidor FastAPI: ciclo de partida (REST) + turnos (WebSocket).

Flujo:
  POST /api/session                  → crea partida con una temática
  POST /api/session/{id}/historia    → genera la historia profunda (Opus)
  POST /api/session/{id}/empezar     → crea personaje, narra la intro, a jugar
  WS   /game?session={id}            → turnos: acción del jugador → Master
  PATCH/DELETE /api/session/{id}/log/{msg} → editar/borrar entradas del log
  GET  /api/session/{id}/export      → descargar la transcripción

La voz (ElevenLabs) y la voz-in (Deepgram) son opcionales y degradan con
elegancia si faltan las claves.
"""
from __future__ import annotations
import asyncio
import json
import os
import threading
import time
from concurrent.futures import ThreadPoolExecutor

from fastapi import FastAPI, WebSocket, WebSocketDisconnect
from fastapi.responses import JSONResponse, PlainTextResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel

from app.config import SERVER_PORT, require_key, ELEVENLABS_VOICE_ID
from app.game.state import Sesion, EstadoPartida
from app.game.character import Personaje
from app.game import persistence
from app.llm.claude_client import ClaudeMaster, MasterSobrecargado
from app.llm import tools as game_tools
from app.rag import retriever
from app.tts_client import TTSClient

app = FastAPI()
_executor = ThreadPoolExecutor(max_workers=4)

# Sesiones en memoria (espejo de la persistencia en disco).
_sesiones: dict[str, Sesion] = {}
_master: ClaudeMaster | None = None


def _get_master() -> ClaudeMaster:
    global _master
    if _master is None:
        _master = ClaudeMaster()  # valida ANTHROPIC_API_KEY
    return _master


def _cargar(session_id: str) -> Sesion | None:
    if session_id in _sesiones:
        return _sesiones[session_id]
    s = persistence.cargar(session_id)
    if s:
        _sesiones[s.id] = s
    return s


def _persistir(s: Sesion) -> None:
    _sesiones[s.id] = s
    persistence.guardar(s)


# ── modelos de petición ──────────────────────────────────────────────────────
class CrearSesion(BaseModel):
    tema: str
    modo: str = "campana"   # "campana" | "oneshot"
    idioma: str = "en"      # "en" | "es"


class EditarLog(BaseModel):
    texto: str


class EditarPersonaje(BaseModel):
    nombre: str | None = None
    sexo: str | None = None
    ocupacion: str | None = None


# ── REST: ciclo de partida ─────────────────────────────────────────────────--
@app.get("/health")
async def health():
    return {"ok": True}


@app.get("/api/sessions")
async def listar():
    return {"items": persistence.listar()}


@app.post("/api/session")
async def crear(body: CrearSesion):
    modo = body.modo if body.modo in ("campana", "oneshot") else "campana"
    idioma = body.idioma if body.idioma in ("en", "es") else "en"
    s = Sesion(tema=body.tema.strip(), modo=modo, idioma=idioma)
    _persistir(s)
    return s.to_player_dict()


@app.get("/api/session/{sid}")
async def obtener(sid: str):
    s = _cargar(sid)
    if not s:
        return JSONResponse({"error": "no existe"}, status_code=404)
    return s.to_player_dict()


@app.delete("/api/session/{sid}")
async def borrar_sesion(sid: str):
    _sesiones.pop(sid, None)
    return {"ok": persistence.borrar(sid)}


@app.post("/api/session/{sid}/historia")
async def generar_historia(sid: str):
    s = _cargar(sid)
    if not s:
        return JSONResponse({"error": "no existe"}, status_code=404)
    loop = asyncio.get_running_loop()
    contexto = await loop.run_in_executor(_executor, retriever.recuperar, s.tema)

    def _gen():
        return _get_master().generar_historia(s.tema, contexto, modo=s.modo, idioma=s.idioma)

    try:
        historia = await loop.run_in_executor(_executor, _gen)
    except MasterSobrecargado as e:
        return JSONResponse({"error": str(e)}, status_code=503)
    except Exception as e:
        print(f"[HISTORIA] error generando: {e!r}", flush=True)
        return JSONResponse({"error": "No se pudo generar la historia. Inténtalo de nuevo."},
                            status_code=502)
    # Separa vista del jugador y notas ocultas del director.
    s.notas_director = historia
    s.historia_publica = {
        "titulo": historia.get("titulo", ""),
        "premisa": historia.get("premisa", ""),
        "intro_jugador": historia.get("intro_jugador", ""),
        "ambientacion": historia.get("ambientacion", ""),
    }
    # Inicializa el mundo vivo: facciones y relojes de progreso.
    s.facciones = [{"nombre": f.get("nombre", ""), "objetivo": f.get("objetivo", ""), "estado": "al acecho"}
                   for f in historia.get("facciones", [])]
    s.relojes = {r.get("nombre", f"reloj_{i}"): {"actual": 0, "max": int(r.get("max", 6)),
                                                  "faccion": r.get("faccion", ""),
                                                  "consecuencia": r.get("consecuencia", "")}
                 for i, r in enumerate(historia.get("relojes_iniciales", []))}
    s.estado = EstadoPartida.HISTORIA_GENERADA
    _persistir(s)
    return s.to_player_dict()


@app.post("/api/session/{sid}/personaje/generar")
async def generar_personaje(sid: str):
    """Crea un personaje: atributos tirados al azar + chispa (nombre, sexo,
    historia, contexto) generada por Claude acorde a la ambientación."""
    s = _cargar(sid)
    if not s:
        return JSONResponse({"error": "no existe"}, status_code=404)
    p = Personaje.generar()
    loop = asyncio.get_running_loop()
    amb = s.historia_publica.get("ambientacion", "")

    def _flavor():
        try:
            return _get_master().generar_personaje(s.tema, amb, idioma=s.idioma)
        except Exception as e:
            print(f"[PERSONAJE] flavor falló: {e!r}", flush=True)
            return {}

    flavor = await loop.run_in_executor(_executor, _flavor)
    p.nombre = flavor.get("nombre") or "Investigador/a"
    p.sexo = flavor.get("sexo", "")
    p.ocupacion = flavor.get("ocupacion", "")
    p.trasfondo = flavor.get("trasfondo", "")
    p.concepto = flavor.get("concepto", "")
    s.personaje = p
    _persistir(s)
    return p.to_dict()


@app.patch("/api/session/{sid}/personaje")
async def editar_personaje(sid: str, body: EditarPersonaje):
    s = _cargar(sid)
    if not s or not s.personaje:
        return JSONResponse({"error": "no existe"}, status_code=404)
    for campo in ("nombre", "sexo", "ocupacion"):
        val = getattr(body, campo)
        if val is not None:
            setattr(s.personaje, campo, val)
    _persistir(s)
    return s.personaje.to_dict()


@app.post("/api/session/{sid}/empezar")
async def empezar(sid: str):
    s = _cargar(sid)
    if not s:
        return JSONResponse({"error": "no existe"}, status_code=404)
    if not s.personaje:
        s.personaje = Personaje.generar(nombre="Investigador/a")
    intro = s.historia_publica.get("intro_jugador", "Comienza la partida.")
    s.add_log("master", intro, ts=time.time())
    s.estado = EstadoPartida.JUGANDO
    _persistir(s)
    return s.to_player_dict()


@app.patch("/api/session/{sid}/log/{msg_id}")
async def editar_log(sid: str, msg_id: str, body: EditarLog):
    s = _cargar(sid)
    if not s:
        return JSONResponse({"error": "no existe"}, status_code=404)
    ok = s.editar_log(msg_id, body.texto)
    _persistir(s)
    return {"ok": ok}


@app.delete("/api/session/{sid}/log/{msg_id}")
async def borrar_log(sid: str, msg_id: str):
    s = _cargar(sid)
    if not s:
        return JSONResponse({"error": "no existe"}, status_code=404)
    ok = s.borrar_log(msg_id)
    _persistir(s)
    return {"ok": ok}


@app.get("/api/session/{sid}/export")
async def exportar(sid: str):
    s = _cargar(sid)
    if not s:
        return JSONResponse({"error": "no existe"}, status_code=404)
    lineas = [f"# {s.historia_publica.get('titulo', s.tema)}", ""]
    etiqueta = {"master": "MASTER", "jugador": "TÚ", "sistema": "—", "tirada": "🎲"}
    for e in s.log:
        lineas.append(f"**{etiqueta.get(e.rol, e.rol)}:** {e.texto}")
    return PlainTextResponse("\n\n".join(lineas), media_type="text/markdown")


def _crear_tts(ws: WebSocket, loop) -> TTSClient | None:
    """Crea un TTSClient ElevenLabs ligado a esta conexión. Devuelve None si no
    hay clave o falla (el juego sigue en texto)."""
    import os
    if not os.getenv("ELEVENLABS_API_KEY"):
        return None

    async def on_audio_chunk(b: bytes):
        try:
            await ws.send_bytes(b)
        except Exception:
            pass

    async def on_amplitude(v: float):
        try:
            await ws.send_json({"type": "amp", "value": round(v, 3)})
        except Exception:
            pass

    async def on_speaking(v: bool):
        try:
            await ws.send_json({"type": "speaking", "value": v})
        except Exception:
            pass

    async def on_viseme(events):
        return  # la UI de juego no usa visemes (la cara 3D sí, en el futuro)

    try:
        return TTSClient(
            api_key=os.getenv("ELEVENLABS_API_KEY"),
            voice_id=ELEVENLABS_VOICE_ID,
            on_amplitude=on_amplitude,
            on_speaking=on_speaking,
            on_viseme_schedule=on_viseme,
            on_audio_chunk=on_audio_chunk,
            loop=loop,
            has_audience=lambda: True,
        )
    except Exception as e:
        print(f"[TTS] no disponible: {e!r}", flush=True)
        return None


# ── WebSocket: turnos de juego ─────────────────────────────────────────────--
@app.websocket("/game")
async def game(ws: WebSocket):
    await ws.accept()
    sid = ws.query_params.get("session", "")
    s = _cargar(sid)
    if not s:
        await ws.send_json({"type": "error", "value": "sesión no encontrada"})
        await ws.close()
        return

    loop = asyncio.get_running_loop()
    tts = _crear_tts(ws, loop)
    if tts:
        tts.set_mood("narrador")  # voz del Master: estable y un poco más rápida
    await ws.send_json({"type": "voice", "enabled": tts is not None})

    estado = {"task": None, "cancel": None}

    async def cortar():
        """Barge-in: cancela el turno en curso, calla la voz y vacía el audio del navegador."""
        if estado["cancel"] is not None:
            estado["cancel"].set()
        if tts:
            tts.stop()
        try:
            await ws.send_json({"type": "stop_audio"})
        except Exception:
            pass
        t = estado["task"]
        if t and not t.done():
            try:
                await t
            except Exception:
                pass
        estado["task"] = None
        estado["cancel"] = None

    try:
        while True:
            data = await ws.receive_json()
            tipo = data.get("type")
            texto_in = (data.get("texto") or "").strip()

            if tipo == "interrumpir":
                await cortar()
                continue

            if tipo == "callar":              # parar SOLO la voz (sin cancelar el turno)
                if tts:
                    tts.stop()
                await _safe_send(ws, {"type": "voz_parada"})
                continue

            # Narrar un texto fijo con voz (p.ej. la intro al entrar a jugar).
            if tipo == "narrar" and texto_in:
                if tts:
                    await loop.run_in_executor(_executor, _narrar, tts, texto_in)
                continue

            if tipo != "accion" or not texto_in:
                continue

            await cortar()   # una nueva acción interrumpe lo que esté en curso
            s.add_log("jugador", texto_in, ts=time.time())
            _persistir(s)
            cancel = threading.Event()
            estado["cancel"] = cancel
            estado["task"] = asyncio.create_task(
                _procesar_turno(ws, s, texto_in, loop, tts, cancel))
    except (WebSocketDisconnect, Exception) as e:
        if not isinstance(e, WebSocketDisconnect):
            print(f"[GAME] error: {e!r}", flush=True)
    finally:
        if estado["cancel"] is not None:
            estado["cancel"].set()
        if tts:
            tts.close()


async def _procesar_turno(ws: WebSocket, s: Sesion, accion: str, loop, tts, cancel: threading.Event):
    contexto = await loop.run_in_executor(_executor, retriever.recuperar, accion)

    # 🎬 DIRECTOR (rápido) prepara el beat antes de narrar.
    beat = None
    if not cancel.is_set():
        await _safe_send(ws, {"type": "agente", "quien": "director", "estado": "pensando"})
        try:
            beat = await loop.run_in_executor(_executor, _get_master().direccion_beat, s, accion)
        except Exception as e:
            print(f"[GAME] director error: {e!r}", flush=True)
        if beat:
            s.beat_actual = beat
            await _safe_send(ws, {"type": "agente", "quien": "director", "estado": "listo", "detalle": beat})
    if cancel.is_set():
        return

    # ✍️ NARRADOR (Sonnet, streaming + tool use), guiado por el beat.
    await _safe_send(ws, {"type": "agente", "quien": "narrador", "estado": "narrando"})

    def on_token(tok: str):
        if cancel.is_set():
            return
        asyncio.run_coroutine_threadsafe(ws.send_json({"type": "token", "value": tok}), loop)
        if tts:
            tts.feed(tok)

    def on_tool(nombre: str, entrada: dict, resultado: dict):
        if cancel.is_set():
            return
        asyncio.run_coroutine_threadsafe(
            ws.send_json({"type": "tool", "nombre": nombre, "entrada": entrada, "resultado": resultado}), loop)
        if nombre == "tirar_habilidad":
            s.add_log("tirada", f"{entrada.get('habilidad')}: {resultado.get('descripcion','')}", ts=time.time())

    def _run():
        return _get_master().turno(s, accion, contexto, beat=beat, on_token=on_token,
                                   on_tool=on_tool, should_cancel=cancel.is_set)

    try:
        texto = await loop.run_in_executor(_executor, _run)
    except Exception as e:
        print(f"[GAME] turno error: {e!r}", flush=True)
        return

    if texto:                       # guarda lo narrado (también si se cortó a medias)
        s.add_log("master", texto, ts=time.time())
        _persistir(s)
    if cancel.is_set():
        return
    if tts:
        tts.flush()
    await _safe_send(ws, {"type": "fin_turno", "texto": texto, "relojes": s.relojes,
                          "personaje": s.personaje.to_dict() if s.personaje else None})

    # ☠️ ESTADOS FINALES (permadeath / final de la historia).
    p = s.personaje
    fin = None
    if s.estado == EstadoPartida.TERMINADA:                       # el Narrador concluyó
        fin = {"causa": "final", "texto": s.desenlace or texto}
    elif p and not p.vivo:
        fin = {"causa": "muerte", "texto": "Tu investigador ha muerto. Fin de la partida."}
    elif p and p.loco:
        fin = {"causa": "locura", "texto": "Tu investigador ha perdido la cordura para siempre."}
    if fin:
        s.estado = EstadoPartida.TERMINADA
        _persistir(s)
        await _safe_send(ws, {"type": "game_over", **fin})
        return                                                    # sin mundo vivo ni resumen tras el final

    # 🌐 MUNDO VIVO en segundo plano (no bloquea la voz ni el siguiente turno).
    if s.relojes or s.facciones:
        asyncio.create_task(_simular_mundo(ws, s, loop))
    # 🧠 Memoria continua (campaña): resume cada 5 turnos del Master.
    if s.modo == "campana" and sum(1 for e in s.log if e.rol == "master") % 5 == 0:
        asyncio.create_task(_resumir(s, loop))


async def _resumir(s: Sesion, loop):
    try:
        resumen = await loop.run_in_executor(_executor, _get_master().resumir_sesion, s)
        if resumen:
            s.resumen_sesion = resumen
            _persistir(s)
    except Exception as e:
        print(f"[GAME] resumen error: {e!r}", flush=True)


async def _simular_mundo(ws: WebSocket, s: Sesion, loop):
    await _safe_send(ws, {"type": "agente", "quien": "mundo", "estado": "simulando"})
    try:
        cambios = await loop.run_in_executor(_executor, _get_master().simular_mundo, s)
    except Exception as e:
        print(f"[GAME] mundo error: {e!r}", flush=True)
        return
    avanzados = []
    for r in cambios.get("relojes", []):
        nombre = r.get("nombre")
        if not nombre:
            continue
        rel = s.relojes.setdefault(nombre, {"actual": 0, "max": 6, "faccion": ""})
        if rel.get("completo"):          # un reloj ya disparado no vuelve a avanzar
            continue
        tope = int(rel.get("max", 6))
        rel["actual"] = max(0, min(tope, int(rel.get("actual", 0)) + int(r.get("delta", 0))))
        game_tools._comprobar_reloj_completo(s, nombre, rel, tope)   # consecuencia si se completa
        avanzados.append({"nombre": nombre, "actual": rel["actual"], "max": tope, "motivo": r.get("motivo", "")})
    nuevos = [e for e in cambios.get("eventos", []) if e]
    s.eventos_mundo = (s.eventos_mundo + nuevos)[-8:]
    for f in cambios.get("facciones", []):
        for ff in s.facciones:
            if ff.get("nombre") == f.get("nombre"):
                ff["estado"] = f.get("estado", ff.get("estado"))
    _persistir(s)
    await _safe_send(ws, {"type": "mundo", "relojes_avanzados": avanzados, "eventos": nuevos})
    await _safe_send(ws, {"type": "relojes", "relojes": s.relojes})


async def _safe_send(ws: WebSocket, payload: dict):
    try:
        await ws.send_json(payload)
    except Exception:
        pass


def _narrar(tts: TTSClient, texto: str) -> None:
    for trozo in _frases(texto):
        tts.feed(trozo)
    tts.flush()


def _frases(texto: str):
    """Trocea en frases para que el TTS las sintetice con buen ritmo."""
    import re
    partes = re.split(r'(?<=[.!?…])\s+', texto.strip())
    return [p + " " for p in partes if p]


# ── frontend estático ──────────────────────────────────────────────────────--
_FACE_DIR = os.path.join(os.path.dirname(os.path.dirname(__file__)), "face")
app.mount("/", StaticFiles(directory=_FACE_DIR, html=True), name="frontend")
