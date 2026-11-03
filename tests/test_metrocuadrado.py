"""Conexión directa con Metrocuadrado, probada contra un servidor simulado (CAS + reportxls)."""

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
  <input id="username" name="username" type="text">
  <input id="password" name="password" type="password">
  <input type="hidden" name="execution" value="e1s1">
  <input type="hidden" name="_eventId" value="submit">
  <button type="submit">Ingresar</button>
</form></body></html>"""


def report(dates):
    buffer = io.BytesIO()
    rows = [["Nombre", "Telefono", "Correo electrónico", "Inmueble", "Fecha"]]
    rows += [[f"N{i}", f"30011122{i:02d}", "x@x.co", "1", d] for i, d in enumerate(dates)]
    pd.DataFrame(rows).to_excel(buffer, index=False, header=False)
    return buffer.getvalue()


class Resp:
    def __init__(self, url, text="", content=None, headers=None, status=200):
        self.url, self.text, self.status_code = url, text, status
        self.content = content if content is not None else text.encode()
        self.headers = headers or {"Content-Type": "text/html"}


class FakeMetro:
    """
    Imita a Metrocuadrado: sin sesión, todo redirige al CAS. Con sesión, reportxls responde
    200 vacío y sin tipo (como el real) hasta que se abre la página de contactos; después
    devuelve el Excel si recibe startDate/endDate en formato dd-mm-aaaa.
    """

    def __init__(self, logged=False, password="clave", dates=("15/10/2026 10:30", "18/10/2026 09:00"),
                 empty_after_login=False):
        self.headers = {}
        self.logged, self.password, self.dates = logged, password, list(dates)
        self.empty_after_login = empty_after_login
        self.logins = 0
        self.contacts_opened = False
        self.pages = 0
        self.report_requests = []

    def request(self, method, url, timeout=None, params=None, data=None, headers=None):
        path = urlsplit(url).path
        if method == "GET" and path == "/cas/login":
            return Resp(LOGIN, LOGIN_HTML)
        if method == "POST" and path == "/cas/login":
            self.logins += 1
            assert data["execution"] == "e1s1" and data["_eventId"] == "submit"
            if data["username"] == "inmobiliaria" and data["password"] == self.password:
                self.logged, self.contacts_opened = True, False
                return Resp(CONTACTS, "" if self.empty_after_login else "<html>Bienvenido</html>")
            return Resp(LOGIN, LOGIN_HTML)
        if method == "GET" and path.endswith("index.do"):
            if not self.logged:
                return Resp(LOGIN, LOGIN_HTML)
            self.pages += 1
            self.contacts_opened = True
            return Resp(CONTACTS, "<html>Contactos</html>")
        if method == "GET" and path.endswith("reportxls"):
            if not self.logged:
                return Resp(LOGIN, LOGIN_HTML)
            self.report_requests.append(dict(params))
            if not self.contacts_opened:
                return Resp(url, "", headers={})
            if set(params) != {"startDate", "endDate"} or "-" not in params["startDate"]:
                return Resp(url, "<html>No encontrado</html>", status=404)
            return Resp(url, content=report(self.dates), headers={
                "Content-Type": "application/vnd.ms-excel",
                "Content-Disposition": "attachment; filename=listadoContactos.xls"})
        raise AssertionError(f"{method} inesperado {url}")


def client_for(fake, password="clave"):
    return MetrocuadradoClient("inmobiliaria", password, session=fake, login_url=LOGIN, contacts_url=CONTACTS)


def test_logs_in_with_cas_and_downloads_with_dashed_dates():
    fake = FakeMetro()
    content, filename = client_for(fake).download_report(date(2026, 10, 14), date(2026, 10, 20))
    assert fake.logins == 1
    assert fake.report_requests == [{"startDate": "14-10-2026", "endDate": "20-10-2026"}]
    assert filename == "listadoContactos.xls" and content[:2] == b"PK"


def test_reuses_session_without_logging_in_again():
    fake = FakeMetro(logged=True)
    client = client_for(fake)
    client.download_report(date(2026, 10, 14), date(2026, 10, 20))
    client.download_report(date(2026, 10, 1), date(2026, 10, 20))
    assert fake.logins == 0 and fake.pages == 1 and len(fake.report_requests) == 2


def test_opens_contacts_page_before_the_report():
    """Lo que falló con el Metrocuadrado real: sin abrir antes la página, el reporte llega vacío."""
    fake = FakeMetro()
    client_for(fake).download_report(date(2026, 10, 14), date(2026, 10, 20))
    assert fake.logins == 1 and fake.pages == 1 and len(fake.report_requests) == 1


def test_expired_session_logs_in_again():
    fake = FakeMetro()
    client = client_for(fake)
    client.download_report(date(2026, 10, 14), date(2026, 10, 20))
    fake.logged = False                                # la sesión vence en Metrocuadrado
    content, _ = client.download_report(date(2026, 10, 14), date(2026, 10, 20))
    assert content[:2] == b"PK" and fake.logins == 2


def test_login_tolerates_an_empty_response_after_sending_the_form():
    """En el CAS real, la respuesta final del inicio de sesión puede venir vacía."""
    fake = FakeMetro(empty_after_login=True)
    content, _ = client_for(fake).download_report(date(2026, 10, 14), date(2026, 10, 20))
    assert content[:2] == b"PK" and fake.logins == 1


def test_wrong_password_gives_clear_error():
    with pytest.raises(MetrocuadradoError, match="no aceptó el usuario o la clave"):
        client_for(FakeMetro(), password="mala").download_report(date(2026, 10, 14), date(2026, 10, 20))


def test_report_that_ignores_dates_is_rejected():
    fake = FakeMetro(logged=True, dates=["02/01/2025 08:00"])
    with pytest.raises(MetrocuadradoError, match="fuera de las fechas"):
        client_for(fake).download_report(date(2026, 10, 14), date(2026, 10, 20))


def test_empty_period_is_accepted():
    fake = FakeMetro(logged=True, dates=[])
    content, _ = client_for(fake).download_report(date(2026, 10, 14), date(2026, 10, 20))
    assert content[:2] == b"PK"


def test_changed_page_gives_clear_error():
    class Changed(FakeMetro):
        def request(self, method, url, **kwargs):
            if urlsplit(url).path.endswith("reportxls"):
                return Resp(url, "<html>No encontrado</html>", status=404)
            return super().request(method, url, **kwargs)

    with pytest.raises(MetrocuadradoError, match="respuesta 404"):
        client_for(Changed(logged=True)).download_report(date(2026, 10, 14), date(2026, 10, 20))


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
