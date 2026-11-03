"""
Lectura de una lista de SharePoint con Microsoft Graph (la API oficial de Microsoft).

Se usa para la lista InboxCorreos, donde llegan los contactos de la página web.
La aplicación registrada en Entra ID tiene el permiso Sites.Selected con rol de solo lectura
sobre ese sitio: puede leer la lista, nada más.

Flujo:
1. Token de aplicación (client credentials) con el tenant, el ID de la aplicación y el secreto.
2. ID del sitio a partir de su URL.
3. ID de la lista a partir de su nombre, y los nombres visibles de sus columnas.
4. Elementos de la lista (con paginación), filtrados por fecha de creación.
"""

import logging
import time
from datetime import datetime, timedelta, timezone
from urllib.parse import urlsplit

import requests

logger = logging.getLogger("comparador.sharepoint")

GRAPH_URL = "https://graph.microsoft.com/v1.0"
TOKEN_URL = "https://login.microsoftonline.com/{tenant}/oauth2/v2.0/token"
PAGE_SIZE = 999                       # máximo que acepta Graph por página
COLOMBIA = timezone(timedelta(hours=-5))
TOKEN_MARGIN_SECONDS = 120            # se renueva el token un poco antes de que venza

# Columnas internas de SharePoint que no aportan nada al cruce
HIDDEN_FIELDS = {"@odata.etag", "ContentType", "Attachments", "Edit", "LinkTitleNoMenu", "LinkTitle",
                 "ItemChildCount", "FolderChildCount", "_UIVersionString", "_ComplianceFlags",
                 "_ComplianceTag", "_ComplianceTagWrittenTime", "_ComplianceTagUserId", "AppAuthorLookupId",
                 "AppEditorLookupId", "AuthorLookupId", "EditorLookupId", "DocIcon", "_ColorTag"}


class SharePointError(Exception):
    """No se pudo leer la lista de SharePoint (credenciales, permisos o red)."""


def _graph_error(response):
    """Mensaje claro según el error que devuelva Microsoft."""
    try:
        body = response.json()
        detail = body.get("error_description") or body.get("error", {}).get("message") or ""
        code = body.get("error", {}).get("code") if isinstance(body.get("error"), dict) else body.get("error")
    except ValueError:
        detail, code = response.text[:200], None
    first_line = str(detail).splitlines()[0] if detail else ""

    if response.status_code == 401 or code in ("invalid_client", "unauthorized_client"):
        return ("Microsoft rechazó las credenciales de la aplicación (GRAPH_TENANT_ID, GRAPH_CLIENT_ID o "
                f"GRAPH_CLIENT_SECRET). Revisa que estén bien copiadas y que el secreto no haya vencido. {first_line}")
    if response.status_code == 403:
        return ("La aplicación no tiene permiso sobre el sitio de SharePoint. TI debe autorizarla con rol 'read' "
                f"en ese sitio (Sites.Selected). {first_line}")
    if response.status_code == 404:
        return f"No se encontró el sitio o la lista en SharePoint. {first_line}"
    return f"SharePoint respondió con un error ({response.status_code}). {first_line}"


