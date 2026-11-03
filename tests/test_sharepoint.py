"""Lectura de la lista InboxCorreos por Microsoft Graph, probada contra un Graph simulado."""

from datetime import date
from urllib.parse import urlsplit

import pytest

from src.integrations.sharepoint_client import SharePointError, SharePointListClient
from src.integrations.sharepoint_repository import SharePointRepository

SITE = "https://albertoalvarezcom-my.sharepoint.com/personal/soportetic_albertoalvarez_com"


class Resp:
    def __init__(self, body, status=200):
        self._body, self.status_code, self.text = body, status, str(body)

    def json(self):
        return self._body


ITEMS = [
    {"createdDateTime": "2026-10-20T15:00:00Z", "fields": {"Title": "Ana", "field_1": "300 111 2233", "Correo": "a@x.co", "@odata.etag": "x"}},
    {"createdDateTime": "2026-10-21T03:00:00Z", "fields": {"Title": "Luis", "field_1": "3209998877"}},   # 20/10 22:00 en Colombia
    {"createdDateTime": "2026-09-01T12:00:00Z", "fields": {"Title": "Viejo", "field_1": "3100000000"}},
]


class FakeGraph:
    """Imita los endpoints de Microsoft que usa el cliente; respeta la paginación con @odata.nextLink."""

    def __init__(self, secret="secreto", allowed=True):
        self.secret, self.allowed = secret, allowed
        self.token_requests = 0
        self.headers_seen = []

    def post(self, url, data=None, timeout=None):
        assert url == "https://login.microsoftonline.com/tenant/oauth2/v2.0/token"
        assert data["grant_type"] == "client_credentials" and data["scope"] == "https://graph.microsoft.com/.default"
        self.token_requests += 1
        if data["client_secret"] != self.secret:
            return Resp({"error": "invalid_client", "error_description": "AADSTS7000215: Invalid client secret."}, 401)
        return Resp({"access_token": "tok", "expires_in": 3600})

    def get(self, url, params=None, headers=None, timeout=None):
        self.headers_seen.append(headers["Authorization"])
        path = urlsplit(url).path
        if not self.allowed:
            return Resp({"error": {"code": "accessDenied", "message": "Access denied"}}, 403)
        if path.endswith("soportetic_albertoalvarez_com"):
            return Resp({"id": "site-1"})
        if path.endswith("/sites/site-1/lists"):
            return Resp({"value": [{"id": "list-9", "displayName": "InboxCorreos", "name": "InboxCorreos"},
                                   {"id": "list-2", "displayName": "Documentos"}]})
        if path.endswith("/columns"):
            return Resp({"value": [{"name": "Title", "displayName": "Nombre"},
                                   {"name": "field_1", "displayName": "Teléfono"},
                                   {"name": "Correo", "displayName": "Correo"},
                                   {"name": "Fecha", "displayName": "Fecha"}]})
        if path.endswith("/items"):
            if "page2" in url:
                return Resp({"value": ITEMS[2:]})
            return Resp({"value": ITEMS[:2], "@odata.nextLink": "https://graph.microsoft.com/v1.0/sites/site-1/lists/list-9/items?page2"})
        raise AssertionError(f"GET inesperado {url}")


def client_for(fake, secret="secreto"):
    return SharePointListClient("tenant", "app", secret, SITE, "InboxCorreos", session=fake)


def test_reads_all_pages_with_visible_column_names_and_date_filter():
    rows = client_for(FakeGraph()).items(date(2026, 10, 20), date(2026, 10, 20))
    assert [r["Nombre"] for r in rows] == ["Ana", "Luis"]            # el de septiembre queda fuera
    assert rows[0]["Teléfono"] == "300 111 2233"
    assert rows[1]["Creado"] == "2026-10-20 22:00"                   # hora de Colombia
    assert "@odata.etag" not in rows[0]


def test_token_is_reused():
    fake = FakeGraph()
    client = client_for(fake)
    client.items()
    client.items()
    assert fake.token_requests == 1 and set(fake.headers_seen) == {"Bearer tok"}


def test_wrong_secret_gives_clear_error():
    with pytest.raises(SharePointError, match="rechazó las credenciales"):
        client_for(FakeGraph(), secret="malo").items()


def test_missing_site_permission_gives_clear_error():
    with pytest.raises(SharePointError, match="no tiene permiso sobre el sitio"):
        client_for(FakeGraph(allowed=False)).items()


def test_unknown_list_lists_the_visible_ones():
    client = SharePointListClient("tenant", "app", "secreto", SITE, "OtraLista", session=FakeGraph())
    with pytest.raises(SharePointError, match="Listas visibles: Documentos, InboxCorreos"):
        client.items()


