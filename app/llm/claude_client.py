"""Cliente Claude: cerebro del Master.

- generar_historia(): Opus 4.8, salida JSON estructurada (historia en capas).
- turno(): Sonnet 4.6 en streaming con tool use (bucle agéntico), para responder
  turno a turno mandando tokens al TTS/log y resolviendo tiradas con herramientas.

Modelos: NO se pasa temperature/top_p (Opus 4.8 / Sonnet 4.6 devuelven 400).
El bloque estático del system usa prompt caching.
"""
from __future__ import annotations
from typing import Callable
import json
import random

import anthropic

from app.config import (
    ANTHROPIC_MODEL_STORY, ANTHROPIC_MODEL_TURN,
    ANTHROPIC_EFFORT_STORY, ANTHROPIC_EFFORT_TURN,
    STORY_MAX_TOKENS, TURN_MAX_TOKENS, MAX_HISTORY_MESSAGES, require_key,
)
from app.llm import prompts, tools as game_tools
from app.game.state import Sesion


class ClaudeMaster:
    def __init__(self, api_key: str | None = None):
        self._client = anthropic.Anthropic(api_key=api_key or require_key("ANTHROPIC_API_KEY"))

    # ── generación profunda de la historia (Opus) ───────────────────────────--
    def generar_historia(self, tema: str, contexto_rag: str = "") -> dict:
        contexto = f"\n\nMaterial de referencia (reglas/lore/campañas):\n{contexto_rag}" if contexto_rag else ""
        user = (f"Diseña una aventura con esta temática propuesta por el jugador:\n"
                f"«{tema}»{contexto}")
        with self._client.messages.stream(
            model=ANTHROPIC_MODEL_STORY,
            max_tokens=STORY_MAX_TOKENS,
            system=prompts.STORY_GEN_SYSTEM,
            thinking={"type": "adaptive"},
            output_config={"effort": ANTHROPIC_EFFORT_STORY,
                           "format": {"type": "json_schema", "schema": prompts.STORY_SCHEMA}},
            messages=[{"role": "user", "content": user}],
        ) as stream:
            msg = stream.get_final_message()
        texto = next((b.text for b in msg.content if b.type == "text"), "{}")
        return json.loads(texto)

    # ── chispa del personaje (Sonnet, barato) ────────────────────────────────
    def generar_personaje(self, tema: str, ambientacion: str = "") -> dict:
        amb = f"\nAmbientación: {ambientacion}" if ambientacion else ""
        user = f"Temática de la partida: «{tema}».{amb}\nCrea un personaje que encaje."
        with self._client.messages.stream(
            model=ANTHROPIC_MODEL_TURN,
            max_tokens=600,
            system=prompts.CHAR_GEN_SYSTEM,
            output_config={"effort": "low",
                           "format": {"type": "json_schema", "schema": prompts.CHAR_SCHEMA}},
            messages=[{"role": "user", "content": user}],
        ) as stream:
            msg = stream.get_final_message()
        return json.loads(next((b.text for b in msg.content if b.type == "text"), "{}"))

    # ── turno de juego (Sonnet) con bucle de tool use ────────────────────────--
    def turno(self, sesion: Sesion, accion_jugador: str,
              contexto_rag: str = "",
              on_token: Callable[[str], None] | None = None,
              on_tool: Callable[[str, dict, dict], None] | None = None,
              should_cancel: Callable[[], bool] | None = None,
              rng: random.Random | None = None) -> str:
        system = self._system_cacheado()
        messages = self._construir_mensajes(sesion, accion_jugador, contexto_rag)

        texto_final = ""
        while True:
            if should_cancel and should_cancel():
                return texto_final
            piezas: list[str] = []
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
                        return "".join(piezas)   # corta: cierra el stream al salir
                    piezas.append(fragmento)
                    if on_token:
                        on_token(fragmento)
                msg = stream.get_final_message()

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
    def _system_cacheado(self) -> list[dict]:
        """Bloque estático del system con prompt caching (reglas + persona)."""
        return [{
            "type": "text",
            "text": prompts.MASTER_SYSTEM.format(resumen_reglas=prompts.RESUMEN_REGLAS),
            "cache_control": {"type": "ephemeral"},
        }]

    def _construir_mensajes(self, sesion: Sesion, accion: str, contexto_rag: str) -> list[dict]:
        """Reconstruye la conversación reciente + inyecta el estado dinámico
        (ficha, capa actual oculta, RAG, resumen) en el turno del jugador."""
        messages: list[dict] = []
        relevantes = [e for e in sesion.log if e.rol in ("jugador", "master")]
        for e in relevantes[-MAX_HISTORY_MESSAGES:]:
            rol = "user" if e.rol == "jugador" else "assistant"
            messages.append({"role": rol, "content": e.texto})

        contexto = self._contexto_dinamico(sesion, contexto_rag)
        messages.append({"role": "user", "content": f"{contexto}\n\nACCIÓN DEL JUGADOR:\n{accion}"})
        return messages

    def _contexto_dinamico(self, sesion: Sesion, contexto_rag: str) -> str:
        partes: list[str] = ["[CONTEXTO PARA EL DIRECTOR — no lo cites literalmente]"]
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