class SharePointListClient:
    def __init__(self, tenant_id, client_id, client_secret, site_url, list_name,
                 session=None, timeout=60, clock=time.monotonic, date_column="Fecha"):
        self.tenant_id = tenant_id
        self.client_id = client_id
        self.client_secret = client_secret
        self.site_url = site_url.rstrip("/")
        self.list_name = list_name
        self.date_column = date_column
        self.last_stats = {}
        self.session = session or requests.Session()
        self.timeout = timeout
        self.clock = clock
        self._token = None
        self._token_expires = 0
        self._site_id = None
        self._list_id = None
        self._columns = None

    # ---------- autenticación ----------
    def _access_token(self):
        if self._token and self.clock() < self._token_expires:
            return self._token
        try:
            response = self.session.post(
                TOKEN_URL.format(tenant=self.tenant_id),
                data={
                    "client_id": self.client_id,
                    "client_secret": self.client_secret,
                    "scope": "https://graph.microsoft.com/.default",
                    "grant_type": "client_credentials",
                },
                timeout=self.timeout,
            )
        except requests.RequestException as exc:
            raise SharePointError(f"No hubo conexión con Microsoft ({type(exc).__name__})") from exc
        if response.status_code != 200:
            raise SharePointError(_graph_error(response))
        body = response.json()
        self._token = body["access_token"]
        self._token_expires = self.clock() + int(body.get("expires_in", 3600)) - TOKEN_MARGIN_SECONDS
        return self._token

    def _get(self, url, params=None):
        try:
            response = self.session.get(
                url if url.startswith("http") else GRAPH_URL + url,
                params=params,
                headers={"Authorization": f"Bearer {self._access_token()}", "Accept": "application/json"},
                timeout=self.timeout,
            )
        except requests.RequestException as exc:
            raise SharePointError(f"No hubo conexión con Microsoft Graph ({type(exc).__name__})") from exc
        if response.status_code != 200:
            raise SharePointError(_graph_error(response))
        return response.json()

    # ---------- sitio, lista y columnas ----------
    def site_id(self):
        if self._site_id is None:
            parts = urlsplit(self.site_url)
            self._site_id = self._get(f"/sites/{parts.netloc}:{parts.path or '/'}", {"$select": "id"})["id"]
        return self._site_id

    def list_id(self):
        if self._list_id is None:
            lists = self._get(f"/sites/{self.site_id()}/lists", {"$select": "id,displayName,name"})["value"]
            wanted = self.list_name.strip().lower()
            match = next((item for item in lists
                          if wanted in (str(item.get("displayName", "")).lower(), str(item.get("name", "")).lower())),
                         None)
            if match is None:
                names = ", ".join(sorted(str(item.get("displayName")) for item in lists)) or "ninguna"
                raise SharePointError(f"No se encontró la lista '{self.list_name}' en el sitio. Listas visibles: {names}")
            self._list_id = match["id"]
        return self._list_id

    def columns(self):
        """{nombre interno: nombre visible} de las columnas de la lista."""
        if self._columns is None:
            data = self._get(f"/sites/{self.site_id()}/lists/{self.list_id()}/columns",
                             {"$select": "name,displayName"})
            self._columns = {column["name"]: column.get("displayName") or column["name"]
                             for column in data.get("value", [])}
        return self._columns

    # ---------- elementos ----------
    def items(self, start=None, end=None):
        """
        Elementos de la lista como diccionarios {nombre visible: valor}, más "Creado".

        start/end (date) filtran por la columna de fecha de la lista (date_column, "Fecha": cuándo
        llegó el correo) y, si una fila no la tiene, por la fecha en que se creó la fila. Ambos
        extremos incluidos, en hora de Colombia. self.last_stats resume lo que se leyó (sin datos).
        """
        columns = self.columns()
        date_key = next((key for key, name in columns.items()
                         if str(name).strip().lower() == self.date_column.lower()), None)
        url = f"/sites/{self.site_id()}/lists/{self.list_id()}/items"
        params = {"$expand": "fields", "$top": PAGE_SIZE}
        rows, pages, total = [], 0, 0
        dates, created_dates = [], []
        started = time.monotonic()

        while url:
            data = self._get(url, params)
            params = None                    # la siguiente página ya trae sus parámetros en el enlace
            pages += 1
            for item in data.get("value", []):
                total += 1
                fields = item.get("fields", {})
                created = _parse_datetime(item.get("createdDateTime"))
                when = _parse_any_date(fields.get(date_key)) if date_key else None
                if when:
                    dates.append(when)
                if created:
                    created_dates.append(created.date())
                day = when or (created.date() if created else None)
                if day and ((start and day < start) or (end and day > end)):
                    continue
                row = {columns.get(key, key): value for key, value in fields.items()
                       if key not in HIDDEN_FIELDS and not key.startswith("@")}
                row["Creado"] = created.strftime("%Y-%m-%d %H:%M") if created else None
                rows.append(row)
            url = data.get("@odata.nextLink")

        self.last_stats = {
            "total": total, "en_periodo": len(rows), "columna_fecha": columns.get(date_key) if date_key else None,
            "fecha_min": min(dates) if dates else None, "fecha_max": max(dates) if dates else None,
            "creado_min": min(created_dates) if created_dates else None,
            "creado_max": max(created_dates) if created_dates else None,
        }
        logger.info("SharePoint: %s de %s elementos de '%s' en el periodo (%s páginas, %.1f s)",
                    len(rows), total, self.list_name, pages, time.monotonic() - started)
        return rows


def _parse_any_date(value):
    """Fecha de una columna de la lista: ISO de Graph (columna de tipo fecha) o texto tipo 20/10/2026."""
    if not value:
        return None
    parsed = _parse_datetime(str(value))
    if parsed:
        return parsed.date()
    for fmt in ("%d/%m/%Y %H:%M", "%d/%m/%Y %H:%M:%S", "%d/%m/%Y", "%Y-%m-%d %H:%M", "%Y-%m-%d", "%d-%m-%Y"):
        try:
            return datetime.strptime(str(value).strip()[:19], fmt).date()
        except ValueError:
            continue
    return None


def _parse_datetime(value):
    """Fecha de Graph (UTC, ISO 8601) en hora de Colombia."""
    if not value:
        return None
    try:
        return datetime.fromisoformat(value.replace("Z", "+00:00")).astimezone(COLOMBIA)
    except ValueError:
        return None
