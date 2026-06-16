FROM python:3.12-slim

WORKDIR /app

# Dependencias (núcleo, sin RAG/torch)
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

# Código + frontend (incluye face/ con el modelo 3D y texturas)
COPY . .

ENV PORT=8000
EXPOSE 8000

# El servidor lee $PORT y escucha en 0.0.0.0 (ver app/config.py + app/main.py)
CMD ["python", "-m", "app.main"]
