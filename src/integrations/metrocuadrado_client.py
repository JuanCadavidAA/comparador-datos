"""
Conexión directa con Metrocuadrado (sin navegador).

Metrocuadrado no tiene API, pero su página es un formulario HTML normal:
1. Inicio de sesión con CAS: se lee el formulario de /cas/login, se envía usuario y clave, y el
   servidor deja la cookie de sesión.
2. Reporte de contactos: se lee el formulario "Descargar reporte" de la página de contactos, se
   llenan las fechas y se envía. La respuesta es el Excel.

Los formularios se leen cada vez (no se fijan a mano los nombres de los campos), así que pequeños
cambios en la página no lo rompen. Si algo cambia de verdad, el error lista los formularios que
encontró (solo nombres de campos, nunca valores) para poder ajustarlo.
"""

import logging
import re
import time
import warnings
from datetime import timedelta
from urllib.parse import urljoin, urlsplit

import requests
from lxml import html as lxml_html

logger = logging.getLogger("comparador.metrocuadrado")

LOGIN_URL = ("https://www.metrocuadrado.com/cas/login"
             "?service=https%3A%2F%2Fwww.metrocuadrado.com%2Finmobiliarias%2Flogin%2Fcas")
CONTACTS_URL = "https://www.metrocuadrado.com/inmobiliarias/admin/propertymailregistration/index.do"
USER_AGENT = ("Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
              "(KHTML, like Gecko) Chrome/130.0 Safari/537.36")

DATE_HINT = re.compile(r"fecha|date|desde|hasta|inicio|fin|from|to\b|start|end", re.IGNORECASE)
START_HINT = re.compile(r"desde|inicio|inicial|from|start|ini", re.IGNORECASE)
END_HINT = re.compile(r"hasta|fin|final|to\b|end", re.IGNORECASE)
EXCEL_TYPES = ("spreadsheet", "excel", "ms-excel", "octet-stream", "csv")

# Botón "Descargar" de la ventana del reporte: su data-url es la dirección del Excel y el script
# de la página (propertyMailRegistration.js) le agrega las fechas así:
#     reportxls?startDate=20-09-2026&endDate=20-10-2026      (GET, formato dd-mm-aaaa)
# Si Metrocuadrado lo cambia, se prueban otros nombres y formatos comunes, y solo se acepta una
# combinación si el Excel trae contactos DENTRO de las fechas pedidas.
REPORT_BUTTON_ID = "downloadReportCalendar"
KNOWN_REPORT_PARAMS = ("GET", ("startDate", "endDate"), "%d-%m-%Y")
REPORT_PATH = "/inmobiliarias/admin/propertymailregistration/reportxls"
PARAM_CANDIDATES = [
    ("fechaDesde", "fechaHasta"), ("fechaDesdeReport", "fechaHastaReport"), ("fechaInicio", "fechaFin"),
    ("fechaInicial", "fechaFinal"), ("startDate", "endDate"), ("desde", "hasta"), ("from", "to"),
    ("dateFrom", "dateTo"), ("initDate", "endDate"), ("fechaIni", "fechaFin"),
]
DATE_FORMATS = ["%d-%m-%Y", "%d/%m/%Y", "%Y-%m-%d"]


class MetrocuadradoError(Exception):
    """No se pudo iniciar sesión o descargar el reporte de Metrocuadrado."""


# =========================
# LECTURA DE FORMULARIOS
# =========================
def _parse(page_html, base_url):
    """HTML como árbol, con enlaces absolutos. Una respuesta vacía (p. ej. una redirección) da un árbol vacío."""
    if not page_html or not page_html.strip():
        return lxml_html.fromstring("<html></html>")
    try:
        doc = lxml_html.fromstring(page_html)
    except (ValueError, lxml_html.etree.ParserError):
        return lxml_html.fromstring("<html></html>")
    doc.make_links_absolute(base_url)
    return doc


def _forms(page_html, base_url):
    return _parse(page_html, base_url).forms


def _field_text(element):
    """Texto que identifica un campo: nombre, id, clases, placeholder y la etiqueta que lo rodea."""
    parts = [element.get(a, "") for a in ("name", "id", "class", "placeholder", "aria-label")]
    label = element.getparent()
    if label is not None and label.tag == "label":
        parts.append(label.text_content())
    return " ".join(parts)


def _text_inputs(form):
    return [i for i in form.inputs if i.tag == "input" and (i.get("type") or "text").lower() in ("text", "date", "")]


