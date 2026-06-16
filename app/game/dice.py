"""Sistema de dados percentil estilo La Llamada de Cthulhu.

Esta es la fuente de azar REAL del juego: cuando el Master (Claude) decide que
una acción requiere una tirada, llama a una herramienta que ejecuta este código
de forma determinista. El modelo nunca inventa el resultado.
"""
from __future__ import annotations
from dataclasses import dataclass, asdict
from enum import Enum
import random


class Exito(str, Enum):
    PIFIA = "pifia"               # fallo catastrófico
    FALLO = "fallo"
    NORMAL = "exito_normal"
    DIFICIL = "exito_dificil"     # tirada <= mitad de la habilidad
    EXTREMO = "exito_extremo"     # tirada <= un quinto de la habilidad
    CRITICO = "critico"           # 01


@dataclass
class Tirada:
    dado: int            # resultado del d100 (1-100)
    objetivo: int        # valor de habilidad/característica usado
    nivel: Exito
    exito: bool          # True si la acción tiene éxito (cualquier grado)
    descripcion: str     # texto breve en español para el log/narración

    def to_dict(self) -> dict:
        d = asdict(self)
        d["nivel"] = self.nivel.value
        return d


def _es_pifia(dado: int, objetivo: int) -> bool:
    # Regla CoC 7e: 96-100 es pifia si la habilidad < 50; solo 100 si >= 50.
    if objetivo < 50:
        return dado >= 96
    return dado == 100


def roll_d100(rng: random.Random | None = None) -> int:
    rng = rng or random
    return rng.randint(1, 100)


def skill_check(objetivo: int, rng: random.Random | None = None,
                dado: int | None = None) -> Tirada:
    """Resuelve una tirada de habilidad/característica contra `objetivo` (0-99+).

    `dado` permite forzar el resultado (tests). `rng` permite reproducibilidad.
    """
    objetivo = max(0, int(objetivo))
    dado = dado if dado is not None else roll_d100(rng)

    if dado == 1:
        nivel, exito = Exito.CRITICO, True
    elif _es_pifia(dado, objetivo):
        nivel, exito = Exito.PIFIA, False
    elif dado <= objetivo // 5:
        nivel, exito = Exito.EXTREMO, True
    elif dado <= objetivo // 2:
        nivel, exito = Exito.DIFICIL, True
    elif dado <= objetivo:
        nivel, exito = Exito.NORMAL, True
    else:
        nivel, exito = Exito.FALLO, False

    desc = f"d100={dado} vs {objetivo} → {nivel.value}"
    return Tirada(dado=dado, objetivo=objetivo, nivel=nivel, exito=exito, descripcion=desc)


def roll_dice(n: int, caras: int, mas: int = 0, rng: random.Random | None = None) -> int:
    """Tirada genérica NdX(+M), p.ej. 3d6, 2d6+6 (para generar características)."""
    rng = rng or random
    return sum(rng.randint(1, caras) for _ in range(n)) + mas
