"""
Descarga automática de los contactos de los portales (por ahora: Metrocuadrado).

Los portales no tienen API, así que el script abre un navegador y hace los mismos clics que
haría una persona: entra a "Contactos", elige las fechas y descarga el Excel.

Inicio de sesión:
* El usuario y la clave se leen del archivo .env (METRO_USUARIO, METRO_CLAVE), que no se sube
  a Git. Nunca se escriben en el código ni se muestran en pantalla.
* La sesión queda guardada en .navegador/ de este equipo, así que normalmente ni siquiera hace
  falta volver a iniciar sesión.
* Si el portal pide un código o captcha, o no hay clave en .env, el script se detiene para que
  inicies sesión a mano en la ventana del navegador.

Uso (desde la raíz del proyecto, con el venv activo):
    python -m scripts.descargar_portales metro                       # contactos de hoy
    python -m scripts.descargar_portales metro --dias 7              # últimos 7 días
    python -m scripts.descargar_portales metro --desde 2026-10-01 --hasta 2026-10-20
    python -m scripts.descargar_portales metro --edge                # usar Microsoft Edge
    python -m scripts.descargar_portales metro --oculto              # sin mostrar la ventana

El Excel queda en descargas/ (tampoco se sube a Git, porque tiene datos de clientes).
"""

import argparse
import os
import re
import sys
from dataclasses import dataclass
from datetime import date, timedelta
from pathlib import Path

from src.config import BASE_DIR

PROFILE_DIR = BASE_DIR / ".navegador"
DOWNLOAD_DIR = BASE_DIR / "descargas"
TIMEOUT_MS = 30_000
LOGIN_CHECK_MS = 8_000


@dataclass(frozen=True)
class Portal:
    key: str
    name: str
    home_url: str
    contacts_url: str
    user_env: str
    password_env: str


METRO = Portal(
    key="metro",
    name="Metrocuadrado",
    home_url="https://www.metrocuadrado.com/",
    contacts_url="https://www.metrocuadrado.com/inmobiliarias/admin/propertymailregistration/index.do",
    user_env="METRO_USUARIO",
    password_env="METRO_CLAVE",
)
PORTALS = {METRO.key: METRO}


# =========================
# FECHAS Y NOMBRES DE ARCHIVO
# =========================
def date_range(desde=None, hasta=None, dias=None, today=None):
    """Rango de fechas pedido. Sin parámetros: solo hoy."""
    today = today or date.today()
    end = date.fromisoformat(hasta) if hasta else today
    if desde:
        start = date.fromisoformat(desde)
    elif dias:
        start = end - timedelta(days=dias - 1)
    else:
        start = end
    if start > end:
        raise ValueError(f"La fecha inicial ({start}) es posterior a la final ({end})")
    if end > today:
        raise ValueError(f"La fecha final ({end}) es posterior a hoy")
    return start, end


def output_path(portal, start, end, suggested_name="", folder=DOWNLOAD_DIR):
    """descargas/metrocuadrado_2026-10-01_a_2026-10-20.xlsx (con la extensión que mande el portal)."""
    extension = Path(suggested_name).suffix.lower() or ".xlsx"
    period = start.isoformat() if start == end else f"{start.isoformat()}_a_{end.isoformat()}"
    return Path(folder) / f"{portal.name.lower()}_{period}{extension}"


# =========================
# NAVEGADOR
# =========================
def open_browser(playwright, portal, use_edge=False, hidden=False, profile=None):
    """Navegador con la sesión guardada del portal. Si no hay Chromium de Playwright, usa Edge."""
    profile = Path(profile) if profile else PROFILE_DIR / portal.key
    profile.mkdir(parents=True, exist_ok=True)
    # PORTAL_TEST_HEADLESS solo se usa en las pruebas automáticas
    headless = hidden or bool(os.getenv("PORTAL_TEST_HEADLESS"))
    options = {"headless": headless, "accept_downloads": True, "viewport": {"width": 1366, "height": 850}}

    if not use_edge:
        try:
            return playwright.chromium.launch_persistent_context(str(profile), **options)
        except Exception as exc:
            if "Executable doesn't exist" not in str(exc):
                raise
            print("  No está instalado el Chromium de Playwright; se usa Microsoft Edge.")
    return playwright.chromium.launch_persistent_context(str(profile), channel="msedge", **options)


