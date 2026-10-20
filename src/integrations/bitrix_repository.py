"""
Datos de Bitrix obtenidos por API, con el mismo formato que los archivos exportados
(así los procesadores de src/sources/bitrix.py funcionan igual con API o con archivo).

Como la descarga completa tarda (~2 minutos la primera vez), los datos se guardan en
memoria durante BITRIX_CACHE_MINUTES. La vista previa y las descargas reutilizan la caché.
"""

import logging
import threading
import time
from datetime import datetime, timedelta, timezone

import pandas as pd

from src.config import (
    BITRIX_CACHE_MINUTES,
    BITRIX_WEBHOOK_URL,
    CONTACT_BSUID_FIELD,
    CONTACT_MAIN_PHONE_FIELD,
    CONTACT_USERNAME_FIELD,
    LEAD_BSUID_FIELD,
    LEAD_PORTAL_FIELDS,
    LEAD_USERNAME_FIELD,
)
from src.integrations.bitrix_client import BitrixClient, BitrixError

logger = logging.getLogger("comparador.bitrix")

COLOMBIA_TZ = timezone(timedelta(hours=-5))

LEAD_SELECT = ["ID", "PHONE", "DATE_CREATE", "ASSIGNED_BY_ID", LEAD_BSUID_FIELD, LEAD_USERNAME_FIELD, *LEAD_PORTAL_FIELDS]
CONTACT_SELECT = ["ID", "PHONE", CONTACT_MAIN_PHONE_FIELD, CONTACT_BSUID_FIELD, CONTACT_USERNAME_FIELD]
ONLY_WITH_PHONE = {"HAS_PHONE": "Y"}

# Prospectos que sirven para cruzar: con teléfono, con BSUID o con @usuario.
# Bitrix no permite "O" entre filtros en un listado, así que se descargan por separado y se unen.
LEAD_FILTERS = [ONLY_WITH_PHONE, {f"!{LEAD_BSUID_FIELD}": ""}, {f"!{LEAD_USERNAME_FIELD}": ""}]
# Todos los contactos con BSUID o @usuario también tienen teléfono (verificado en oct. 2026).
CONTACT_FILTERS = [ONLY_WITH_PHONE]

BSUID_COLUMN = "BSUID"
USERNAME_COLUMN = "Usuario de WhatsApp"
PORTAL_COLUMN = "Portal / Medio"


def fetch_records(client, method, select, filter_sets):
    """Une los resultados de varios filtros, sin repetir registros, ordenados por ID."""
    by_id = {}
    for filters in filter_sets:
        for record in client.list_all(method, select, filters):
            by_id[record["ID"]] = record
    return sorted(by_id.values(), key=lambda r: int(r["ID"]))


def fetch_leads(client):
    return fetch_records(client, "crm.lead.list", LEAD_SELECT, LEAD_FILTERS)


def fetch_contacts(client):
    return fetch_records(client, "crm.contact.list", CONTACT_SELECT, CONTACT_FILTERS)


def fetch_portal_names(client):
    """Opciones de los campos de lista 'Portal / Medio': {campo: {ID: nombre}}."""
    fields = client.call("crm.lead.fields").get("result", {})
    return {
        field: {str(item["ID"]): item["VALUE"] for item in fields.get(field, {}).get("items", [])}
        for field in LEAD_PORTAL_FIELDS
    }


# =========================
# CONVERSIÓN A DATAFRAME
# =========================
def _format_date(value):
    """'2025-04-29T03:30:01+03:00' -> '2025-04-28 19:30:01' (hora de Colombia)."""
    if not value:
        return None
    try:
        return datetime.fromisoformat(value).astimezone(COLOMBIA_TZ).strftime("%Y-%m-%d %H:%M:%S")
    except ValueError:
        return value


def _phones(record):
    return [p["VALUE"] for p in record.get("PHONE") or [] if p.get("VALUE")]


def _vendor_name(user_id, users):
    if not user_id:
        return None
    return users.get(str(user_id)) or f"Usuario {user_id}"


LEAD_COLUMNS = ["ID", "Teléfono", "Creado", "Persona responsable", BSUID_COLUMN, USERNAME_COLUMN, PORTAL_COLUMN]


def _portal_name(lead, portal_names):
    """Nombre del 'Portal / Medio' del prospecto (los campos de lista vienen como ID numérico)."""
    for field in LEAD_PORTAL_FIELDS:
        value = lead.get(field)
        if isinstance(value, list):
            value = value[0] if value else None
        if value not in (None, "", 0, "0", False):
            return portal_names.get(field, {}).get(str(value), str(value))
    return None


