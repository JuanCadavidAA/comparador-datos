"""
Conexión directa con Metrocuadrado (sin navegador).

Metrocuadrado no tiene API; la app hace lo mismo que la página, con peticiones HTTP:
1. Inicio de sesión con CAS: se lee el formulario de /cas/login (incluye campos ocultos como
   "execution"), se envía usuario y clave y el servidor deja la cookie de sesión.
2. Se abre la página de contactos: Metrocuadrado solo entrega el reporte si en esa sesión ya se
   abrió esa página (prepara datos de la inmobiliaria en la sesión).
3. Reporte de contactos: el botón "Descargar" de la página de contactos pide
       reportxls?startDate=20-09-2026&endDate=20-10-2026      (GET, fechas dd-mm-aaaa)
   y la respuesta es el Excel.

La sesión se reutiliza mientras la app esté abierta; si vence, se inicia sesión otra vez.
"""

import logging
import re
import time
import warnings
from datetime import timedelta
from urllib.parse import urljoin

import requests
from lxml import html as lxml_html

logger = logging.getLogger("comparador.metrocuadrado")

LOGIN_URL = ("https://www.metrocuadrado.com/cas/login"
             "?service=https%3A%2F%2Fwww.metrocuadrado.com%2Finmobiliarias%2Flogin%2Fcas")
CONTACTS_URL = "https://www.metrocuadrado.com/inmobiliarias/admin/propertymailregistration/index.do"
REPORT_PATH = "/inmobiliarias/admin/propertymailregistration/reportxls"
REPORT_PARAMS = ("startDate", "endDate")
REPORT_DATE_FORMAT = "%d-%m-%Y"
USER_AGENT = ("Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
              "(KHTML, like Gecko) Chrome/130.0 Safari/537.36")
EXCEL_TYPES = ("spreadsheet", "excel", "ms-excel", "octet-stream", "csv")


class MetrocuadradoError(Exception):
    """No se pudo iniciar sesión o descargar el reporte de Metrocuadrado."""


def _parse(page_html, base_url):
    """HTML como árbol con enlaces absolutos. Una respuesta vacía (p. ej. una redirección) da un árbol vacío."""
    if not page_html or not page_html.strip():
        return lxml_html.fromstring("<html></html>")
    try:
        doc = lxml_html.fromstring(page_html)
    except (ValueError, lxml_html.etree.ParserError):
        return lxml_html.fromstring("<html></html>")
    doc.make_links_absolute(base_url)
    return doc


def _login_form(page_html, base_url):
    """El formulario que tiene un campo de contraseña (el de CAS), o None."""
    for form in _parse(page_html, base_url).forms:
        if any((field.get("type") or "").lower() == "password" for field in form.inputs):
            return form
    return None


