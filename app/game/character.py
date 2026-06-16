"""Ficha de personaje: características, derivadas y habilidades.

Modela un personaje al estilo CoC 7e (escala percentil) con habilidades
reskineadas a la temática techy. La generación de valores usa app.game.dice.
"""
from __future__ import annotations
from dataclasses import dataclass, field, asdict
import random

from app.game import dice, skills


@dataclass
class Personaje:
    nombre: str = "Sin nombre"
    sexo: str = ""
    ocupacion: str = ""
    trasfondo: str = ""        # historia corta
    concepto: str = ""         # contexto / gancho corto
    caracteristicas: dict[str, int] = field(default_factory=dict)   # FUE, CON, ...
    habilidades: dict[str, int] = field(default_factory=dict)       # nombre -> %
    # Derivadas / estado vivo:
    pv_max: int = 0
    pv: int = 0
    pm_max: int = 0
    pm: int = 0
    cordura_max: int = 0
    cordura: int = 0
    suerte: int = 0
    inventario: list[str] = field(default_factory=list)
    notas: list[str] = field(default_factory=list)
    aterrado: bool = False     # brote temporal: penaliza la próxima tirada

    # ── creación ─────────────────────────────────────────────────────────────
    @classmethod
    def generar(cls, nombre: str = "Sin nombre", ocupacion: str = "",
                rng: random.Random | None = None) -> "Personaje":
        rng = rng or random
        carac: dict[str, int] = {}
        for clave, (n, caras, mas) in skills.TIRADA_CARACTERISTICA.items():
            carac[clave] = dice.roll_dice(n, caras, mas, rng) * 5

        hab = dict(skills.HABILIDADES_BASE)
        # Esquivar = DES / 2 (regla CoC)
        hab["Esquivar"] = carac["DES"] // 2

        p = cls(nombre=nombre, ocupacion=ocupacion,
                caracteristicas=carac, habilidades=hab)
        p._recalcular_derivadas()   # fija cordura inicial = POD
        p.suerte = dice.roll_dice(3, 6, 0, rng) * 5
        p.pv = p.pv_max
        p.pm = p.pm_max
        return p

    def _recalcular_derivadas(self) -> None:
        con = self.caracteristicas.get("CON", 0)
        tam = self.caracteristicas.get("TAM", 0)
        pod = self.caracteristicas.get("POD", 0)
        self.pv_max = (con + tam) // 10
        self.pm_max = pod // 5
        self.cordura_max = 99            # tope de cordura
        if not self.cordura:
            self.cordura = pod           # cordura inicial = POD

    # ── tiradas ────────────────────────────────────────────────────────────--
    def valor(self, nombre: str) -> int:
        """Valor objetivo de una habilidad o característica para una tirada.
        Si la habilidad no está en la ficha, usa un valor por defecto (no 0)."""
        if nombre in self.habilidades:
            return int(round(self.habilidades[nombre]))
        if nombre in self.caracteristicas:
            return self.caracteristicas[nombre]
        return skills.HABILIDAD_DESCONOCIDA

    def ajustar_habilidad(self, nombre: str, exito: bool) -> None:
        """Progresión: +1% al acertar, -0,5% al fallar (cap 1-99). Las
        características no progresan así. Crea la habilidad si no existía."""
        if nombre in self.caracteristicas:
            return
        base = self.habilidades.get(nombre, float(skills.HABILIDAD_DESCONOCIDA))
        base += skills.SUBIDA_EXITO if exito else -skills.BAJADA_FALLO
        self.habilidades[nombre] = max(1.0, min(99.0, base))

    # ── estado vivo ────────────────────────────────────────────────────────--
    def modificar_pv(self, delta: int) -> None:
        self.pv = max(0, min(self.pv_max, self.pv + delta))

    def modificar_cordura(self, delta: int) -> None:
        self.cordura = max(0, min(self.cordura_max, self.cordura + delta))

    @property
    def vivo(self) -> bool:
        return self.pv > 0

    @property
    def loco(self) -> bool:
        return self.cordura <= 0

    @property
    def herido(self) -> bool:
        return 0 < self.pv <= self.pv_max // 2

    def penalizacion_tiradas(self) -> int:
        """Penalización al objetivo de una tirada por el estado del personaje."""
        pen = 0
        if self.herido:
            pen += 10
        if self.aterrado:
            pen += 15
        return pen

    # ── serialización ──────────────────────────────────────────────────────--
    def to_dict(self) -> dict:
        return asdict(self)

    @classmethod
    def from_dict(cls, d: dict) -> "Personaje":
        return cls(**d)