def leads_to_frame(leads, users, portal_names=None):
    """
    Columnas del Excel de Bitrix Prospectos + BSUID, @usuario y Portal / Medio.
    Un registro por teléfono; los prospectos sin teléfono (solo WhatsApp) quedan con una fila vacía de teléfono.
    portal_names: {campo: {ID de la opción: nombre}} para traducir los campos de lista.
    """
    portal_names = portal_names or {}
    rows = [
        {
            "ID": lead["ID"],
            "Teléfono": phone,
            "Creado": _format_date(lead.get("DATE_CREATE")),
            "Persona responsable": _vendor_name(lead.get("ASSIGNED_BY_ID"), users),
            BSUID_COLUMN: lead.get(LEAD_BSUID_FIELD) or None,
            USERNAME_COLUMN: lead.get(LEAD_USERNAME_FIELD) or None,
            PORTAL_COLUMN: _portal_name(lead, portal_names),
        }
        for lead in leads
        for phone in (_phones(lead) or [None])
    ]
    return pd.DataFrame(rows, columns=LEAD_COLUMNS)


def contacts_to_frame(contacts):
    """Un registro por contacto: ID, teléfono principal (UF_CRM_TE0), BSUID, @usuario y sus teléfonos en columnas."""
    rows = []
    for contact in contacts:
        row = {
            "ID": contact["ID"],
            CONTACT_MAIN_PHONE_FIELD: contact.get(CONTACT_MAIN_PHONE_FIELD) or None,
            BSUID_COLUMN: contact.get(CONTACT_BSUID_FIELD) or None,
            USERNAME_COLUMN: contact.get(CONTACT_USERNAME_FIELD) or None,
        }
        for i, phone in enumerate(_phones(contact), start=1):
            row[f"Teléfono {i}"] = phone
        rows.append(row)

    base = ["ID", CONTACT_MAIN_PHONE_FIELD, BSUID_COLUMN, USERNAME_COLUMN, "Teléfono 1"]
    frame = pd.DataFrame(rows)
    return pd.DataFrame(columns=base) if frame.empty else frame.reindex(columns=list(dict.fromkeys(base + list(frame.columns))))


# =========================
# REPOSITORIO CON CACHÉ
# =========================
class BitrixRepository:
    def __init__(self, client, cache_minutes=BITRIX_CACHE_MINUTES, clock=time.time):
        self.client = client
        self.cache_seconds = cache_minutes * 60
        self._clock = clock
        self._cache = {}                 # nombre -> (timestamp, DataFrame)
        self._lock = threading.Lock()    # evita dos descargas completas al mismo tiempo

    def _cached(self, name, loader, refresh):
        with self._lock:
            entry = self._cache.get(name)
            if entry and not refresh and self._clock() - entry[0] < self.cache_seconds:
                return entry[1]

            started = time.monotonic()
            frame = loader()
            logger.info("Bitrix %s: %s filas en %.1f s", name, len(frame), time.monotonic() - started)
            self._cache[name] = (self._clock(), frame)
            return frame

    def _users(self):
        try:
            return self.client.list_users()
        except BitrixError as exc:
            logger.warning("No se pudieron leer los nombres de usuarios (%s). Se mostrará el ID.", exc)
            return {}

    def _portal_names(self):
        try:
            return fetch_portal_names(self.client)
        except BitrixError as exc:
            logger.warning("No se pudieron leer las opciones de 'Portal / Medio' (%s).", exc)
            return {}

    def prospects(self, refresh=False):
        def load():
            return leads_to_frame(fetch_leads(self.client), self._users(), self._portal_names())
        return self._cached("prospectos", load, refresh)

    def contacts(self, refresh=False):
        def load():
            return contacts_to_frame(fetch_contacts(self.client))
        return self._cached("contactos", load, refresh)

    def fetched_at(self, name):
        """Hora (Colombia) de la última descarga de un conjunto de datos, o None."""
        entry = self._cache.get(name)
        if not entry:
            return None
        return datetime.fromtimestamp(entry[0], COLOMBIA_TZ).strftime("%Y-%m-%d %H:%M")

    def status(self):
        info = {}
        for name in ("prospectos", "contactos"):
            entry = self._cache.get(name)
            info[name] = {"filas": len(entry[1]), "actualizado": self.fetched_at(name)} if entry else None
        return info


# =========================
# INSTANCIA ÚNICA
# =========================
_repository = None


def get_bitrix_repository():
    """Repositorio compartido por toda la app, o None si no hay webhook configurado en .env."""
    global _repository
    if _repository is None and BITRIX_WEBHOOK_URL:
        _repository = BitrixRepository(BitrixClient(BITRIX_WEBHOOK_URL))
    return _repository
