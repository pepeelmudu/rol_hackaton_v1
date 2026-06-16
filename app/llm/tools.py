"""Herramientas (tool use) que el Master puede invocar.

Definiciones en formato Anthropic + un dispatcher que las ejecuta de forma
determinista contra la `Sesion`. El azar lo genera app.game.dice; el estado vive
aquí, no en la imaginación del modelo.
"""
from __future__ import annotations
from typing import Any
import random

from app.game import dice
from app.game.state import Sesion, EstadoPartida

# ── definiciones para la API de Claude ───────────────────────────────────────
TOOLS: list[dict] = [
    {
        "name": "tirar_habilidad",
        "description": ("Resuelve una tirada de dados cuando una acción tiene "
                        "resultado incierto. Indica el nombre exacto de la "
                        "habilidad o característica de la ficha."),
        "input_schema": {
            "type": "object",
            "properties": {
                "habilidad": {"type": "string", "description": "p.ej. 'Hackeo', 'Sigilo', 'DES'"},
                "motivo": {"type": "string", "description": "Qué intenta hacer el personaje."},
            },
            "required": ["habilidad", "motivo"],
        },
    },
    {
        "name": "modificar_cordura",
        "description": "Aplica una pérdida (delta negativo) o recuperación de Cordura.",
        "input_schema": {
            "type": "object",
            "properties": {
                "delta": {"type": "integer"},
                "motivo": {"type": "string"},
            },
            "required": ["delta", "motivo"],
        },
    },
    {
        "name": "modificar_pv",
        "description": "Aplica daño (delta negativo) o curación a los Puntos de Vida.",
        "input_schema": {
            "type": "object",
            "properties": {
                "delta": {"type": "integer"},
                "motivo": {"type": "string"},
            },
            "required": ["delta", "motivo"],
        },
    },
    {
        "name": "actualizar_ficha",
        "description": ("Añade un objeto al inventario o una nota a la ficha del "
                        "personaje."),
        "input_schema": {
            "type": "object",
            "properties": {
                "campo": {"type": "string", "enum": ["inventario", "notas"]},
                "valor": {"type": "string"},
            },
            "required": ["campo", "valor"],
        },
    },
    {
        "name": "revelar_pista",
        "description": "Registra que una pista ha sido revelada al jugador.",
        "input_schema": {
            "type": "object",
            "properties": {"pista": {"type": "string"}},
            "required": ["pista"],
        },
    },
    {
        "name": "avanzar_capa",
        "description": ("Avanza a la siguiente capa oculta de la historia cuando "
                        "el jugador ha desentrañado la actual."),
        "input_schema": {"type": "object", "properties": {}},
    },
    {
        "name": "gestionar_reloj",
        "description": ("Avanza (delta positivo) o frena (negativo) un reloj de progreso "
                        "—un plan o amenaza que avanza con el tiempo. Úsalo cuando una "
                        "acción del jugador acelere o detenga ese plan."),
        "input_schema": {
            "type": "object",
            "properties": {
                "nombre": {"type": "string"},
                "delta": {"type": "integer"},
                "motivo": {"type": "string"},
            },
            "required": ["nombre", "delta", "motivo"],
        },
    },
    {
        "name": "consultar_lore",
        "description": ("Consulta las reglas/lore/campañas de los libros indexados para "
                        "citar un dato o regla concreta."),
        "input_schema": {
            "type": "object",
            "properties": {"consulta": {"type": "string"}},
            "required": ["consulta"],
        },
    },
    {
        "name": "pnj_responde",
        "description": ("Cuando el jugador habla o interactúa con un personaje (PNJ) con "
                        "nombre, llama a esto para obtener su respuesta EN PERSONAJE: ese "
                        "PNJ es un agente con su propia agenda. Teje su réplica en la escena."),
        "input_schema": {
            "type": "object",
            "properties": {
                "nombre": {"type": "string"},
                "contexto": {"type": "string", "description": "qué le dice o hace el jugador"},
            },
            "required": ["nombre", "contexto"],
        },
    },
    {
        "name": "concluir_historia",
        "description": ("Llámalo SOLO cuando la historia llega a un final natural (resuelta "
                        "o cerrada). Termina la partida con un desenlace."),
        "input_schema": {
            "type": "object",
            "properties": {"desenlace": {"type": "string", "description": "epílogo breve de cierre"}},
            "required": ["desenlace"],
        },
    },
]


