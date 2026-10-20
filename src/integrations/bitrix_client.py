"""
Cliente HTTP para la API REST de Bitrix24 (webhook entrante).

Para traer decenas de miles de registros rápido se usa el método `batch`:
cada petición ejecuta 50 consultas de 50 registros (2.500 registros) encadenadas por ID.
"""

import logging
import time
from urllib.parse import quote

import requests

logger = logging.getLogger("comparador.bitrix")

PAGE_SIZE = 50          # Bitrix devuelve máximo 50 registros por consulta
BATCH_SIZE = 50         # máximo 50 consultas por petición batch
RETRYABLE_ERRORS = {"QUERY_LIMIT_EXCEEDED", "OPERATION_TIME_LIMIT", "INTERNAL_SERVER_ERROR"}


class BitrixError(Exception):
    """Error al comunicarse con Bitrix (red, permisos, límites, etc.)."""

    def __init__(self, message, code=None):
        super().__init__(message)
        self.code = code


def _build_query(order, filters, select):
    """Arma la query string que espera Bitrix dentro de un comando batch."""
    parts = [f"order[{key}]={quote(str(value), safe='')}" for key, value in order.items()]
    parts += [f"filter[{key}]={quote(str(value), safe='')}" for key, value in filters.items()]
    parts += [f"select[]={quote(field, safe='')}" for field in select]
    return "&".join(parts)


class BitrixClient:
    def __init__(self, webhook_url, session=None, timeout=90, max_retries=5, sleep=time.sleep):
        self.base_url = webhook_url.rstrip("/") + "/"
        self.session = session or requests.Session()
        self.timeout = timeout
        self.max_retries = max_retries
        self._sleep = sleep

    # =========================
    # LLAMADA SIMPLE
    # =========================
    def call(self, method, params=None):
        """Llama un método REST y devuelve la respuesta JSON completa. Reintenta si Bitrix pide esperar."""
        url = f"{self.base_url}{method}.json"

        for attempt in range(self.max_retries):
            try:
                response = self.session.post(url, json=params or {}, timeout=self.timeout)
            except requests.RequestException as exc:
                if attempt == self.max_retries - 1:
                    raise BitrixError(f"No se pudo conectar con Bitrix: {exc}") from exc
                self._sleep(2 ** attempt)
                continue

            try:
                data = response.json()
            except ValueError:
                data = {}

            error = data.get("error")
            if response.status_code == 503 or error in RETRYABLE_ERRORS:
                logger.warning("Bitrix pidió esperar (%s). Reintento %s", error or 503, attempt + 1)
                self._sleep(2 ** attempt)
                continue

            if error:
                raise BitrixError(f"{error}: {data.get('error_description', '')}".strip(": "), code=error)

            if response.status_code >= 400:
                raise BitrixError(f"Bitrix respondió HTTP {response.status_code}")

            return data

        raise BitrixError("Bitrix no respondió después de varios intentos (límite de consultas)")

    # =========================
    # LISTADO COMPLETO
    # =========================
    def list_all(self, method, select, filters=None):
        """
        Trae TODOS los registros de un método *.list, ordenados por ID.

        Cada comando del batch pide los 50 registros siguientes al último ID del comando anterior.
        Importante: si una página viene incompleta, la referencia al registro 50 queda vacía y
        Bitrix ignora el filtro en los comandos siguientes (vuelve a empezar desde el principio).
        Por eso se corta en la primera página incompleta y se descarta el resto del lote.
        """
        filters = dict(filters or {})
        base_query = _build_query({"ID": "ASC"}, filters, select)
        records = []
        last_id = 0

        while True:
            commands = {}
            for i in range(BATCH_SIZE):
                after = str(last_id) if i == 0 else f"$result[c{i - 1}][{PAGE_SIZE - 1}][ID]"
                commands[f"c{i}"] = f"{method}?{base_query}&filter[>ID]={after}&start=-1"

            data = self.call("batch", {"halt": 0, "cmd": commands})
            result = data.get("result", {})
            pages = result.get("result") or {}
            errors = result.get("result_error") or {}

            for i in range(BATCH_SIZE):
                key = f"c{i}"
                if key in errors:
                    detail = errors[key]
                    raise BitrixError(f"Error en {method}: {detail.get('error_description', detail)}",
                                      code=detail.get("error"))

                page = pages.get(key)
                if page is None:
                    raise BitrixError(f"Respuesta inesperada de Bitrix en {method} (falta {key})")

                records.extend(page)

                if len(page) < PAGE_SIZE:
                    logger.info("%s: %s registros descargados", method, len(records))
                    return records

                last_id = int(page[-1]["ID"])

            logger.info("%s: %s registros descargados...", method, len(records))

    def list_users(self):
        """
        Devuelve {ID: "Nombre Apellido"} de todos los usuarios (activos e inactivos).
        Requiere que el webhook tenga el permiso "Usuarios" (user o user_brief).
        """
        users = {}
        for active in (True, False):
            start = 0
            while start is not None:
                data = self.call("user.get", {"FILTER": {"ACTIVE": active}, "start": start})
                for user in data.get("result", []):
                    name = " ".join(filter(None, [user.get("NAME"), user.get("LAST_NAME")])).strip()
                    users[str(user["ID"])] = name or user.get("EMAIL") or f"Usuario {user['ID']}"
                start = data.get("next")
        return users