def report_button(page):
    return page.get_by_role("button", name=re.compile(r"Descargar reporte", re.IGNORECASE))


def credentials(portal):
    """Usuario y clave del .env (o None si no están)."""
    user, password = os.getenv(portal.user_env, "").strip(), os.getenv(portal.password_env, "")
    return (user, password) if user and password else None


def go_to_contacts(page, portal, can_ask=True):
    """
    Abre la página de contactos. Si la sesión venció, inicia sesión con el usuario y la clave del
    .env; si eso no basta (código, captcha o clave incorrecta), pide iniciar sesión a mano.
    """
    page.goto(portal.contacts_url)
    if _is_visible(report_button(page), LOGIN_CHECK_MS):
        return

    creds = credentials(portal)
    if creds:
        print("  La sesión venció: iniciando sesión con el usuario del .env...")
        try:
            login(page, portal, *creds)
        except Exception as exc:   # el formulario cambió o tardó demasiado
            print(f"  No se pudo completar el inicio de sesión automático ({type(exc).__name__}).")
        page.goto(portal.contacts_url)
        if _is_visible(report_button(page), TIMEOUT_MS):
            print("  Sesión iniciada.")
            return
        print("  El portal no dejó entrar con el usuario del .env (¿pidió un código o cambió la clave?).")
    else:
        print(f"  No hay {portal.user_env} / {portal.password_env} en el .env.")

    if not can_ask:
        raise RuntimeError("Hace falta iniciar sesión a mano: corre el script sin --oculto una vez.")

    page.goto(portal.home_url)
    print(f"\n  Inicia sesión en {portal.name} en la ventana del navegador"
          " (correo, contraseña y código si lo pide).")
    input("  Cuando hayas entrado, vuelve aquí y presiona Enter... ")

    page.goto(portal.contacts_url)
    if not _is_visible(report_button(page), TIMEOUT_MS):
        raise RuntimeError(f"No se encontró el botón 'Descargar reporte' en {portal.contacts_url}. "
                           "¿La sesión quedó iniciada con una cuenta de inmobiliaria?")


def login(page, portal, user, password):
    """Mismos pasos que la grabación: avatar → usuario → clave → Ingresar → cerrar el aviso."""
    page.goto(portal.home_url)
    user_box = page.get_by_role("textbox", name=re.compile(r"Ingresa correo electr", re.IGNORECASE))
    if not _is_visible(user_box, 2_000):
        avatar = page.locator("pt-avatar").first
        avatar.click()
        if not _is_visible(user_box, 5_000):
            page.locator("pt-avatar slot").first.click(force=True)
    user_box.first.fill(user)
    page.get_by_role("textbox", name=re.compile(r"Ingresa tu contrase", re.IGNORECASE)).first.fill(password)
    page.get_by_role("button", name="Ingresar").first.click()
    user_box.first.wait_for(state="hidden", timeout=TIMEOUT_MS)

    close = page.get_by_role("button", name="✕")
    if _is_visible(close, 3_000):
        close.first.click()


def _is_visible(locator, timeout):
    try:
        locator.first.wait_for(state="visible", timeout=timeout)
        return True
    except Exception:
        return False


