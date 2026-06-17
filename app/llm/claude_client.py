"""Cliente Claude: cerebro del Master.

- generar_historia(): Opus 4.8, salida JSON estructurada (historia en capas).
- turno(): Sonnet 4.6 en streaming con tool use (bucle agéntico), para responder
  turno a turno mandando tokens al TTS/log y resolviendo tiradas con herramientas.

Modelos: NO se pasa temperature/top_p (Opus 4.8 / Sonnet 4.6 devuelven 400).
El bloque estático del system usa prompt caching.
"""
from __future__ import annotations
from typing import Callable, TypeVar
import json
import random
import time

import anthropic

T = TypeVar("T")

# Errores transitorios de la API que merecen reintento (sobrecarga, límite de
# tasa, caídas momentáneas o 5xx). El overloaded_error (529) es el más típico.
_RETRYABLE = (
    anthropic.APIConnectionError,
    anthropic.APITimeoutError,
    anthropic.RateLimitError,
    anthropic.InternalServerError,
)
_MAX_REINTENTOS = 5
_BACKOFF_BASE = 1.5  # segundos: 1.5, 3, 6, 12, 24 (+ jitter)


class MasterSobrecargado(RuntimeError):
    """La API de Claude sigue sobrecargada tras agotar los reintentos."""


def _es_sobrecarga(e: anthropic.APIStatusError) -> bool:
    if e.status_code in (429, 500, 502, 503, 529):
        return True
    body = getattr(e, "body", None)
    if isinstance(body, dict):
        return body.get("error", {}).get("type") in ("overloaded_error", "api_error")
    return False


def _con_reintentos(fn: Callable[[], T], descripcion: str = "llamada") -> T:
    """Ejecuta fn() reintentando ante errores transitorios con backoff exponencial."""
    ultimo: Exception | None = None
    for intento in range(_MAX_REINTENTOS):
        try:
            return fn()
        except anthropic.APIStatusError as e:
            if not _es_sobrecarga(e):
                raise
            ultimo = e
        except _RETRYABLE as e:
            ultimo = e
        if intento < _MAX_REINTENTOS - 1:
            espera = _BACKOFF_BASE * (2 ** intento) + random.uniform(0, 1)
            print(f"[CLAUDE] {descripcion}: API saturada ({type(ultimo).__name__}), "
                  f"reintento {intento + 1}/{_MAX_REINTENTOS - 1} en {espera:.1f}s", flush=True)
            time.sleep(espera)
    raise MasterSobrecargado(
        f"La IA está saturada ahora mismo ({descripcion}). Inténtalo de nuevo en unos segundos."
    ) from ultimo

from app.config import (
    ANTHROPIC_MODEL_STORY, ANTHROPIC_MODEL_TURN, ANTHROPIC_MODEL_FAST,
    ANTHROPIC_EFFORT_STORY, ANTHROPIC_EFFORT_TURN,
    STORY_MAX_TOKENS, TURN_MAX_TOKENS, MAX_HISTORY_MESSAGES, require_key,
)
from app.llm import prompts, tools as game_tools
from app.game.state import Sesion


def _dir_idioma(idioma: str) -> str:
    """Directiva para que el texto de cara al jugador salga en el idioma elegido."""
    return ("Escribe SIEMPRE al jugador en ESPAÑOL." if idioma == "es"
            else "Always write everything shown to the player in ENGLISH.")


