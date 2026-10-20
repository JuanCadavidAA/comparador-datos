"""Conexión directa con Metrocuadrado, probada contra un servidor simulado (CAS + página de contactos)."""

import io
from datetime import date
from urllib.parse import urlsplit

import pandas as pd
import pytest

from src.integrations.metrocuadrado_client import MetrocuadradoClient, MetrocuadradoError
from src.integrations.metrocuadrado_repository import MetrocuadradoRepository

BASE = "https://www.metrocuadrado.com"
LOGIN = f"{BASE}/cas/login?service=x"
CONTACTS = f"{BASE}/inmobiliarias/admin/propertymailregistration/index.do"

LOGIN_HTML = """<html><body><h1>Inicia sesión</h1>
<form id="fm1" method="post" action="/cas/login?service=x">
  <input id="username" name="username" type="text" placeholder="Correo electrónico o usuario">
  <input id="password" name="password" type="password">
  <input type="hidden" name="execution" value="e1s1">
  <input type="hidden" name="_eventId" value="submit">
  <button type="submit">Ingresar</button>
</form></body></html>"""

CONTACTS_HTML = """<html><body><h1>Contactos</h1>
<form action="buscar.do" method="get"><input name="q" type="text"></form>
<div class="modal"><form action="exportarReporte.do" method="post">
  <label>Desde <input type="text" name="fechaInicial" id="fechaInicial" {placeholder}></label>
  <label>Hasta <input type="text" name="fechaFinal" id="fechaFinal" {placeholder}></label>
  <input type="hidden" name="formato" value="xls">
  <button type="submit">Descargar</button>
</form></div></body></html>"""


def excel_bytes():
    buffer = io.BytesIO()
    pd.DataFrame([["Nombre", "Telefono", "Correo electrónico", "Inmueble", "Fecha"],
                  ["A", "3001112233", "a@x.co", "1", "x"],
                  ["B", "3209998877", "b@x.co", "2", "x"]]).to_excel(buffer, index=False, header=False)
    return buffer.getvalue()


class Resp:
    def __init__(self, url, text="", content=None, headers=None, status=200):
        self.url, self.text, self.status_code = url, text, status
        self.content = content if content is not None else text.encode()
        self.headers = headers or {"Content-Type": "text/html"}


class FakeMetro:
    """Imita a Metrocuadrado: CAS redirige a la página de contactos y el formulario devuelve el Excel."""

    def __init__(self, logged=False, password="clave", placeholder="", report_form=True):
        self.headers = {}
        self.logged = logged
        self.password = password
        self.placeholder = placeholder
        self.report_form = report_form
        self.logins = 0
        self.report_requests = []

    def get(self, url, timeout=None, params=None, headers=None):
        path = urlsplit(url).path
        if path.endswith("reportxls"):                  # versión anterior de la página: no existe
            return Resp(url, "<html>No encontrado</html>", status=404)
        if path == "/cas/login":
            return Resp(LOGIN, LOGIN_HTML)
        if path.endswith("index.do"):
            if not self.logged:
                return Resp(LOGIN, LOGIN_HTML)   # redirección a CAS
            body = CONTACTS_HTML.format(placeholder=self.placeholder) if self.report_form else "<html>Contactos</html>"
            return Resp(CONTACTS, body)
        raise AssertionError(f"GET inesperado {url}")

    def post(self, url, data=None, timeout=None):
        path = urlsplit(url).path
        if path == "/cas/login":
            self.logins += 1
            assert data["execution"] == "e1s1" and data["_eventId"] == "submit"
            if data["username"] == "inmobiliaria" and data["password"] == self.password:
                self.logged = True
                return Resp(CONTACTS, CONTACTS_HTML.format(placeholder=self.placeholder))
            return Resp(LOGIN, LOGIN_HTML)
        if path.endswith("exportarReporte.do"):
            self.report_requests.append(dict(data))
            return Resp(url, content=excel_bytes(), headers={
                "Content-Type": "application/vnd.ms-excel",
                "Content-Disposition": 'attachment; filename="contactos_recibidos.xlsx"'})
        raise AssertionError(f"POST inesperado {url}")


def client_for(fake, password="clave"):
    return MetrocuadradoClient("inmobiliaria", password, session=fake, login_url=LOGIN, contacts_url=CONTACTS)


def test_logs_in_with_cas_and_downloads_report():
    fake = FakeMetro()
    content, filename = client_for(fake).download_report(date(2026, 9, 15), date(2026, 10, 20))
    assert fake.logins == 1
    assert fake.report_requests == [{"fechaInicial": "15/09/2026", "fechaFinal": "20/10/2026", "formato": "xls"}]
    assert filename == "contactos_recibidos.xlsx" and content[:2] == b"PK"