# =========================
# FORMULARIO DE DESCARGA
# =========================
# El calendario del portal es jQuery UI: cada campo de fecha tiene la clase "hasDatepicker" y
# un botón ".ui-datepicker-trigger". Se fija la fecha con la propia librería de la página, que
# es lo mismo que elegir el día en el calendario (y funciona con cualquier mes, no solo el actual).
SET_DATES_JS = """
([start, end]) => {
    const visible = (el) => el.offsetParent !== null || el.getClientRects().length > 0;
    const inputs = [...document.querySelectorAll("input.hasDatepicker")].filter(visible);
    if (inputs.length < 2 || !window.jQuery) return null;
    const toDate = ([y, m, d]) => new Date(y, m - 1, d);
    jQuery(inputs[0]).datepicker("setDate", toDate(start)).trigger("change");
    jQuery(inputs[1]).datepicker("setDate", toDate(end)).trigger("change");
    return [inputs[0].value, inputs[1].value];
}
"""


# Si la página cambió: lista los campos del formulario (etiqueta, id, clases), nunca sus valores
DESCRIBE_FORM_JS = """
() => [...document.querySelectorAll("input, select, button")]
    .filter((el) => el.offsetParent !== null)
    .map((el) => [el.tagName.toLowerCase(), el.type || "", el.id, el.name || "", el.className,
                  el.tagName === "BUTTON" ? el.innerText.trim().slice(0, 40) : ""].join(" | "))
"""


def set_dates(page, start, end):
    as_parts = lambda d: [d.year, d.month, d.day]  # noqa: E731
    values = page.evaluate(SET_DATES_JS, [as_parts(start), as_parts(end)])
    if values is None:
        print("\n  Campos visibles en la página (para ajustar el script):")
        for line in page.evaluate(DESCRIBE_FORM_JS):
            print(f"    {line}")
        raise RuntimeError("No se encontraron los dos campos de fecha del reporte. "
                           "Es posible que Metrocuadrado haya cambiado la página: envía la lista de arriba.")
    return values


def download_report(page, portal, start, end, folder=DOWNLOAD_DIR):
    report_button(page).first.click()
    page.locator("input.hasDatepicker").first.wait_for(state="visible", timeout=TIMEOUT_MS)
    shown = set_dates(page, start, end)
    print(f"  Fechas en el formulario: {shown[0]} a {shown[1]}")

    with page.expect_download(timeout=120_000) as download_info:
        page.get_by_role("button", name="Descargar", exact=True).click()
    download = download_info.value

    target = output_path(portal, start, end, download.suggested_filename, folder)
    target.parent.mkdir(parents=True, exist_ok=True)
    download.save_as(target)
    return target


def summarize(path):
    """Cuántos contactos con teléfono válido trae el archivo (sin mostrar datos de clientes)."""
    import pandas as pd

    from src.sources.portals import process_metrocuadrado

    try:
        df = pd.read_excel(path, header=None)
    except Exception:
        df = pd.read_html(path, header=None)[0]
    try:
        valid = len(process_metrocuadrado(df))
    except ValueError:
        valid = 0
    return len(df) - 1, valid


# =========================
# CAPTURA DE PETICIONES (para armar la conexión directa, sin navegador)
# =========================
# Anota qué peticiones hace la página al iniciar sesión y al descargar el reporte: método,
# dirección, NOMBRES de los campos y tipo de respuesta. Los valores se ocultan (solo se muestran
# fechas y parámetros técnicos como client_id o grant_type). Nunca se anotan la clave, las
# cookies, los tokens ni datos de clientes.
SKIP_RESOURCES = {"image", "stylesheet", "script", "font", "media", "manifest", "texttrack", "ping"}
NOISE_HOSTS = ("google", "doubleclick", "facebook", "hotjar", "clarity", "tiktok", "segment", "newrelic",
               "datadog", "optimizely", "onetrust", "cookielaw", "linkedin", "bing", "yahoo", "criteo")
SAFE_KEYS = {"client_id", "grant_type", "scope", "response_type", "response_mode", "redirect_uri", "action",
             "method", "format", "formato", "type", "tipo", "page", "size", "kc_locale", "ui_locales"}