class MetrocuadradoClient:
    def __init__(self, user, password, session=None, timeout=60, login_url=LOGIN_URL, contacts_url=CONTACTS_URL):
        self.user = user
        self.password = password
        self.timeout = timeout
        self.login_url = login_url
        self.contacts_url = contacts_url
        self.report_url = urljoin(contacts_url, REPORT_PATH)
        self.session = session or requests.Session()
        self.session.headers.setdefault("User-Agent", USER_AGENT)
        self._contacts_opened = False   # ¿ya se abrió la página de contactos en esta sesión?

    # ---------- peticiones ----------
    def _request(self, method, url, **kwargs):
        try:
            return self.session.request(method, url, timeout=self.timeout, **kwargs)
        except requests.RequestException as exc:
            raise MetrocuadradoError(f"No hubo conexión con Metrocuadrado ({type(exc).__name__})") from exc

    # ---------- inicio de sesión ----------
    def login(self):
        page = self._request("GET", self.login_url)
        form = _login_form(page.text, page.url)
        if form is None:
            raise MetrocuadradoError("No se encontró el formulario de inicio de sesión de Metrocuadrado.")

        data = dict(form.form_values())          # campos ocultos de CAS (execution, _eventId...)
        password_field = next(f for f in form.inputs if (f.get("type") or "").lower() == "password")
        user_field = next((f for f in form.inputs if f.get("name")
                           and (f.get("type") or "text").lower() in ("text", "email")), None)
        if user_field is None or not password_field.get("name"):
            raise MetrocuadradoError("El formulario de inicio de sesión de Metrocuadrado cambió.")
        data[user_field.get("name")] = self.user
        data[password_field.get("name")] = self.password
        data.setdefault("_eventId", "submit")

        response = self._request("POST", form.action, data=data)
        if "/cas/login" in response.url and _login_form(response.text, response.url) is not None:
            raise MetrocuadradoError("Metrocuadrado no aceptó el usuario o la clave del .env "
                                     "(METRO_USUARIO / METRO_CLAVE).")
        self._contacts_opened = False
        logger.info("Sesión iniciada en Metrocuadrado")

    def _open_contacts_page(self):
        """Abre la página de contactos (requisito de Metrocuadrado antes de pedir el reporte)."""
        page = self._request("GET", self.contacts_url)
        if self._needs_login(page):
            self.login()
            page = self._request("GET", self.contacts_url)
            if self._needs_login(page):
                raise MetrocuadradoError("Se inició sesión pero Metrocuadrado no muestra la página de contactos. "
                                         "¿La cuenta es de inmobiliaria?")
        self._contacts_opened = True

    @staticmethod
    def _needs_login(response):
        return "/cas/login" in response.url or _login_form(response.text, response.url) is not None

    # ---------- reporte ----------
    def download_report(self, start, end):
        """Excel de contactos entre dos fechas (date). Devuelve (bytes, nombre_de_archivo)."""
        started = time.monotonic()
        params = {REPORT_PARAMS[0]: start.strftime(REPORT_DATE_FORMAT),
                  REPORT_PARAMS[1]: end.strftime(REPORT_DATE_FORMAT)}

        if not self._contacts_opened:
            self._open_contacts_page()          # inicia sesión si hace falta

        for attempt in range(2):                 # si la sesión venció entre tanto: volver a entrar una vez
            response = self._request("GET", self.report_url, params=params, headers={"Referer": self.contacts_url})
            if self._looks_like_file(response):
                if check_report_dates(response.content, self._filename(response), start, end) == "fuera":
                    raise MetrocuadradoError("Metrocuadrado devolvió contactos fuera de las fechas pedidas; "
                                             "es posible que haya cambiado el reporte.")
                logger.info("Reporte de Metrocuadrado descargado en %.1f s", time.monotonic() - started)
                return response.content, self._filename(response)
            if attempt == 0:
                self._contacts_opened = False
                self._open_contacts_page()
                continue
            break

        kind = (response.headers.get("Content-Type") or "sin tipo").split(";")[0]
        raise MetrocuadradoError(f"Metrocuadrado no devolvió el reporte (respuesta {response.status_code}, {kind}). "
                                 "Es posible que haya cambiado la página de contactos.")

    @staticmethod
    def _looks_like_file(response):
        kind = (response.headers.get("Content-Type") or "").lower()
        disposition = (response.headers.get("Content-Disposition") or "").lower()
        content = response.content or b""
        is_file = ("attachment" in disposition or any(t in kind for t in EXCEL_TYPES)
                   or content[:2] == b"PK" or content[:4] == b"\xd0\xcf\x11\xe0")
        return response.status_code < 400 and is_file and "/cas/login" not in response.url

    @staticmethod
    def _filename(response):
        disposition = response.headers.get("Content-Disposition") or ""
        match = re.search(r'filename\*?=(?:UTF-8\'\')?"?([^";]+)', disposition)
        return match.group(1) if match else "contactos_recibidos.xlsx"


def check_report_dates(content, filename, start, end):
    """
    "ok" si el Excel trae contactos y todos están entre start y end (±1 día por zona horaria),
    "empty" si no trae contactos, "fuera" si trae contactos de otras fechas y "sin fecha" si no
    tiene columna de fecha.
    """
    import pandas as pd

    from src.loaders import read_bytes
    from src.sources.portals import promote_header

    try:
        frame = promote_header(read_bytes(content, filename, "Metrocuadrado", header=None))
    except ValueError:
        return "sin fecha"
    if frame is None:
        return "sin fecha"
    if frame.dropna(how="all").empty:
        return "empty"
    column = next((c for c in frame.columns if str(c).strip().lower().startswith("fecha")), None)
    if column is None:
        return "sin fecha"
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")          # fechas con y sin hora: se interpretan una por una
        dates = pd.to_datetime(frame[column], errors="coerce", dayfirst=True, format="mixed").dropna().dt.date
    if dates.empty:
        return "sin fecha"
    low, high = start - timedelta(days=1), end + timedelta(days=1)
    return "ok" if dates.min() >= low and dates.max() <= high else "fuera"
