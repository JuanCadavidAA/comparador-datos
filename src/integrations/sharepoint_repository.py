"""
Contactos de la página web (lista InboxCorreos de SharePoint) como DataFrame, con una copia en memoria.

La copia se reutiliza durante BITRIX_CACHE_MINUTES para el mismo periodo, así comparar varias
veces seguidas no vuelve a consultar SharePoint.
"""

import threading
import time
from datetime import datetime

import pandas as pd

from src import config
from src.integrations.sharepoint_client import SharePointListClient


class SharePointRepository:
    def __init__(self, client, cache_minutes=config.BITRIX_CACHE_MINUTES):
        self.client = client
        self.cache_seconds = cache_minutes * 60
        self._cache = {}                    # (desde, hasta) -> (momento, DataFrame, hora)
        self._lock = threading.Lock()

    def contacts(self, start=None, end=None, refresh=False):
        """
        DataFrame con las columnas de la lista (nombres visibles) y la hora en que se trajo.
        Sin fechas, trae la lista completa (igual que exportarla desde SharePoint).
        """
        key = (start, end)
        with self._lock:
            cached = self._cache.get(key)
            if cached and not refresh and time.monotonic() - cached[0] < self.cache_seconds:
                return cached[1], cached[2]
            rows = self.client.items(start, end)
            frame = pd.DataFrame(rows)
            if frame.empty:
                period = f" entre {start:%d/%m/%Y} y {end:%d/%m/%Y}" if start and end else ""
                stats = self.client.last_stats
                newest = stats.get("fecha_max") or stats.get("creado_max")
                hint = f" (el contacto más reciente de la lista es del {newest:%d/%m/%Y})" if newest else ""
                raise ValueError(f"La lista {self.client.list_name} no tiene contactos{period}{hint}")
            fetched = datetime.now().strftime("%H:%M")
            self._cache[key] = (time.monotonic(), frame, fetched)
            return frame, fetched


_repository = None


def get_sharepoint_repository():
    """Repositorio compartido por la app, o None si faltan GRAPH_TENANT_ID / GRAPH_CLIENT_ID / GRAPH_CLIENT_SECRET."""
    global _repository
    if _repository is None and config.GRAPH_TENANT_ID and config.GRAPH_CLIENT_ID and config.GRAPH_CLIENT_SECRET:
        _repository = SharePointRepository(SharePointListClient(
            config.GRAPH_TENANT_ID, config.GRAPH_CLIENT_ID, config.GRAPH_CLIENT_SECRET,
            config.WEB_SITE_URL, config.WEB_LIST_NAME,
        ))
    return _repository