def describe_forms(page_html, base_url):
    """Resumen de los formularios (acción y nombres de campos, sin valores) para diagnosticar."""
    lines = []
    for n, form in enumerate(_forms(page_html, base_url), 1):
        path = urlsplit(form.action or base_url).path
        fields = [f"{i.get('name') or i.get('id') or '?'}({i.get('type') or i.tag})" for i in form.inputs]
        lines.append(f"formulario {n}: {form.method} {path} campos: {', '.join(fields) or 'ninguno'}")
    return "\n".join(lines) or "la página no tiene formularios"


def _date_format(element):
    """Formato de fecha que usa el campo (por su valor o su placeholder); por defecto dd/mm/aaaa."""
    sample = (element.get("value") or element.get("placeholder") or "").strip().lower()
    if re.match(r"^\d{4}-\d{2}-\d{2}$", sample) or (element.get("type") or "").lower() == "date" \
            or sample.startswith("aaaa") or sample.startswith("yyyy"):
        return "%Y-%m-%d"
    return "%d/%m/%Y"


# =========================
# CLIENTE
# =========================
class MetrocuadradoClient:
    def __init__(self, user, password, session=None, timeout=60, login_url=LOGIN_URL, contacts_url=CONTACTS_URL):
        self.user = user
        self.password = password
        self.timeout = timeout
        self.login_url = login_url
        self.contacts_url = contacts_url
        self.session = session or requests.Session()
        self.report_url = urljoin(contacts_url, REPORT_PATH)
        self.session.headers.setdefault("User-Agent", USER_AGENT)

    # ---------- inicio de sesión ----------
    def _get(self, url):
        try:
            return self.session.get(url, timeout=self.timeout)
        except requests.RequestException as exc:
            raise MetrocuadradoError(f"No hubo conexión con Metrocuadrado ({type(exc).__name__})") from exc

    def _send(self, form, data):
        url = form.action
        try:
            if (form.method or "GET").upper() == "POST":
                return self.session.post(url, data=data, timeout=self.timeout)
            return self.session.get(url, params=data, timeout=self.timeout)
        except requests.RequestException as exc:
            raise MetrocuadradoError(f"No hubo conexión con Metrocuadrado ({type(exc).__name__})") from exc

    @staticmethod
    def _login_form(page_html, base_url):
        for form in _forms(page_html, base_url):
            if any((i.get("type") or "").lower() == "password" for i in form.inputs):
                return form
        return None

    def login(self):
        page = self._get(self.login_url)
        form = self._login_form(page.text, page.url)
        if form is None:
            raise MetrocuadradoError("No se encontró el formulario de inicio de sesión de Metrocuadrado.\n"
                                     + describe_forms(page.text, page.url))

        data = dict(form.form_values())   # incluye los campos ocultos de CAS (execution, _eventId...)
        password_field = next(i for i in form.inputs if (i.get("type") or "").lower() == "password")
        user_field = next((i for i in _text_inputs(form) + [i for i in form.inputs if (i.get("type") or "") == "email"]
                           if i.get("name")), None)
        if user_field is None or not password_field.get("name"):
            raise MetrocuadradoError("El formulario de inicio de sesión cambió.\n" + describe_forms(page.text, page.url))
        data[user_field.get("name")] = self.user
        data[password_field.get("name")] = self.password
        data.setdefault("_eventId", "submit")

        response = self._send(form, data)
        if self._login_form(response.text, response.url) is not None and "/cas/login" in response.url:
            raise MetrocuadradoError("Metrocuadrado no aceptó el usuario o la clave del .env "
                                     "(METRO_USUARIO / METRO_CLAVE).")
        logger.info("Sesión iniciada en Metrocuadrado")

    def _contacts_page(self):
        """Página de contactos; si la sesión no existe o venció, inicia sesión y reintenta una vez."""
        page = self._get(self.contacts_url)
        if self._needs_login(page):
            self.login()
            page = self._get(self.contacts_url)
            if self._needs_login(page):
                raise MetrocuadradoError("Se inició sesión pero Metrocuadrado no muestra la página de contactos. "
                                         "¿La cuenta es de inmobiliaria?")
        return page

    def _needs_login(self, page):
        return "/cas/login" in page.url or self._login_form(page.text, page.url) is not None

    # ---------- reporte ----------
    @staticmethod
    def _report_form(page_html, base_url):
        """El formulario con dos campos de fecha (el de "Descargar reporte")."""
        best = None
        for form in _forms(page_html, base_url):
            dates = [i for i in _text_inputs(form) if i.get("name") and DATE_HINT.search(_field_text(i))]
            if len(dates) < 2:
                continue
            score = len(dates) + (5 if "descargar" in form.text_content().lower() else 0)
            if best is None or score > best[0]:
                best = (score, form, dates)
        return best[1:] if best else (None, None)

    @staticmethod
    def _start_end(dates):
        start = next((d for d in dates if START_HINT.search(_field_text(d))), dates[0])
        end = next((d for d in dates if d is not start and END_HINT.search(_field_text(d))),
                   next(d for d in dates if d is not start))
        return start, end

    # Combinación de parámetros conocida; si deja de funcionar se busca otra y se recuerda
    report_params = KNOWN_REPORT_PARAMS

    def download_report(self, start, end):
        """Excel de contactos entre dos fechas (date). Devuelve (bytes, nombre_de_archivo)."""
        started = time.monotonic()
        direct = self._direct_report(start, end)
        if direct is not None:
            logger.info("Reporte de Metrocuadrado descargado en %.1f s", time.monotonic() - started)
            return direct

        # Respaldo: leer la página de contactos para encontrar el botón (más lento)
        page = self._contacts_page()
        doc = _parse(page.text, page.url)
        button = next(iter(doc.xpath(f"//*[@id='{REPORT_BUTTON_ID}'][@data-url]")), None)
        if button is not None:
            return self._download_from_button(doc, page, button.get("data-url"), start, end)
        return self._download_from_form(page, start, end)

    def _direct_report(self, start, end):
        """
        Camino rápido: pide el Excel directamente a la dirección conocida, sin abrir la página de
        contactos (que es pesada). Si la sesión no existe, inicia sesión y reintenta una vez.
        Devuelve None si no funcionó (y entonces se usa el camino por la página).
        """
        if not self.report_params:
            return None
        for attempt in range(2):
            content, filename, verdict = self._try_report(self.report_url, self.report_params, start, end, None)
            if content is not None and verdict != "fuera":
                return content, filename
            if attempt == 0 and verdict == "sin sesión":
                self.login()
                continue
            break
        logger.info("Metrocuadrado: el camino rápido no funcionó (%s); se revisa la página de contactos", verdict)
        return None

    # ---------- reporte por el botón (data-url) ----------
    def _download_from_button(self, doc, page, url, start, end):
        url = urljoin(page.url, url)
        self.report_url = url
        csrf = next(iter(doc.xpath("//input[@name='_csrf']/@value")), None)
        if self.report_params:
            content, filename, verdict = self._try_report(url, self.report_params, start, end, csrf)
            if content is not None and verdict != "fuera":
                return content, filename
            logger.warning("Metrocuadrado: el reporte no respondió como se esperaba (%s); se buscan otros parámetros",
                           verdict)

        attempts = [(method, names, fmt) for method in ("GET", "POST") for names in PARAM_CANDIDATES
                    for fmt in DATE_FORMATS]
        unverified = None
        self.last_attempts = []
        for params in attempts:
            content, filename, verdict = self._try_report(url, params, start, end, csrf)
            self.last_attempts.append((params, verdict))
            if content is None:
                continue
            if verdict == "ok":
                self.report_params = params
                logger.info("Metrocuadrado: reporte con %s %s=…&%s=… (%s)", params[0], *params[1], params[2])
                return content, filename
            if verdict in ("empty", "sin fecha") and unverified is None:
                unverified = (content, filename, params)

        if unverified:
            # Ninguna combinación trajo contactos para verificar; se usa la primera que devolvió un archivo vacío
            content, filename, params = unverified
            logger.warning("Metrocuadrado: no hay contactos en esas fechas para verificar los parámetros (%s)", params)
            return content, filename
        from collections import Counter

        summary = Counter(verdict for _, verdict in self.last_attempts)
        raise MetrocuadradoError(
            "Metrocuadrado no devolvió un reporte con las fechas pedidas en ninguna de las combinaciones probadas "
            f"({', '.join(f'{v}: {n}' for v, n in summary.items())}).")

    def _try_report(self, url, params, start, end, csrf):
        """Pide el reporte con una combinación. Devuelve (contenido, nombre, veredicto) o (None, None, motivo)."""
        method, (start_name, end_name), fmt = params
        data = {start_name: start.strftime(fmt), end_name: end.strftime(fmt)}
        try:
            headers = {"Referer": self.contacts_url}
            if method == "GET":
                response = self.session.get(url, params=data, timeout=self.timeout, headers=headers)
            else:
                response = self.session.post(url, data={**data, **({"_csrf": csrf} if csrf else {})},
                                             timeout=self.timeout, headers=headers)
        except requests.RequestException:
            return None, None, "red"
        if not self._looks_like_file(response):
            if self._needs_login(response):
                return None, None, "sin sesión"
            kind = (response.headers.get("Content-Type") or "?").split(";")[0]
            return None, None, f"respuesta {response.status_code} {kind}"
        filename = self._filename(response)
        return response.content, filename, check_report_dates(response.content, filename, start, end)

    # ---------- reporte por formulario (respaldo) ----------
    def _download_from_form(self, page, start, end):
        form, dates = self._report_form(page.text, page.url)
        if form is None:
            raise MetrocuadradoError("No se encontró el formulario 'Descargar reporte' en la página de contactos.\n"
                                     + describe_forms(page.text, page.url))

        start_field, end_field = self._start_end(dates)
        data = dict(form.form_values())
        data[start_field.get("name")] = start.strftime(_date_format(start_field))
        data[end_field.get("name")] = end.strftime(_date_format(end_field))
        button = next((b for b in form.xpath(".//button|.//input[@type='submit']")
                       if b.get("name") and "descargar" in (b.text_content() + (b.get("value") or "")).lower()), None)
        if button is not None:
            data[button.get("name")] = button.get("value") or ""

        logger.info("Descargando reporte de Metrocuadrado %s a %s", start, end)
        response = self._send(form, data)
        return self._as_file(response, page)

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

    def _as_file(self, response, page):
        kind = (response.headers.get("Content-Type") or "").lower()
        if not self._looks_like_file(response):
            if self._needs_login(response):
                raise MetrocuadradoError("La sesión de Metrocuadrado se cerró durante la descarga; intenta de nuevo.")
            raise MetrocuadradoError(
                f"Metrocuadrado no devolvió un archivo (respuesta {response.status_code}, {kind or 'sin tipo'}).\n"
                + describe_forms(page.text, page.url))
        return response.content, self._filename(response)


