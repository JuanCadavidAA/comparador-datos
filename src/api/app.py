"""Construcción de la aplicación FastAPI: middleware, manejo de errores, archivos estáticos y rutas."""

import logging

from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse
from fastapi.staticfiles import StaticFiles

from src.api.routes import router
from src.config import STATIC_DIR
from src.integrations.bitrix_client import BitrixError
from src.integrations.metrocuadrado_client import MetrocuadradoError
from src.integrations.sharepoint_client import SharePointError

logger = logging.getLogger("comparador")

# Muestra en la consola de uvicorn el avance de las descargas de Bitrix
if not logger.handlers:
    _handler = logging.StreamHandler()
    _handler.setFormatter(logging.Formatter("%(asctime)s %(levelname)s %(name)s: %(message)s", "%H:%M:%S"))
    logger.addHandler(_handler)
    logger.setLevel(logging.INFO)

NO_CACHE_HEADERS = {
    "Cache-Control": "no-cache, no-store, must-revalidate",
    "Pragma": "no-cache",
    "Expires": "0",
}


def _error(status_code, message):
    return JSONResponse(status_code=status_code, content={"success": False, "error": message})


def create_app():
    app = FastAPI(title="Radar de Leads - Alberto Álvarez S.A.")

    @app.middleware("http")
    async def no_cache(request: Request, call_next):
        """Obliga al navegador a pedir siempre la versión más reciente de HTML/JS/CSS."""
        response = await call_next(request)
        response.headers.update(NO_CACHE_HEADERS)
        return response

    @app.exception_handler(ValueError)
    async def handle_data_error(request: Request, exc: ValueError):
        """Errores en los archivos del usuario (columna faltante, archivo ilegible, etc.)."""
        logger.warning("Error en los datos: %s", exc)
        return _error(400, str(exc))

    @app.exception_handler(BitrixError)
    async def handle_bitrix_error(request: Request, exc: BitrixError):
        """Bitrix no respondió, rechazó el webhook o superó el límite de consultas."""
        logger.error("Error consultando Bitrix: %s", exc)
        return _error(502, f"No se pudo consultar Bitrix: {exc}")

    @app.exception_handler(MetrocuadradoError)
    async def handle_metro_error(request: Request, exc: MetrocuadradoError):
        """No se pudo iniciar sesión o descargar el reporte de Metrocuadrado."""
        logger.error("Error consultando Metrocuadrado: %s", exc)
        return _error(502, f"No se pudo traer Metrocuadrado: {str(exc).splitlines()[0]}")

    @app.exception_handler(SharePointError)
    async def handle_sharepoint_error(request: Request, exc: SharePointError):
        """No se pudo leer la lista de la página web en SharePoint."""
        logger.error("Error consultando SharePoint: %s", exc)
        return _error(502, f"No se pudo traer la página web de SharePoint: {exc}")

    @app.exception_handler(Exception)
    async def handle_unexpected_error(request: Request, exc: Exception):
        logger.exception("Error inesperado procesando %s", request.url.path)
        return _error(500, f"Error inesperado: {exc}")

    app.mount("/static", StaticFiles(directory=STATIC_DIR), name="static")
    app.include_router(router)

    return app
