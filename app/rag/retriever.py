"""Recuperador del RAG: dado un texto de consulta, devuelve fragmentos
relevantes de reglas/lore/campañas formateados para inyectar en el prompt.

Tolerante a fallos: si no hay índice o faltan dependencias, devuelve "" y el
juego sigue funcionando sin RAG.
"""
from __future__ import annotations
import os

from app.config import RAG_STORE_DIR, RAG_EMBEDDING_MODEL, RAG_TOP_K

_coleccion = None
_intentado = False


def _get_coleccion():
    global _coleccion, _intentado
    if _intentado:
        return _coleccion
    _intentado = True
    try:
        if not os.path.isdir(RAG_STORE_DIR):
            return None
        import chromadb
        from chromadb.utils import embedding_functions
        client = chromadb.PersistentClient(path=RAG_STORE_DIR)
        ef = embedding_functions.SentenceTransformerEmbeddingFunction(model_name=RAG_EMBEDDING_MODEL)
        _coleccion = client.get_collection("reglas", embedding_function=ef)
    except Exception:
        _coleccion = None
    return _coleccion


def recuperar(consulta: str, top_k: int | None = None) -> str:
    col = _get_coleccion()
    if col is None or not consulta.strip():
        return ""
    try:
        res = col.query(query_texts=[consulta], n_results=top_k or RAG_TOP_K)
    except Exception:
        return ""
    docs = (res.get("documents") or [[]])[0]
    metas = (res.get("metadatas") or [[]])[0]
    if not docs:
        return ""
    partes = []
    for doc, meta in zip(docs, metas):
        fuente = (meta or {}).get("fuente", "?")
        pagina = (meta or {}).get("pagina", "?")
        partes.append(f"[{fuente} p.{pagina}] {doc}")
    return "\n\n".join(partes)
