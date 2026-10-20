"""
Reporte de contactos de Metrocuadrado por conexión directa, con una copia en memoria.

La copia se reutiliza durante BITRIX_CACHE_MINUTES para el mismo rango de fechas, así
comparar varias veces seguidas no vuelve a pedirle el archivo a Metrocuadrado.
"""

import threading
import time
from datetime import datetime

from src.config import BITRIX_CACHE_MINUTES, METRO_CLAVE, METRO_USUARIO
from src.integrations.metrocuadrado_client import MetrocuadradoClient
from src.loaders import read_bytes


class MetrocuadradoRepository:
    def __init__(self, client, cache_minutes=BITRIX_CACHE_MINUTES):
        self.client = client
        self.cache_seconds = cache_minutes * 60
        self._cache = {}                    # (desde, hasta) -> (momento, DataFrame)
        self._lock = threading.Lock()       # una sola descarga a la vez (comparte la sesión)

    def report(self, start, end, refresh=False):
        """DataFrame del reporte (sin encabezado, como el archivo que se sube a mano) y la hora en que se trajo."""
        key = (start, end)
        with self._lock:
            cached = self._cache.get(key)
            if cached and not refresh and time.monotonic() - cached[0] < self.cache_seconds:
                return cached[1], cached[2]
            content, filename = self.client.download_report(start, end)
            frame = read_bytes(content, filename, "Metrocuadrado", header=None)
            fetched = datetime.now().strftime("%H:%M")
            self._cache[key] = (time.monotonic(), frame, fetched)
            return frame, fetched


_repository = None


def get_metrocuadrado_repository():
    """Repositorio compartido por la app, o None si no hay METRO_USUARIO / METRO_CLAVE en .env."""
    global _repository
    if _repository is None and METRO_USUARIO and METRO_CLAVE:
        _repository = MetrocuadradoRepository(MetrocuadradoClient(METRO_USUARIO, METRO_CLAVE))
    return _repository