def test_repository_caches_and_reports_empty_periods():
    fake = FakeGraph()
    repository = SharePointRepository(client_for(fake))
    frame, _ = repository.contacts(date(2026, 10, 1), date(2026, 10, 31))
    repository.contacts(date(2026, 10, 1), date(2026, 10, 31))
    assert len(frame) == 2 and fake.token_requests == 1
    with pytest.raises(ValueError, match="no tiene contactos"):
        repository.contacts(date(2026, 1, 1), date(2026, 1, 31))


def test_full_mode_brings_the_web_list_when_no_file(monkeypatch, post_files):
    repository = SharePointRepository(client_for(FakeGraph()))
    monkeypatch.setattr("src.orchestrator.get_sharepoint_repository", lambda: repository)
    response = post_files("/api/comparar", "completo", ["palomma", "bitrix"])
    assert response.status_code == 200
    metrics = response.json()["metrics"]
    assert set(metrics["desglose_origen"]) == {"PaginaWeb"}
    assert "Página web: SharePoint" in metrics["fuente_bitrix"]


def test_uploaded_web_file_wins_over_sharepoint(monkeypatch, post_files):
    fake = FakeGraph()
    monkeypatch.setattr("src.orchestrator.get_sharepoint_repository", lambda: SharePointRepository(client_for(fake)))
    response = post_files("/api/comparar", "completo", ["web", "palomma", "bitrix"])
    assert response.status_code == 200 and fake.token_requests == 0


def test_sharepoint_error_is_a_clear_502(monkeypatch, post_files):
    monkeypatch.setattr("src.orchestrator.get_sharepoint_repository",
                        lambda: SharePointRepository(client_for(FakeGraph(), secret="malo")))
    response = post_files("/api/comparar", "completo", ["palomma", "bitrix"])
    assert response.status_code == 502
    assert "No se pudo traer la página web de SharePoint" in response.json()["error"]



def test_filters_by_the_list_date_column_not_by_row_creation():
    """Filas cargadas hoy en bloque, pero cuyo correo llegó en otra fecha: manda la columna Fecha."""
    items = [
        {"createdDateTime": "2026-10-29T15:00:00Z", "fields": {"Title": "A", "field_1": "3001112233", "Fecha": "2026-10-20T15:00:00Z"}},
        {"createdDateTime": "2026-10-29T15:00:00Z", "fields": {"Title": "B", "field_1": "3002223344", "Fecha": "21/10/2026 09:30"}},
        {"createdDateTime": "2026-10-29T15:00:00Z", "fields": {"Title": "C", "field_1": "3003334455", "Fecha": "2026-09-01T15:00:00Z"}},
        {"createdDateTime": "2026-10-21T15:00:00Z", "fields": {"Title": "Sin fecha", "field_1": "3004445566"}},
    ]

    class Graph(FakeGraph):
        def get(self, url, params=None, headers=None, timeout=None):
            if urlsplit(url).path.endswith("/items"):
                return Resp({"value": items})
            return super().get(url, params, headers, timeout)

    client = client_for(Graph())
    rows = client.items(date(2026, 10, 20), date(2026, 10, 25))
    assert [r["Nombre"] for r in rows] == ["A", "B", "Sin fecha"]
    assert client.last_stats["total"] == 4 and client.last_stats["columna_fecha"] == "Fecha"
    assert str(client.last_stats["fecha_min"]) == "2026-09-01" and str(client.last_stats["creado_max"]) == "2026-10-29"



def test_full_mode_brings_the_whole_web_list_unless_the_period_is_requested(monkeypatch, client, sample_files):
    repository = SharePointRepository(client_for(FakeGraph()))
    monkeypatch.setattr("src.orchestrator.get_sharepoint_repository", lambda: repository)
    files = [(f, (sample_files[f].name, sample_files[f].read_bytes())) for f in ("palomma", "bitrix")]

    whole = client.post("/api/comparar", data={"modo": "completo"}, files=files).json()["metrics"]
    assert whole["desglose_origen"]["PaginaWeb"]["total"] == 3          # los 3, incluido el de septiembre
    assert "lista completa" in whole["fuente_bitrix"]

    period = client.post("/api/comparar", files=files, data={
        "modo": "completo", "web_por_fechas": "true", "metro_desde": "2026-10-01", "metro_hasta": "2026-10-31",
    }).json()["metrics"]
    assert period["desglose_origen"]["PaginaWeb"]["total"] == 2
    assert "Página web: SharePoint 01/10–31/10" in period["fuente_bitrix"]


def test_empty_period_error_mentions_the_newest_contact():
    repository = SharePointRepository(client_for(FakeGraph()))
    with pytest.raises(ValueError, match=r"no tiene contactos entre 01/01/2026 y 31/01/2026 \(el contacto más reciente"):
        repository.contacts(date(2026, 1, 1), date(2026, 1, 31))
