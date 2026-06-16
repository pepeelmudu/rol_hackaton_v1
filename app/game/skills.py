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

# Habilidades con su valor base (%). Las cotidianas (que cualquier persona
# desempeña) rondan el 50% para que las tiradas no salgan siempre mal; las
# especializadas/técnicas empiezan más bajas (requieren formación).
HABILIDADES_BASE: dict[str, float] = {
    # — Cotidianas (~45-50%) —
    "Escuchar": 50,
    "Descubrir": 50,
    "OSINT (Buscar info)": 50,
    "Conducir": 50,
    "Psicología": 45,
    "Persuasión": 45,
    "Sigilo": 45,
    "Pelea": 45,
    "Primeros Auxilios": 45,
    "Trepar": 45,
    "Saltar": 45,
    "Labia": 40,
    "Intimidar": 40,
    "Esquivar": 0,          # se calcula a partir de DES (ver character.py)
    # — Técnicas / techy (requieren formación) —
    "Armas de Fuego": 40,
    "Informática": 40,
    "Ingeniería Social": 40,
    "Vigilancia digital": 35,
    "Hackeo": 30,
    "Electrónica": 30,
    "Finanzas / Cripto": 30,
    "Historia": 30,
    "Criptografía": 25,
    "Cerrajería": 25,
    "Ocultismo": 20,
    "Medicina": 15,
}

# Habilidad no listada en la ficha → valor por defecto al tirarla.
HABILIDAD_DESCONOCIDA = 25
# Progresión: sube al acertar, baja (menos) al fallar.
SUBIDA_EXITO = 1.0
BAJADA_FALLO = 0.5

# Cuántos puntos de habilidad puede repartir el jugador en la creación (aprox.).
PUNTOS_HABILIDAD_OCUPACION = 300
PUNTOS_HABILIDAD_INTERES = 100  # ligados a INT
