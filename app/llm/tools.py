"""Herramientas (tool use) que el Master puede invocar.

Definiciones en formato Anthropic + un dispatcher que las ejecuta de forma
determinista contra la `Sesion`. El azar lo genera app.game.dice; el estado vive
aquí, no en la imaginación del modelo.
"""
from __future__ import annotations
from typing import Any
import random

from app.game import dice
from app.game.state import Sesion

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
]


def dispatch(sesion: Sesion, nombre: str, entrada: dict[str, Any],
             rng: random.Random | None = None) -> dict:
    """Ejecuta una herramienta contra la sesión y devuelve un dict-resultado que
    se manda de vuelta al modelo como tool_result."""
    p = sesion.personaje

    if nombre == "tirar_habilidad":
        objetivo = p.valor(entrada["habilidad"]) if p else 50
        tirada = dice.skill_check(objetivo, rng)
        return {
            "habilidad": entrada["habilidad"],
            "motivo": entrada.get("motivo", ""),
            **tirada.to_dict(),
        }

    if nombre == "modificar_cordura":
        if p:
            p.modificar_cordura(int(entrada["delta"]))
        return {"cordura": p.cordura if p else None, "motivo": entrada.get("motivo", "")}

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

    return {"error": f"herramienta desconocida: {nombre}"}