def test_reuses_session_without_logging_in_again():
    fake = FakeMetro(logged=True)
    client_for(fake).download_report(date(2026, 10, 20), date(2026, 10, 20))
    assert fake.logins == 0


def test_iso_dates_when_the_field_asks_for_them():
    fake = FakeMetro(logged=True, placeholder='placeholder="aaaa-mm-dd"')
    client_for(fake).download_report(date(2026, 10, 1), date(2026, 10, 20))
    assert fake.report_requests[0]["fechaInicial"] == "2026-10-01"


def test_wrong_password_gives_clear_error():
    with pytest.raises(MetrocuadradoError, match="no aceptó el usuario o la clave"):
        client_for(FakeMetro(), password="mala").download_report(date(2026, 10, 20), date(2026, 10, 20))


def test_missing_report_form_lists_fields_without_values():
    with pytest.raises(MetrocuadradoError) as error:
        client_for(FakeMetro(logged=True, report_form=False)).download_report(date(2026, 10, 20), date(2026, 10, 20))
    assert "Descargar reporte" in str(error.value)


def test_repository_caches_the_same_range():
    fake = FakeMetro()
    repository = MetrocuadradoRepository(client_for(fake))
    frame, _ = repository.report(date(2026, 10, 1), date(2026, 10, 20))
    repository.report(date(2026, 10, 1), date(2026, 10, 20))
    assert len(fake.report_requests) == 1
    assert len(frame) == 3                       # encabezado + 2 contactos (sin encabezado, como el archivo)
    repository.report(date(2026, 10, 1), date(2026, 10, 20), refresh=True)
    assert len(fake.report_requests) == 2


def test_full_mode_brings_metrocuadrado_when_no_file(monkeypatch, post_files):
    repository = MetrocuadradoRepository(client_for(FakeMetro()))
    monkeypatch.setattr("src.orchestrator.get_metrocuadrado_repository", lambda: repository)
    response = post_files("/api/comparar", "completo", ["fincaraiz", "palomma", "bitrix"])
    assert response.status_code == 200
    metrics = response.json()["metrics"]
    assert set(metrics["desglose_origen"]) == {"FincaRaiz", "Metrocuadrado"}
    assert metrics["desglose_origen"]["Metrocuadrado"]["total"] == 2
    assert "Metrocuadrado: directo" in metrics["fuente_bitrix"]


def test_uploaded_metro_file_wins_over_direct_connection(monkeypatch, post_files):
    fake = FakeMetro()
    monkeypatch.setattr("src.orchestrator.get_metrocuadrado_repository",
                        lambda: MetrocuadradoRepository(client_for(fake)))
    response = post_files("/api/comparar", "completo", ["metro", "palomma", "bitrix"])
    assert response.status_code == 200
    assert fake.report_requests == []


def test_metro_dates_default_and_validation():
    from src.orchestrator import metro_dates

    assert metro_dates("", "", today=date(2026, 10, 20)) == (date(2026, 9, 21), date(2026, 10, 20))
    with pytest.raises(ValueError):
        metro_dates("2026-10-20", "2026-10-01")



# =========================
# BOTÓN "DESCARGAR" CON data-url (cómo funciona la página real)
# =========================
BUTTON_HTML = """<html><body>
<form class="form-horizontal"><input id="fechaDesdeReport" type="text" class="form-control fecha_campo">
<input id="fechaHastaReport" type="text" class="form-control fecha_campo"></form>
<form method="post"><input type="hidden" name="_csrf" value="tok"></form>
<button type="button" class="btn btn-default" id="downloadReportCalendar"
        data-url="/inmobiliarias/admin/propertymailregistration/reportxls" data-dismiss="modal">Descargar</button>
</body></html>"""


def report_with_dates(dates):
    buffer = io.BytesIO()
    rows = [["Nombre", "Telefono", "Correo electrónico", "Inmueble", "Fecha"]]
    rows += [[f"N{i}", f"30011122{i:02d}", "x@x.co", "1", d] for i, d in enumerate(dates)]
    pd.DataFrame(rows).to_excel(buffer, index=False, header=False)
    return buffer.getvalue()


