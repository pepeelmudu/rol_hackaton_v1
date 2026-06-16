"""Arranque del servidor. Uso: python -m app.main"""
import uvicorn
from app.config import SERVER_PORT


def main() -> None:
    print(f"[ROL] Servidor en http://localhost:{SERVER_PORT}  (abre / en el navegador)")
    uvicorn.run("app.ws_server:app", host="0.0.0.0", port=SERVER_PORT, log_level="warning")


if __name__ == "__main__":
    main()
