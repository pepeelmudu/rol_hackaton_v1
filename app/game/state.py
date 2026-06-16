"""Estado de una partida (Session): historia en capas, ficha, log.

Separación estricta player-view / keeper-notes: `historia_publica` es lo que ve
el jugador; `notas_director` (capas ocultas, pistas, NPCs, giros) NUNCA debe
viajar al frontend. Ver to_player_dict().
"""
from __future__ import annotations
from dataclasses import dataclass, field, asdict
from enum import Enum
import uuid

from app.game.character import Personaje


class EstadoPartida(str, Enum):
    CREADA = "creada"
    HISTORIA_GENERADA = "historia_generada"
    CREANDO_PERSONAJE = "creando_personaje"
    JUGANDO = "jugando"
    TERMINADA = "terminada"


@dataclass
class EntradaLog:
    id: str
    rol: str            # "master" | "jugador" | "sistema" | "tirada"
    texto: str
    ts: float = 0.0     # epoch; lo sella el servidor (los scripts no usan reloj)
    meta: dict = field(default_factory=dict)

    def to_dict(self) -> dict:
        return asdict(self)


@dataclass
class Sesion:
    id: str = field(default_factory=lambda: uuid.uuid4().hex[:12])
    tema: str = ""
    idioma: str = "en"           # "en" | "es" (se fija al crear y se guarda)
    modo: str = "campana"        # "campana" | "oneshot"
    estado: EstadoPartida = EstadoPartida.CREADA
    # Historia visible para el jugador (intro/resumen).
    historia_publica: dict = field(default_factory=dict)
    # Capas ocultas del director: trama profunda, secretos, pistas, NPCs, giros.
    notas_director: dict = field(default_factory=dict)
    capa_actual: int = 0
    pistas_reveladas: list[str] = field(default_factory=list)
    personaje: Personaje | None = None
    log: list[EntradaLog] = field(default_factory=list)
    resumen_sesion: str = ""   # "lo que ha pasado hasta ahora" (resumen continuo)
    # ── mundo vivo / multi-agente ────────────────────────────────────────────
    relojes: dict = field(default_factory=dict)        # {nombre: {actual, max, faccion}}
    facciones: list = field(default_factory=list)       # [{nombre, objetivo, estado}]
    eventos_mundo: list = field(default_factory=list)   # sucesos off-screen por tejer
    beat_actual: dict = field(default_factory=dict)     # último brief del Director
    pnj_memoria: dict = field(default_factory=dict)     # {nombre_pnj: [intercambios]}
    desenlace: str = ""                                 # epílogo/final de la partida

    # ── log ────────────────────────────────────────────────────────────────--
    def add_log(self, rol: str, texto: str, ts: float = 0.0, **meta) -> EntradaLog:
        entrada = EntradaLog(id=uuid.uuid4().hex[:8], rol=rol, texto=texto, ts=ts, meta=meta)
        self.log.append(entrada)
        return entrada

    def editar_log(self, entrada_id: str, texto: str) -> bool:
        for e in self.log:
            if e.id == entrada_id:
                e.texto = texto
                return True
        return False

    def borrar_log(self, entrada_id: str) -> bool:
        antes = len(self.log)
        self.log = [e for e in self.log if e.id != entrada_id]
        return len(self.log) < antes

    # ── serialización ──────────────────────────────────────────────────────--
    def to_dict(self) -> dict:
        """Serialización COMPLETA (incluye notas del director). Para persistencia."""
        d = asdict(self)
        d["estado"] = self.estado.value
        if self.personaje:
            d["personaje"] = self.personaje.to_dict()
        return d

    def to_player_dict(self) -> dict:
        """Vista para el frontend: SIN notas del director ni internos de agentes
        (evita spoilers). Mantiene relojes y facciones (se muestran en el panel)."""
        d = self.to_dict()
        for oculto in ("notas_director", "beat_actual", "eventos_mundo", "pnj_memoria"):
            d.pop(oculto, None)
        return d

    @classmethod
    def from_dict(cls, d: dict) -> "Sesion":
        d = dict(d)
        d["estado"] = EstadoPartida(d.get("estado", "creada"))
        if d.get("personaje"):
            d["personaje"] = Personaje.from_dict(d["personaje"])
        d["log"] = [EntradaLog(**e) for e in d.get("log", [])]
        return cls(**d)
