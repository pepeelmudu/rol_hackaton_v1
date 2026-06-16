"""Indexador de PDFs para el RAG.

Lee los PDFs de BOOKS_DIR, extrae texto con PyMuPDF y, si una página viene
(casi) vacía —PDF escaneado/solo imágenes—, la rasteriza y le aplica OCR con
Tesseract en español. Trocea el texto y lo guarda en una colección Chroma con
metadatos {fuente, pagina} para poder citar la regla.

Uso:
    python -m app.rag.ingest            # indexa todo books/
    python -m app.rag.ingest --reset    # borra el índice y reindexa
"""
from __future__ import annotations
import argparse
import glob
import os
import sys

from app.config import BOOKS_DIR, RAG_STORE_DIR, RAG_EMBEDDING_MODEL

# Si una página tiene menos de estos caracteres de texto, se considera escaneada.
_UMBRAL_OCR = 60
_CHUNK = 1100          # caracteres por fragmento
_OVERLAP = 150         # solapamiento entre fragmentos
_OCR_DPI = 200


def _trocear(texto: str) -> list[str]:
    texto = " ".join(texto.split())
    if not texto:
        return []
    out, i = [], 0
    while i < len(texto):
        out.append(texto[i:i + _CHUNK])
        i += _CHUNK - _OVERLAP
    return out


def _ocr_pagina(page) -> str:
    """OCR de una página renderizada. Requiere el binario `tesseract` + idioma spa."""
    import pytesseract
    from PIL import Image
    import io
    pix = page.get_pixmap(dpi=_OCR_DPI)
    img = Image.open(io.BytesIO(pix.tobytes("png")))
    try:
        return pytesseract.image_to_string(img, lang="spa")
    except pytesseract.TesseractError:
        # Si falta el idioma español, prueba sin especificarlo.
        return pytesseract.image_to_string(img)


def _texto_de_pdf(ruta: str):
    """Genera (pagina, texto) por cada página, con OCR de respaldo."""
    import fitz  # PyMuPDF
    doc = fitz.open(ruta)
    ocr_paginas = 0
    for n, page in enumerate(doc, start=1):
        texto = page.get_text("text")
        if len(texto.strip()) < _UMBRAL_OCR:
            try:
                texto = _ocr_pagina(page)
                ocr_paginas += 1
            except Exception as e:  # OCR no disponible → seguimos con lo poco que haya
                print(f"  [OCR] página {n}: no se pudo ({e})", file=sys.stderr)
        yield n, texto
    if ocr_paginas:
        print(f"  ({ocr_paginas} páginas vía OCR)")
    doc.close()


def _coleccion(reset: bool = False):
    import chromadb
    from chromadb.utils import embedding_functions
    os.makedirs(RAG_STORE_DIR, exist_ok=True)
    client = chromadb.PersistentClient(path=RAG_STORE_DIR)
    if reset:
        try:
            client.delete_collection("reglas")
        except Exception:
            pass
    ef = embedding_functions.SentenceTransformerEmbeddingFunction(model_name=RAG_EMBEDDING_MODEL)
    return client.get_or_create_collection("reglas", embedding_function=ef)


def indexar(reset: bool = False) -> int:
    pdfs = sorted(glob.glob(os.path.join(BOOKS_DIR, "**", "*.pdf"), recursive=True))
    if not pdfs:
        print(f"No hay PDFs en {BOOKS_DIR}. Mete tus libros ahí y reintenta.")
        return 0
    col = _coleccion(reset=reset)
    total = 0
    for ruta in pdfs:
        nombre = os.path.basename(ruta)
        print(f"Indexando: {nombre}")
        docs, ids, metas = [], [], []
        for pagina, texto in _texto_de_pdf(ruta):
            for j, frag in enumerate(_trocear(texto)):
                docs.append(frag)
                ids.append(f"{nombre}:{pagina}:{j}")
                metas.append({"fuente": nombre, "pagina": pagina})
        # Inserta por lotes para no saturar memoria
        for k in range(0, len(docs), 256):
            col.upsert(documents=docs[k:k + 256], ids=ids[k:k + 256], metadatas=metas[k:k + 256])
        total += len(docs)
        print(f"  {len(docs)} fragmentos")
    print(f"Hecho. {total} fragmentos indexados en {RAG_STORE_DIR}")
    return total


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--reset", action="store_true", help="borra el índice y reindexa")
    args = ap.parse_args()
    indexar(reset=args.reset)