# =========================
# VERIFICACIÓN DE FECHAS DEL REPORTE
# =========================
def check_report_dates(content, filename, start, end):
    """
    "ok" si el Excel trae contactos y todos están entre start y end (±1 día por zona horaria),
    "empty" si no trae contactos, "fuera" si trae contactos de otras fechas (el portal ignoró las fechas)
    y "sin fecha" si no tiene columna de fecha.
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
        warnings.simplefilter("ignore")      # fechas con y sin hora: se interpretan una por una
        dates = pd.to_datetime(frame[column], errors="coerce", dayfirst=True, format="mixed").dropna().dt.date
    if dates.empty:
        return "sin fecha"
    low, high = start - timedelta(days=1), end + timedelta(days=1)
    return "ok" if dates.min() >= low and dates.max() <= high else "fuera"


# =========================
# DIAGNÓSTICO DEL BOTÓN DE DESCARGA
# =========================
REPORT_MARKERS = ("fechaDesdeReport", "fechaHastaReport", "ContactsReport", "fecha_campo", "Report", "reporte",
                  "export", "excel", "xls", "download", "descargar")
SKIP_LIBRARIES = ("jquery", "bootstrap", "google", "gtag", "facebook", "hotjar", "moment", "datepicker",
                  "polyfill", "analytics", "recaptcha", "font")
SAFE_ATTRS = ("id", "class", "href", "onclick", "onsubmit", "type", "action", "method", "data-url", "data-action",
              "data-target", "data-toggle", "data-dismiss", "name", "for")


def _snippets(code, markers, context=4, limit=120):
    """Líneas de código JavaScript alrededor de las palabras clave (código de la página, no datos)."""
    lines = code.splitlines()
    if len(lines) < 5 and len(code) > 2000:          # código minificado en una sola línea: se parte
        lines = re.split(r"(?<=[;{}])", code)
    keep = set()
    for n, line in enumerate(lines):
        if any(m.lower() in line.lower() for m in markers):
            keep.update(range(max(0, n - context), min(len(lines), n + context + 1)))
    return "\n".join(lines[n].rstrip()[:220] for n in sorted(keep)[:limit])


def _describe_element(element, depth=0):
    attrs = {k: v[:160] for k, v in element.attrib.items() if k in SAFE_ATTRS}
    text = ""
    if element.tag in ("button", "a", "h3", "h4", "label") or (element.tag == "input" and element.get("type") in ("submit", "button")):
        text = " «" + " ".join(element.text_content().split())[:60] + "»"
    return f"{'  ' * depth}<{element.tag}> {attrs}{text}"


MODULE_MARKERS = ("downloadReportCalendar", "reportxls", "fechaDesdeReport", "fechaHastaReport")
MAX_MODULES = 60


def _require_modules(client, doc, page_url):
    """Recorre los módulos de require.js de la página (mismo sitio) y devuelve (nombre, código)."""
    host = urlsplit(page_url).netloc
    inline = "\n".join(s.text_content() for s in doc.xpath("//script[not(@src)]"))
    base_urls, queue = [], []

    for script in doc.xpath("//script[@data-main]"):
        main = urljoin(page_url, script.get("data-main"))
        queue.append(main if main.endswith(".js") else main + ".js")
        base_urls.append(main.rsplit("/", 1)[0] + "/")
    for match in re.finditer(r"baseUrl\s*:\s*[\"']([^\"']+)", inline):
        base_urls.append(urljoin(page_url, match.group(1).rstrip("/") + "/"))
    base_urls.append(urljoin(page_url, "/inmobiliarias/js/"))

    def module_urls(code):
        names = []
        for array in re.findall(r"(?:require|requirejs|define)\s*\(\s*(?:[\"'][^\"']*[\"']\s*,\s*)?\[([^\]]*)\]", code):
            names += re.findall(r"[\"']([^\"']+)[\"']", array)
        names += re.findall(r"(?:require|requirejs)\s*\(\s*[\"']([^\"']+)[\"']\s*\)", code)
        for path in re.findall(r"[\"']([\w./-]+)[\"']\s*:\s*[\"']([\w./-]+)[\"']", code):
            names.append(path[1])
        urls = []
        for name in names:
            if name in ("require", "exports", "module") or name.startswith(("http", "//")) or "!" in name:
                continue
            if any(lib in name.lower() for lib in SKIP_LIBRARIES):
                continue
            for base in base_urls[:3]:
                urls.append(urljoin(base, name if name.endswith(".js") else name + ".js"))
        return urls

    queue += module_urls(inline)
    seen, found = set(), []
    while queue and len(seen) < MAX_MODULES:
        url = queue.pop(0)
        if url in seen or urlsplit(url).netloc != host:
            continue
        seen.add(url)
        try:
            response = client.session.get(url, timeout=client.timeout)
        except requests.RequestException:
            continue
        if response.status_code != 200 or "javascript" not in (response.headers.get("Content-Type") or "javascript"):
            continue
        code = response.text
        found.append((urlsplit(url).path, code))
        queue += module_urls(code)
    return found


def diagnose_report_button(client):
    """Muestra cómo descarga la página el reporte: la ventana del reporte, su formulario y el JavaScript."""
    page = client._contacts_page()
    doc = _parse(page.text, page.url)
    parts = []

    # 1. La ventana (modal) del reporte: botones, campos y formularios, con sus atributos (sin valores)
    for modal in doc.xpath("//*[@id='ContactsReportModal']") or doc.xpath("//*[.//*[@id='fechaDesdeReport']][self::form or contains(@class,'modal')]"):
        parts.append("VENTANA DEL REPORTE:")
        for element in modal.iter():
            if not isinstance(element.tag, str):
                continue
            if element.tag in ("form", "button", "a", "input", "select") or element.get("onclick") or element.get("id"):
                parts.append(_describe_element(element, 1))
        break

    # 2. JavaScript que menciona el reporte (en la página y en archivos .js propios, no librerías)
    host = urlsplit(page.url).netloc
    for n, script in enumerate(doc.xpath("//script")):
        src = script.get("src")
        if src:
            src_host = urlsplit(src).netloc
            if any(lib in src.lower() for lib in SKIP_LIBRARIES):
                continue
            if src_host != host and "metrocuadrado" not in src_host and "cloudfront" not in src_host:
                continue
            try:
                code = client.session.get(src, timeout=client.timeout).text
            except requests.RequestException:
                continue
            name = urlsplit(src).netloc + urlsplit(src).path
        else:
            code, name = script.text_content(), f"script en la página #{n + 1}"
        if any(m.lower() in code.lower() for m in ("fechaDesdeReport", "ContactsReport", "fecha_campo", "Report")):
            snippet = _snippets(code, REPORT_MARKERS)
            if snippet.strip():
                parts.append(f"--- {name} ---\n{snippet}")

    # 3. Módulos de require.js (se cargan después de abrir la página, no aparecen como <script>)
    for name, code in _require_modules(client, doc, page.url):
        if any(m in code for m in MODULE_MARKERS):
            parts.append(f"--- módulo {name} ---\n" + _snippets(code, MODULE_MARKERS + ("ajax", "url", "data(", "val()")))

    if not any(p.startswith("---") for p in parts):
        scripts = [urlsplit(s.get("src")).netloc + urlsplit(s.get("src")).path for s in doc.xpath("//script[@src]")]
        parts.append("Ningún script menciona el reporte. Scripts de la página:\n  " + "\n  ".join(scripts))
    return "\n".join(parts) or "No se encontró la ventana del reporte."
