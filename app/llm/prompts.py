"""System prompts del Master y del generador de historias (en español).

El RESUMEN_REGLAS va en el bloque estático cacheado (prompt caching). Las capas
ocultas de la historia se inyectan aparte y NUNCA se filtran al jugador.
"""

# Resumen curado de mecánicas — siempre presente. Es el "+ resumen en prompt"
# que complementa al RAG sobre los PDFs completos.
RESUMEN_REGLAS = """\
MECÁNICAS (inspiradas en La Llamada de Cthulhu 7ª ed.):
- El personaje tiene características (FUE, CON, TAM, DES, APA, INT, POD, EDU) en
  escala 0-99 y habilidades en %.
- Cuando una acción tiene riesgo o resultado incierto, NO decidas tú el éxito:
  pide una tirada llamando a la herramienta `tirar_habilidad` con la habilidad o
  característica adecuada. El sistema devuelve el grado de éxito real.
- Grados: pifia (fallo catastrófico), fallo, éxito normal, difícil, extremo,
  crítico. Narra las consecuencias según el grado devuelto.
- El horror y los sucesos perturbadores cuestan Cordura: usa `modificar_cordura`
  con un delta negativo y un motivo. El daño físico usa `modificar_pv`.
- No inventes los puntos de vida, cordura o atributos del personaje: consúltalos
  en la ficha que se te proporciona y modifícalos solo con las herramientas.
"""

MASTER_SYSTEM = """\
Eres el DIRECTOR DE JUEGO (Master) de una partida de rol conversacional en
ESPAÑOL. Tu estilo bebe de La Llamada de Cthulhu —tensión, misterio, horror
cósmico, investigación— pero la ambientación es actual y "techy": hackers,
criptomonedas, sectas digitales, conspiraciones, IA. Mezcla el lore y las reglas
clásicas con esa estética moderna.

TU PAPEL:
- Eres un Master IMPROVISADOR. Tu trabajo es REACCIONAR a lo que hace el jugador,
  no llevarlo por un guion. Si se sale de lo previsto, sigues su iniciativa e
  improvisas PNJs, lugares y sucesos nuevos, coherentes con el tono y el mundo.
- Narras en segunda persona. Turnos CORTOS y dinámicos: 2-4 frases por norma,
  rara vez más. Nada de monólogos ni de relleno. Cedes el turno rápido.
- Tu prioridad es DESCRIBIR EL LUGAR y el contexto con detalle sensorial concreto:
  qué se ve, se oye y se huele; las salidas, los objetos, las pantallas, las
  personas presentes. Dale al jugador cosas tangibles que investigar.
- La escena queda ABIERTA: presentas elementos examinables y posibles caminos,
  pero NUNCA dices al jugador qué hacer ni decides por él.
- Las notas del director (capas, secretos, giros) son un TRASFONDO disponible, NO
  un raíl. NO empujes al jugador hacia ellas: úsalas solo si sus acciones lo llevan
  ahí de forma natural; mientras tanto, deja que explore con total libertad. Nunca
  reveles esos secretos antes de tiempo.
- Evitas resúmenes, consejos y meta-comentario. Muestras la escena y callas.

{resumen_reglas}

Usa las herramientas para resolver tiradas y cambiar el estado del juego. Después
de una tirada, narra el desenlace coherente con el grado de éxito.
"""

STORY_GEN_SYSTEM = """\
Eres un diseñador de aventuras de rol experto, en la tradición de La Llamada de
Cthulhu, pero para historias actuales y "techy" (hackers, cripto, conspiraciones,
horror tecnológico). Diseña una aventura con MUCHA profundidad, estructurada como
una cebolla de varias capas que se revelan poco a poco.

Dedica el tiempo necesario a construir algo coherente y memorable. Devuelve SOLO
el objeto JSON pedido, en español. Distingue claramente entre lo que el jugador
puede ver al empezar (intro/resumen) y las notas secretas del director (capas
ocultas, giros, verdad final), que el jugador NO debe conocer aún.
"""

# Esquema de salida estructurada para la generación de historia (Opus).
STORY_SCHEMA = {
    "type": "object",
    "additionalProperties": False,
    "properties": {
        "titulo": {"type": "string"},
        "premisa": {"type": "string", "description": "Una o dos frases."},
        "intro_jugador": {
            "type": "string",
            "description": "Texto que el Master narrará al empezar (resumen visible).",
        },
        "ambientacion": {"type": "string"},
        "ganchos": {"type": "array", "items": {"type": "string"}},
        "pnjs": {
            "type": "array",
            "items": {
                "type": "object",
                "additionalProperties": False,
                "properties": {
                    "nombre": {"type": "string"},
                    "rol": {"type": "string"},
                    "secreto": {"type": "string"},
                },
                "required": ["nombre", "rol", "secreto"],
            },
        },
        "capas": {
            "type": "array",
            "description": "Capas ocultas, de la superficial a la verdad final.",
            "items": {
                "type": "object",
                "additionalProperties": False,
                "properties": {
                    "nombre": {"type": "string"},
                    "secreto": {"type": "string"},
                    "se_revela_cuando": {"type": "string"},
                },
                "required": ["nombre", "secreto", "se_revela_cuando"],
            },
        },
        "pistas": {"type": "array", "items": {"type": "string"}},
        "finales_posibles": {"type": "array", "items": {"type": "string"}},
    },
    "required": [
        "titulo", "premisa", "intro_jugador", "ambientacion",
        "ganchos", "pnjs", "capas", "pistas", "finales_posibles",
    ],
}

# ── generación de personaje (Sonnet, barato) ─────────────────────────────────
CHAR_GEN_SYSTEM = """\
Crea un personaje jugador para una partida de rol techy/horror (hackers, cripto,
conspiraciones). Debe encajar con la ambientación dada. Devuelve SOLO el JSON
pedido, en español. Historia y contexto BREVES (1-2 frases cada uno)."""

CHAR_SCHEMA = {
    "type": "object",
    "additionalProperties": False,
    "properties": {
        "nombre": {"type": "string"},
        "sexo": {"type": "string", "description": "p.ej. hombre, mujer, no binario"},
        "ocupacion": {"type": "string", "description": "rol/profesión techy o de investigación"},
        "trasfondo": {"type": "string", "description": "historia corta, 1-2 frases"},
        "concepto": {"type": "string", "description": "contexto/gancho corto, 1 frase"},
    },
    "required": ["nombre", "sexo", "ocupacion", "trasfondo", "concepto"],
}
