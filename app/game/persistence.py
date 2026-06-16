"""Persistencia de partidas en JSON bajo SESSIONS_DIR (una por archivo)."""
from __future__ import annotations
import json
import os

from app.config import SESSIONS_DIR
from app.game.state import Sesion


def _ruta(session_id: str) -> str:
    return os.path.join(SESSIONS_DIR, f"{session_id}.json")


def guardar(sesion: Sesion) -> str:
    os.makedirs(SESSIONS_DIR, exist_ok=True)
    ruta = _ruta(sesion.id)
    with open(ruta, "w", encoding="utf-8") as f:
        json.dump(sesion.to_dict(), f, ensure_ascii=False, indent=2)
    return ruta


def cargar(session_id: str) -> Sesion | None:
    ruta = _ruta(session_id)
    if not os.path.exists(ruta):
        return None
    with open(ruta, "r", encoding="utf-8") as f:
        return Sesion.from_dict(json.load(f))


def borrar(session_id: str) -> bool:
    ruta = _ruta(session_id)
    if os.path.exists(ruta):
        os.remove(ruta)
        return True
    return False


def listar() -> list[dict]:
    """Lista resumida de partidas guardadas (id, tema, estado)."""
    if not os.path.isdir(SESSIONS_DIR):
        return []
    out: list[dict] = []
    for nombre in sorted(os.listdir(SESSIONS_DIR)):
        if not nombre.endswith(".json"):
            continue
        try:
            with open(os.path.join(SESSIONS_DIR, nombre), "r", encoding="utf-8") as f:
                d = json.load(f)
            out.append({"id": d.get("id"), "tema": d.get("tema"), "estado": d.get("estado"),
                        "modo": d.get("modo", "campana")})
        except (OSError, json.JSONDecodeError):
            continue
    return out