SECRET_KEYS = re.compile(r"pass|clave|contra|user|usuario|email|correo|login|token|code|secret|session|nonce|state",
                         re.IGNORECASE)
DATE_KEYS = re.compile(r"fecha|date|desde|hasta|from|^to$|start|end|inicio|fin", re.IGNORECASE)
DATE_VALUE = re.compile(r"^\d{1,4}[-/]\d{1,2}[-/]\d{1,4}")


def redact(key, value):
    value = str(value)
    if SECRET_KEYS.search(key):
        return "<oculto>"
    if key.lower() in SAFE_KEYS or DATE_KEYS.search(key) or DATE_VALUE.match(value):
        return value[:80]
    return "<valor>" if value else "<vacío>"


def redact_path(url):
    from urllib.parse import parse_qsl, urlsplit

    parts = urlsplit(url)
    segments = ["<id>" if len(s) > 24 or re.search(r"\d{5,}|@", s) else s for s in parts.path.split("/")]
    query = [f"{k}={redact(k, v)}" for k, v in parse_qsl(parts.query, keep_blank_values=True)]
    return f"{parts.scheme}://{parts.netloc}{'/'.join(segments)}" + (f"?{'&'.join(query)}" if query else "")


def describe_body(request):
    import json
    from urllib.parse import parse_qsl

    data = request.post_data
    if not data:
        return ""
    kind = (request.headers.get("content-type") or "").split(";")[0]
    try:
        if "json" in kind:
            body = json.loads(data)
            if isinstance(body, dict):
                return "JSON {" + ", ".join(f"{k}: {redact(k, v)}" for k, v in body.items()) + "}"
            return f"JSON ({type(body).__name__})"
        if "form-urlencoded" in kind:
            return "FORM " + ", ".join(f"{k}={redact(k, v)}" for k, v in parse_qsl(data, keep_blank_values=True))
    except Exception:
        pass
    return f"{kind or 'cuerpo'} ({len(data)} bytes)"


def describe_response(response):
    import json

    if response is None:
        return "sin respuesta"
    headers = response.headers
    kind = (headers.get("content-type") or "").split(";")[0]
    info = [str(response.status), kind]
    if "attachment" in (headers.get("content-disposition") or ""):
        info.append("DESCARGA DE ARCHIVO")
    if headers.get("location"):
        info.append(f"redirige a {redact_path(headers['location'])}")
    cookies = re.findall(r"(?:^|\n)\s*([^=;\s]+)=", headers.get("set-cookie") or "")
    if cookies:
        info.append("crea cookies: " + ", ".join(sorted(set(cookies))))
    if "json" in kind:
        try:
            body = json.loads(response.body())
            if isinstance(body, dict):
                info.append("JSON con campos: " + ", ".join(list(body)[:25]))
            elif isinstance(body, list):
                first = body[0] if body and isinstance(body[0], dict) else {}
                info.append(f"JSON lista de {len(body)}" + (f", campos: {', '.join(list(first)[:25])}" if first else ""))
        except Exception:
            pass
    return " | ".join(i for i in info if i)


class NetworkLog:
    def __init__(self):
        self.lines = []

    def attach(self, context):
        context.on("requestfinished", self._record)
        context.on("requestfailed", self._record)

    def _record(self, request):
        from urllib.parse import urlsplit

        host = urlsplit(request.url).netloc
        if request.resource_type in SKIP_RESOURCES or any(n in host for n in NOISE_HOSTS):
            return
        if request.method == "GET" and request.resource_type not in ("document", "xhr", "fetch", "other"):
            return
        try:
            response = request.response()
        except Exception:
            response = None
        auth = request.headers.get("authorization", "")
        extra = [describe_body(request)]
        if auth:
            extra.append(f"Authorization: {auth.split(' ')[0]} <oculto>")
        cookie_names = re.findall(r"([^=;\s]+)=", request.headers.get("cookie", ""))
        if cookie_names:
            extra.append("envía cookies: " + ", ".join(sorted(set(cookie_names))))
        self.lines.append(f"{len(self.lines) + 1:>3}. {request.method} [{request.resource_type}] "
                          f"{redact_path(request.url)}\n       → {describe_response(response)}"
                          + "".join(f"\n       {e}" for e in extra if e))

    def save(self, path):
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text("\n".join(self.lines), encoding="utf-8")