class FakeMetroButton(FakeMetro):
    """La página real: el Excel sale de reportxls?startDate=dd-mm-aaaa&endDate=dd-mm-aaaa."""

    expected = ("startDate", "endDate", "-")

    def __init__(self, contacts_in_range=True, **kwargs):
        super().__init__(logged=True, **kwargs)
        self.contacts_in_range = contacts_in_range
        self.calls = []

    def get(self, url, timeout=None, params=None, headers=None):
        if urlsplit(url).path.endswith("reportxls"):
            self.calls.append(dict(params or {}))
            first, second, sep = self.expected
            understood = set(params or {}) == {first, second} and sep in params[first]
            if understood:
                dates = ["15/10/2026 10:30", "18/10/2026 09:00"] if self.contacts_in_range else []
            else:
                dates = ["02/01/2025 08:00", "18/10/2026 09:00"]     # ignora las fechas: trae todo
            if not understood:
                return Resp(url, "<html>No encontrado</html>", status=404)
            return Resp(url, content=report_with_dates(dates), headers={
                "Content-Type": "application/vnd.ms-excel",
                "Content-Disposition": "attachment; filename=reporte.xls"})
        if url.endswith("index.do"):
            return Resp(CONTACTS, BUTTON_HTML)
        return super().get(url, timeout, params)

    def post(self, url, data=None, timeout=None, headers=None):
        if urlsplit(url).path.endswith("reportxls"):
            return Resp(url, "<html>error</html>", status=405)
        return super().post(url, data, timeout)


def test_button_report_uses_startdate_enddate_with_dashes():
    """Lo que hace propertyMailRegistration.js: una sola petición GET con fechas dd-mm-aaaa."""
    fake = FakeMetroButton()
    content, filename = client_for(fake).download_report(date(2026, 9, 20), date(2026, 10, 20))
    assert fake.calls == [{"startDate": "20-09-2026", "endDate": "20-10-2026"}]
    assert filename == "reporte.xls" and content[:2] == b"PK"


def test_fast_path_skips_the_contacts_page_and_logs_in_when_needed():
    class Counting(FakeMetroButton):
        def __init__(self):
            super().__init__()
            self.logged = False
            self.pages = 0

        def get(self, url, timeout=None, params=None, headers=None):
            if urlsplit(url).path.endswith("reportxls") and not self.logged:
                return Resp(LOGIN, LOGIN_HTML)              # sin sesión: CAS
            if url.endswith("index.do"):
                self.pages += 1
            return super().get(url, timeout, params, headers)

    fake = Counting()
    client_for(fake).download_report(date(2026, 10, 14), date(2026, 10, 20))
    assert fake.logins == 1 and fake.pages == 0          # nunca abrió la página de contactos


def test_button_report_finds_new_parameters_if_metrocuadrado_changes_them():
    class Changed(FakeMetroButton):
        expected = ("fechaInicio", "fechaFin", "/")

    fake = Changed()
    client = client_for(fake)
    client.download_report(date(2026, 10, 14), date(2026, 10, 20))
    assert fake.calls[-1] == {"fechaInicio": "14/10/2026", "fechaFin": "20/10/2026"}
    assert client.report_params == ("GET", ("fechaInicio", "fechaFin"), "%d/%m/%Y")

    fake.calls.clear()
    client.download_report(date(2026, 10, 1), date(2026, 10, 20))   # ya aprendido: una sola petición
    assert fake.calls == [{"fechaInicio": "01/10/2026", "fechaFin": "20/10/2026"}]


def test_button_report_never_accepts_a_report_that_ignores_dates():
    class IgnoresDates(FakeMetroButton):
        def get(self, url, timeout=None, params=None, headers=None):
            if urlsplit(url).path.endswith("reportxls"):
                return Resp(url, content=report_with_dates(["02/01/2025 08:00"]),
                            headers={"Content-Type": "application/vnd.ms-excel"})
            return super().get(url, timeout, params)

    with pytest.raises(MetrocuadradoError, match="ninguna de las combinaciones"):
        client_for(IgnoresDates()).download_report(date(2026, 10, 14), date(2026, 10, 20))



def test_login_tolerates_an_empty_response_after_sending_the_form():
    """En el CAS real, la respuesta final del inicio de sesión puede venir vacía."""
    class EmptyAfterLogin(FakeMetroButton):
        def __init__(self):
            super().__init__()
            self.logged = False

        def get(self, url, timeout=None, params=None, headers=None):
            if urlsplit(url).path.endswith("reportxls") and not self.logged:
                return Resp(LOGIN, LOGIN_HTML)
            return super().get(url, timeout, params, headers)

        def post(self, url, data=None, timeout=None, headers=None):
            response = super().post(url, data, timeout, headers)
            return Resp(response.url, "") if urlsplit(url).path == "/cas/login" else response

    fake = EmptyAfterLogin()
    content, _ = client_for(fake).download_report(date(2026, 10, 14), date(2026, 10, 20))
    assert content[:2] == b"PK" and fake.logins == 1
