"""Definición de características y habilidades.

Basado en las mecánicas de La Llamada de Cthulhu (7ª ed.) pero con las
habilidades reskineadas a una temática techy/hacker/cripto. Las características
y la escala percentil se mantienen fieles al original.
"""
from __future__ import annotations

# Características principales (0-99). Se generan con tiradas y modelan al personaje.
CARACTERISTICAS: dict[str, str] = {
    "FUE": "Fuerza",
    "CON": "Constitución",
    "TAM": "Tamaño",
    "DES": "Destreza",
    "APA": "Apariencia",
    "INT": "Inteligencia",
    "POD": "Poder",
    "EDU": "Educación",
}

# Cómo se tira cada característica (NdX+M); luego se multiplica por 5 → escala 0-99.
TIRADA_CARACTERISTICA: dict[str, tuple[int, int, int]] = {
    "FUE": (3, 6, 0),
    "CON": (3, 6, 0),
    "TAM": (2, 6, 6),
    "DES": (3, 6, 0),
    "APA": (3, 6, 0),
    "INT": (2, 6, 6),
    "POD": (3, 6, 0),
    "EDU": (2, 6, 6),
}

# Habilidades con su valor base (%). Mezcla de clásicas + reskin techy.
HABILIDADES_BASE: dict[str, int] = {
    # — Techy / hacker / cripto —
    "Informática": 5,
    "Hackeo": 1,
    "Criptografía": 1,
    "Electrónica": 1,
    "OSINT (Buscar info)": 25,
    "Ingeniería Social": 5,
    "Finanzas / Cripto": 5,
    "Vigilancia digital": 10,
    # — Clásicas de investigación —
    "Psicología": 10,
    "Persuasión": 10,
    "Labia": 5,
    "Intimidar": 15,
    "Descubrir": 25,
    "Escuchar": 20,
    "Sigilo": 20,
    "Cerrajería": 1,
    "Primeros Auxilios": 30,
    "Medicina": 1,
    "Conducir": 20,
    "Esquivar": 0,          # se calcula a partir de DES (ver character.py)
    "Pelea": 25,
    "Armas de Fuego": 20,
    "Trepar": 20,
    "Saltar": 20,
    "Historia": 5,
    "Ocultismo": 5,
}

# Cuántos puntos de habilidad puede repartir el jugador en la creación (aprox.).
PUNTOS_HABILIDAD_OCUPACION = 300
PUNTOS_HABILIDAD_INTERES = 100  # ligados a INT