def dispatch(sesion: Sesion, nombre: str, entrada: dict[str, Any],
             rng: random.Random | None = None) -> dict:
    """Ejecuta una herramienta contra la sesión y devuelve un dict-resultado que
    se manda de vuelta al modelo como tool_result."""
    p = sesion.personaje

    if nombre == "tirar_habilidad":
        hab = entrada["habilidad"]
        objetivo = p.valor(hab) if p else 50
        pen = p.penalizacion_tiradas() if p else 0          # herido/aterrado penaliza
        efectivo = max(1, objetivo - pen)
        tirada = dice.skill_check(efectivo, rng)
        if p:
            p.ajustar_habilidad(hab, tirada.exito)          # progresión +1 / -0.5
            p.aterrado = False                              # el brote se consume al tirar
        return {
            "habilidad": hab,
            "motivo": entrada.get("motivo", ""),
            "valor_actual": round(p.habilidades.get(hab, objetivo), 1) if p else objetivo,
            "penalizacion": pen,
            **tirada.to_dict(),
        }

    if nombre == "modificar_cordura":
        delta = int(entrada["delta"])
        if p:
            p.modificar_cordura(delta)
        brote = bool(p and delta <= -4 and p.cordura > 0)   # pérdida fuerte → brote temporal
        if brote:
            p.aterrado = True
        return {"cordura": p.cordura if p else None, "brote": brote, "motivo": entrada.get("motivo", "")}

    if nombre == "modificar_pv":
        if p:
            p.modificar_pv(int(entrada["delta"]))
        return {"pv": p.pv if p else None, "vivo": p.vivo if p else None,
                "motivo": entrada.get("motivo", "")}

    if nombre == "actualizar_ficha":
        campo, valor = entrada["campo"], entrada["valor"]
        if p and campo in ("inventario", "notas"):
            getattr(p, campo).append(valor)
        return {"ok": True, "campo": campo, "valor": valor}

    if nombre == "revelar_pista":
        sesion.pistas_reveladas.append(entrada["pista"])
        return {"ok": True, "pistas_reveladas": len(sesion.pistas_reveladas)}

    if nombre == "avanzar_capa":
        sesion.capa_actual += 1
        return {"ok": True, "capa_actual": sesion.capa_actual}

    if nombre == "gestionar_reloj":
        rel = sesion.relojes.setdefault(entrada["nombre"], {"actual": 0, "max": 6, "faccion": ""})
        tope = int(rel.get("max", 6))
        rel["actual"] = max(0, min(tope, int(rel.get("actual", 0)) + int(entrada["delta"])))
        completo = _comprobar_reloj_completo(sesion, entrada["nombre"], rel, tope)
        return {"nombre": entrada["nombre"], "actual": rel["actual"], "max": tope,
                "completo": completo, "motivo": entrada.get("motivo", "")}

    if nombre == "consultar_lore":
        from app.rag import retriever
        txt = retriever.recuperar(entrada.get("consulta", ""))
        return {"resultado": txt or "sin resultados en los libros"}

    if nombre == "concluir_historia":
        sesion.desenlace = entrada.get("desenlace", "")
        sesion.estado = EstadoPartida.TERMINADA
        return {"fin": True}

    # pnj_responde se gestiona en claude_client (necesita el LLM); aquí no llega.
    return {"error": f"herramienta desconocida: {nombre}"}


def _comprobar_reloj_completo(sesion: Sesion, nombre: str, rel: dict, tope: int) -> bool:
    """Si el reloj llega al máximo (y no se había disparado), encola su
    consecuencia como evento del mundo para que el Narrador la dramatice."""
    if rel.get("actual", 0) >= tope and not rel.get("completo"):
        rel["completo"] = True
        cons = rel.get("consecuencia") or f"Se cumple el plan: «{nombre}»."
        sesion.eventos_mundo.append(f"[SUCEDE AHORA] {cons}")
        return True
    return bool(rel.get("completo"))
