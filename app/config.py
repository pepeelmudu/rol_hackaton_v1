"""Central configuration. Loads .env and exposes constants.

API keys are OPTIONAL at import time so the game-mechanics modules and tests can
be imported without credentials. They are validated lazily, where actually used
(see require_key)."""
from dotenv import load_dotenv
import os

load_dotenv()


def require_key(key: str) -> str:
    """Fetch a required API key at point of use. Raises a clear error if missing
    so a misconfigured deploy fails loudly instead of silently."""
    val = os.getenv(key)
    if not val:
        raise RuntimeError(f"Falta la variable de entorno requerida: {key}")
    return val


# ── Claude (cerebro del Master) ──────────────────────────────────────────────
# Opus 4.8 para la generación pesada de la historia; Sonnet 4.6 para los turnos.
ANTHROPIC_MODEL_STORY = os.getenv("ANTHROPIC_MODEL_STORY", "claude-opus-4-8")
ANTHROPIC_MODEL_TURN  = os.getenv("ANTHROPIC_MODEL_TURN",  "claude-sonnet-4-6")
# Director y Mundo vivo: rápido y barato. Haiku 4.5 NO acepta output_config.effort.
ANTHROPIC_MODEL_FAST  = os.getenv("ANTHROPIC_MODEL_FAST",  "claude-haiku-4-5")
# NB: estos modelos NO aceptan temperature/top_p (devuelven 400). Se guía por prompt.
ANTHROPIC_EFFORT_STORY = os.getenv("ANTHROPIC_EFFORT_STORY", "high")
ANTHROPIC_EFFORT_TURN  = os.getenv("ANTHROPIC_EFFORT_TURN",  "medium")
STORY_MAX_TOKENS = int(os.getenv("STORY_MAX_TOKENS", "16000"))
TURN_MAX_TOKENS  = int(os.getenv("TURN_MAX_TOKENS", "1400"))  # turnos cortos y ágiles
# Cuántos turnos de historia mantener antes de resumir (resumen continuo).
MAX_HISTORY_MESSAGES = int(os.getenv("MAX_HISTORY_MESSAGES", "24"))

# ── Voz (reutilizado de installation_v2) ─────────────────────────────────────
ELEVENLABS_VOICE_ID = os.getenv("ELEVENLABS_VOICE_ID", "21m00Tcm4TlvDq8ikWAM")
ELEVENLABS_MODEL    = "eleven_flash_v2_5"
ELEVENLABS_MODEL_V3 = "eleven_v3"
ELEVENLABS_FORMAT   = "pcm_24000"

DEEPGRAM_MODEL          = "nova-2"
DEEPGRAM_LANGUAGE       = os.getenv("DEEPGRAM_LANGUAGE", "es")
DEEPGRAM_ENDPOINTING_MS = 300

# ── Servidor / audio ─────────────────────────────────────────────────────────
# PORT lo inyectan Render/Railway/etc.; SERVER_PORT es el override local.
SERVER_PORT = int(os.getenv("PORT") or os.getenv("SERVER_PORT") or "8000")
SENTENCE_MIN_CHARS   = 12   # frases más cortas → la voz empieza antes
BROWSER_CAPTURE_RATE = 16000
AUDIO_PLAYBACK_RATE  = 24000

# ── Idioma / juego ───────────────────────────────────────────────────────────
LANGUAGE = os.getenv("LANGUAGE", "es")
SESSIONS_DIR = os.getenv("SESSIONS_DIR",
                         os.path.join(os.path.dirname(os.path.dirname(__file__)), "sessions"))

# ── RAG ──────────────────────────────────────────────────────────────────────
BOOKS_DIR = os.getenv("BOOKS_DIR",
                      os.path.join(os.path.dirname(os.path.dirname(__file__)), "books"))
RAG_STORE_DIR = os.getenv("RAG_STORE_DIR", os.path.join(os.path.dirname(__file__), "rag", "store"))
RAG_EMBEDDING_MODEL = os.getenv("RAG_EMBEDDING_MODEL", "intfloat/multilingual-e5-base")
RAG_TOP_K = int(os.getenv("RAG_TOP_K", "6"))