class ClaudeMaster:
    def __init__(self, api_key: str | None = None):
        self._client = anthropic.Anthropic(api_key=api_key or require_key("ANTHROPIC_API_KEY"))

    # ── generación profunda de la historia (Opus) ───────────────────────────--
    def generar_historia(self, tema: str, contexto_rag: str = "", modo: str = "campana",
                         idioma: str = "en") -> dict:
        contexto = f"\n\nMaterial de referencia (reglas/lore/campañas):\n{contexto_rag}" if contexto_rag else ""
        forma = ("Es un ONE-SHOT: una aventura autoconclusiva, resoluble en una sesión, con un "
                 "final claro y alcanzable." if modo == "oneshot" else
                 "Es una CAMPAÑA: un arco más amplio y ramificado, con varias capas y giros para "
                 "varias sesiones.")
        user = (f"Diseña una aventura con esta temática propuesta por el jugador:\n"
                f"«{tema}»\n{forma}\n{_dir_idioma(idioma)} (los campos visibles para el "
                f"jugador deben ir en ese idioma).{contexto}")
        def _call():
            with self._client.messages.stream(
                model=ANTHROPIC_MODEL_STORY,
                max_tokens=STORY_MAX_TOKENS,
                system=prompts.STORY_GEN_SYSTEM,
                thinking={"type": "adaptive"},
                output_config={"effort": ANTHROPIC_EFFORT_STORY,
                               "format": {"type": "json_schema", "schema": prompts.STORY_SCHEMA}},
                messages=[{"role": "user", "content": user}],
            ) as stream:
                return stream.get_final_message()
        msg = _con_reintentos(_call, "generar_historia")
        texto = next((b.text for b in msg.content if b.type == "text"), "{}")
        return json.loads(texto)

    # ── chispa del personaje (Sonnet, barato) ────────────────────────────────
    def generar_personaje(self, tema: str, ambientacion: str = "", idioma: str = "en") -> dict:
        amb = f"\nAmbientación: {ambientacion}" if ambientacion else ""
        user = (f"Temática de la partida: «{tema}».{amb}\nCrea un personaje que encaje. "
                f"{_dir_idioma(idioma)}")
        def _call():
            with self._client.messages.stream(
                model=ANTHROPIC_MODEL_TURN,
                max_tokens=600,
                system=prompts.CHAR_GEN_SYSTEM,
                output_config={"effort": "low",
                               "format": {"type": "json_schema", "schema": prompts.CHAR_SCHEMA}},
                messages=[{"role": "user", "content": user}],
            ) as stream:
                return stream.get_final_message()
        msg = _con_reintentos(_call, "generar_personaje")
        return json.loads(next((b.text for b in msg.content if b.type == "text"), "{}"))

    # ── agentes rápidos: Director y Mundo vivo (Haiku, salida JSON) ──────────--
    def _json_rapido(self, system: str, user: str, schema: dict, max_tokens: int) -> dict:
        msg = _con_reintentos(lambda: self._client.messages.create(
            model=ANTHROPIC_MODEL_FAST,   # Haiku 4.5: sin output_config.effort
            max_tokens=max_tokens,
            system=system,
            output_config={"format": {"type": "json_schema", "schema": schema}},
            messages=[{"role": "user", "content": user}],
        ), "json_rapido")
        import json as _json
        return _json.loads(next((b.text for b in msg.content if b.type == "text"), "{}"))

    def _estado_resumen(self, sesion: Sesion) -> str:
        """Resumen compacto del estado para los agentes rápidos (server-side)."""
        p: list[str] = []
        if sesion.resumen_sesion:
            p.append("Resumen: " + sesion.resumen_sesion)
        if sesion.relojes:
            p.append("Relojes: " + "; ".join(
                f"{n} {v.get('actual',0)}/{v.get('max','?')}" for n, v in sesion.relojes.items()))
        if sesion.facciones:
            p.append("Facciones: " + "; ".join(
                f"{f.get('nombre')} (objetivo: {f.get('objetivo','?')}; estado: {f.get('estado','—')})"
                for f in sesion.facciones))
        capas = sesion.notas_director.get("capas", [])
        if 0 <= sesion.capa_actual < len(capas):
            c = capas[sesion.capa_actual]
            p.append(f"Capa actual (secreta): {c.get('nombre')} — {c.get('secreto')}")
        ult = [e for e in sesion.log if e.rol in ("jugador", "master")][-4:]
        if ult:
            p.append("Últimos turnos:\n" + "\n".join(f"  {e.rol}: {e.texto[:160]}" for e in ult))
        return "\n".join(p) or "(inicio de la partida)"

    def direccion_beat(self, sesion: Sesion, accion: str) -> dict:
        """DIRECTOR: prepara el beat del turno (rápido, antes de narrar)."""
        user = f"Acción del jugador: «{accion}»\n\nEstado de la partida:\n{self._estado_resumen(sesion)}"
        return self._json_rapido(prompts.DIRECTOR_SYSTEM, user, prompts.BEAT_SCHEMA, 400)

    def simular_mundo(self, sesion: Sesion) -> dict:
        """MUNDO VIVO: avanza relojes/facciones entre turnos (en segundo plano)."""
        user = "Avanza el mundo un poco tras el último turno.\n\nEstado:\n" + self._estado_resumen(sesion)
        return self._json_rapido(prompts.WORLD_SIM_SYSTEM, user, prompts.WORLD_SCHEMA, 500)

    def resumir_sesion(self, sesion: Sesion) -> str:
        """Resumen continuo (memoria) para campañas largas. Haiku, barato."""
        log = [e for e in sesion.log if e.rol in ("jugador", "master")][-30:]
        texto = "\n".join(f"{e.rol}: {e.texto}" for e in log)[:6000]
        msg = _con_reintentos(lambda: self._client.messages.create(
            model=ANTHROPIC_MODEL_FAST, max_tokens=400,
            system=prompts.RESUMEN_SYSTEM,
            messages=[{"role": "user", "content": texto or "(aún no ha pasado nada)"}]), "resumir_sesion")
        return next((b.text for b in msg.content if b.type == "text"), "").strip()

    def _pnj_responde(self, sesion: Sesion, entrada: dict) -> dict:
        """Agente-PNJ (Haiku): responde en personaje con su persona, agenda y memoria."""
        nombre = entrada.get("nombre", "PNJ")
        contexto = entrada.get("contexto", "")
        pnjs = sesion.notas_director.get("pnjs", [])
        info = next((x for x in pnjs if x.get("nombre", "").lower() == nombre.lower()), None)
        rol = info.get("rol", "un personaje del entorno") if info else "un personaje del entorno"
        secreto = info.get("secreto", "tiene intereses propios") if info else "tiene intereses propios"
        system = prompts.PNJ_SYSTEM.format(nombre=nombre, rol=rol, secreto=secreto) + " " + _dir_idioma(sesion.idioma)
        mem = list(sesion.pnj_memoria.get(nombre, []))[-6:]
        messages = mem + [{"role": "user", "content": contexto}]
        msg = _con_reintentos(lambda: self._client.messages.create(
            model=ANTHROPIC_MODEL_FAST, max_tokens=220, system=system, messages=messages), "pnj_responde")
        reply = next((b.text for b in msg.content if b.type == "text"), "").strip()
        hist = sesion.pnj_memoria.setdefault(nombre, [])
        hist.extend([{"role": "user", "content": contexto}, {"role": "assistant", "content": reply}])
        sesion.pnj_memoria[nombre] = hist[-12:]
        return {"nombre": nombre, "dice": reply}

    # ── turno de juego (Sonnet) con bucle de tool use ────────────────────────--
    def turno(self, sesion: Sesion, accion_jugador: str,
              contexto_rag: str = "",
              beat: dict | None = None,
              on_token: Callable[[str], None] | None = None,
              on_tool: Callable[[str, dict, dict], None] | None = None,
              should_cancel: Callable[[], bool] | None = None,
              rng: random.Random | None = None) -> str:
        system = self._system_cacheado(sesion.idioma)
        messages = self._construir_mensajes(sesion, accion_jugador, contexto_rag, beat)

        texto_final = ""
        while True:
            if should_cancel and should_cancel():
                return texto_final
            piezas: list[str] = []

            def _stream_turno():
                # Si reintentamos, no podemos haber emitido tokens ya (duplicaría).
                if piezas:
                    raise MasterSobrecargado("stream interrumpido tras emitir tokens")
                with self._client.messages.stream(
                    model=ANTHROPIC_MODEL_TURN,
                    max_tokens=TURN_MAX_TOKENS,
                    system=system,
                    tools=game_tools.TOOLS,
                    thinking={"type": "adaptive"},   # razona sobre la acción → más improvisación
                    output_config={"effort": ANTHROPIC_EFFORT_TURN},
                    messages=messages,
                ) as stream:
                    for fragmento in stream.text_stream:
                        if should_cancel and should_cancel():
                            return None   # corta: cierra el stream al salir
                        piezas.append(fragmento)
                        if on_token:
                            on_token(fragmento)
                    return stream.get_final_message()

            msg = _con_reintentos(_stream_turno, "turno")
            if msg is None:   # cancelado durante el stream
                return "".join(piezas)

            texto_turno = "".join(piezas)
            if texto_turno:
                texto_final = texto_turno

            messages.append({"role": "assistant", "content": msg.content})

            if msg.stop_reason != "tool_use":
                break

            resultados = []
            for bloque in msg.content:
                if bloque.type != "tool_use":
                    continue
                if bloque.name == "pnj_responde":     # agente-PNJ (necesita el LLM)
                    resultado = self._pnj_responde(sesion, bloque.input)
                else:
                    resultado = game_tools.dispatch(sesion, bloque.name, bloque.input, rng)
                if on_tool:
                    on_tool(bloque.name, bloque.input, resultado)
                resultados.append({
                    "type": "tool_result",
                    "tool_use_id": bloque.id,
                    "content": json.dumps(resultado, ensure_ascii=False),
                })
            messages.append({"role": "user", "content": resultados})

        return texto_final

    # ── helpers ──────────────────────────────────────────────────────────────
    def _system_cacheado(self, idioma: str = "en") -> list[dict]:
        """Bloque estático del system con prompt caching (reglas + persona + idioma)."""
        return [{
            "type": "text",
            "text": prompts.MASTER_SYSTEM.format(resumen_reglas=prompts.RESUMEN_REGLAS)
                    + "\n\n" + _dir_idioma(idioma),
            "cache_control": {"type": "ephemeral"},
        }]

    def _construir_mensajes(self, sesion: Sesion, accion: str, contexto_rag: str,
                            beat: dict | None = None) -> list[dict]:
        """Reconstruye la conversación reciente + inyecta el estado dinámico
        (ficha, capa actual oculta, RAG, resumen, beat del Director) en el turno."""
        messages: list[dict] = []
        relevantes = [e for e in sesion.log if e.rol in ("jugador", "master")]
        for e in relevantes[-MAX_HISTORY_MESSAGES:]:
            rol = "user" if e.rol == "jugador" else "assistant"
            messages.append({"role": rol, "content": e.texto})

        contexto = self._contexto_dinamico(sesion, contexto_rag, beat)
        messages.append({"role": "user", "content": f"{contexto}\n\nACCIÓN DEL JUGADOR:\n{accion}"})
        return messages

    def _contexto_dinamico(self, sesion: Sesion, contexto_rag: str, beat: dict | None = None) -> str:
        partes: list[str] = ["[CONTEXTO PARA EL DIRECTOR — no lo cites literalmente]"]
        if beat:
            partes.append(
                f"Beat del Director → foco: {beat.get('foco','')}; tono: {beat.get('tono','')}; "
                f"tensión: {beat.get('tension','')}." +
                (f" Reacción de facción: {beat.get('reaccion_faccion')}." if beat.get('reaccion_faccion') else "") +
                (f" Pista disponible: {beat.get('pista_disponible')}." if beat.get('pista_disponible') else ""))
        if sesion.relojes:
            partes.append("Relojes: " + "; ".join(
                f"{n} {v.get('actual',0)}/{v.get('max','?')}" for n, v in sesion.relojes.items()))
        if sesion.eventos_mundo:
            partes.append("Eventos del mundo por tejer (han pasado mientras tanto): "
                          + " | ".join(sesion.eventos_mundo[-3:]))
        if sesion.resumen_sesion:
            partes.append(f"Resumen de la partida hasta ahora: {sesion.resumen_sesion}")
        if sesion.personaje:
            p = sesion.personaje
            partes.append(
                f"Ficha: {p.nombre} | PV {p.pv}/{p.pv_max} | Cordura {p.cordura}/{p.cordura_max} "
                f"| Habilidades clave: " +
                ", ".join(f"{k} {v}%" for k, v in list(p.habilidades.items())[:10]))
        capas = sesion.notas_director.get("capas", [])
        if 0 <= sesion.capa_actual < len(capas):
            capa = capas[sesion.capa_actual]
            partes.append(
                "Trasfondo disponible (NO lo fuerces; úsalo SOLO si el jugador llega ahí "
                f"por su cuenta): {capa.get('nombre')} — {capa.get('secreto')}")
        if contexto_rag:
            partes.append(f"Reglas/lore relevantes:\n{contexto_rag}")
        return "\n".join(partes)