def capture_network(playwright, portal, start, end, args):
    """Hace el proceso completo con un perfil nuevo (para que se vea el inicio de sesión) y anota la red."""
    import tempfile

    log = NetworkLog()
    with tempfile.TemporaryDirectory() as profile:
        browser = open_browser(playwright, portal, args.edge, hidden=bool(credentials(portal)), profile=profile)
        log.attach(browser)
        try:
            page = browser.pages[0] if browser.pages else browser.new_page()
            page.set_default_timeout(TIMEOUT_MS)
            go_to_contacts(page, portal, can_ask=sys.stdin.isatty())
            download_report(page, portal, start, end)
        finally:
            browser.close()

    target = DOWNLOAD_DIR / f"red_{portal.name.lower()}.txt"
    log.save(target)
    print("\n" + "\n".join(log.lines))
    print(f"\nGuardado en {target}. Copia todo el contenido y envíalo: no tiene claves ni datos de clientes.")


# =========================
# MAIN
# =========================
def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("portal", choices=sorted(PORTALS), help="Portal a descargar")
    parser.add_argument("--desde", help="Fecha inicial AAAA-MM-DD")
    parser.add_argument("--hasta", help="Fecha final AAAA-MM-DD (por defecto, hoy)")
    parser.add_argument("--dias", type=int, help="Últimos N días, incluido hoy")
    parser.add_argument("--edge", action="store_true", help="Usar Microsoft Edge en vez de Chromium")
    parser.add_argument("--oculto", action="store_true",
                        help="No mostrar la ventana del navegador (para tareas programadas)")
    parser.add_argument("--capturar-red", action="store_true",
                        help="Anota las peticiones de inicio de sesión y descarga (sin claves ni datos)")
    args = parser.parse_args(argv)

    try:
        start, end = date_range(args.desde, args.hasta, args.dias)
    except ValueError as exc:
        sys.exit(f"Fechas no válidas: {exc}")

    portal = PORTALS[args.portal]
    # Solo para pruebas: permite apuntar a una copia local de la página
    if os.getenv("PORTAL_TEST_URL"):
        test_url = os.environ["PORTAL_TEST_URL"]
        portal = Portal(portal.key, portal.name, test_url, test_url, portal.user_env, portal.password_env)

    from playwright.sync_api import sync_playwright

    if args.capturar_red:
        print(f"Capturando las peticiones de {portal.name} (inicio de sesión y descarga)...")
        with sync_playwright() as playwright:
            try:
                capture_network(playwright, portal, start, end, args)
            except Exception as exc:
                sys.exit(f"\nNo se pudo completar la captura: {exc}")
        return

    print(f"Descargando {portal.name}: {start} a {end}")
    with sync_playwright() as playwright:
        browser = open_browser(playwright, portal, args.edge, args.oculto)
        try:
            page = browser.pages[0] if browser.pages else browser.new_page()
            page.set_default_timeout(TIMEOUT_MS)
            go_to_contacts(page, portal, can_ask=not args.oculto and sys.stdin.isatty())
            target = download_report(page, portal, start, end)
        except Exception as exc:
            sys.exit(f"\nNo se pudo descargar el reporte: {exc}")
        finally:
            browser.close()

    rows, valid = summarize(target)
    print(f"\nListo: {target}")
    print(f"  {rows:,} contactos en el archivo, {valid:,} con teléfono válido.")
    print("  Súbelo en la casilla de Metrocuadrado de la app (modo Portales).")


if __name__ == "__main__":
    main()
