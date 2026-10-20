"""Pruebas de la integración con la API de Bitrix usando un servidor simulado."""

import re

import pytest

from src.integrations.bitrix_client import BitrixClient, BitrixError
from src.cleaning.identity import KEY_BSUID, KEY_PHONE, KEY_USERNAME
from src.integrations.bitrix_repository import BitrixRepository, contacts_to_frame, fetch_leads, leads_to_frame
from src.sources.bitrix import contacts_index, prospects_index


# =========================
# SERVIDOR BITRIX SIMULADO
# =========================
class FakeResponse:
    def __init__(self, payload, status=200):
        self._payload, self.status_code = payload, status

    def json(self):
        return self._payload


class FakeBitrix:
    """
    Imita el comportamiento real del método batch, incluido el detalle de que una
    referencia $result[...] vacía hace que Bitrix ignore el filtro (y devuelva desde el inicio).
    """

    def __init__(self, records, users=None, fail_with=None, limit_errors=0):
        self.records = sorted(records, key=lambda r: int(r["ID"]))
        self.users = users
        self.fail_with = fail_with
        self.limit_errors = limit_errors
        self.calls = []

    def post(self, url, json, timeout):
        method = url.rsplit("/", 1)[-1].removesuffix(".json")
        self.calls.append(method)

        if self.limit_errors:
            self.limit_errors -= 1
            return FakeResponse({"error": "QUERY_LIMIT_EXCEEDED"}, 503)
        if self.fail_with:
            return FakeResponse({"error": self.fail_with, "error_description": "sin permiso"}, 401)

        if method == "crm.lead.fields":
            return FakeResponse({"result": {"UF_CRM_1728934499": {"items": [
                {"ID": "50", "VALUE": "Finca Raíz"}, {"ID": "51", "VALUE": "Ciencuadras"}]}}})

        if method == "user.get":
            if self.users is None:
                return FakeResponse({"error": "insufficient_scope"}, 401)
            active = json["FILTER"]["ACTIVE"]
            return FakeResponse({"result": [u for u in self.users if u["ACTIVE"] == active]})

        assert method == "batch"
        results = {}
        for key, command in json["cmd"].items():
            after = re.search(r"filter\[>ID\]=([^&]*)", command).group(1)
            if after.startswith("$result"):
                ref, idx = re.match(r"\$result\[(c\d+)\]\[(\d+)\]", after).groups()
                previous = results[ref]
                after = previous[int(idx)]["ID"] if int(idx) < len(previous) else ""
            start_id = int(after) if after else 0          # vacío -> Bitrix ignora el filtro
            page = [r for r in self.records if int(r["ID"]) > start_id][:50]
            results[key] = page
        return FakeResponse({"result": {"result": results, "result_error": []}})


def make_client(fake):
    return BitrixClient("https://x.bitrix24.es/rest/1/token/", session=fake, sleep=lambda s: None)


def lead(i, phone="3001234567", user="7", portal=None):
    return {"ID": str(i), "PHONE": [{"VALUE": phone, "VALUE_TYPE": "WORK"}],
            "DATE_CREATE": "2026-10-20T18:02:27+03:00", "ASSIGNED_BY_ID": user, "UF_CRM_1728934499": portal}


# =========================
# CLIENTE
# =========================
@pytest.mark.parametrize("total", [0, 1, 49, 50, 51, 2500, 2501, 5137])
def test_list_all_returns_every_record_once(total):
    fake = FakeBitrix([{"ID": str(i * 3)} for i in range(1, total + 1)])
    records = make_client(fake).list_all("crm.lead.list", ["ID"], {"HAS_PHONE": "Y"})

    ids = [int(r["ID"]) for r in records]
    assert len(ids) == total
    assert len(set(ids)) == total            # sin duplicados aunque Bitrix "reinicie" la lista
    assert ids == sorted(ids)


def test_list_all_uses_one_request_per_2500_records():
    fake = FakeBitrix([{"ID": str(i)} for i in range(1, 6001)])
    make_client(fake).list_all("crm.lead.list", ["ID"])
    assert fake.calls.count("batch") == 3


def test_retries_when_bitrix_asks_to_wait():
    fake = FakeBitrix([{"ID": "1"}], limit_errors=2)
    assert len(make_client(fake).list_all("crm.lead.list", ["ID"])) == 1


def test_permission_error_is_reported():
    fake = FakeBitrix([], fail_with="INVALID_CREDENTIALS")
    with pytest.raises(BitrixError, match="INVALID_CREDENTIALS"):
        make_client(fake).list_all("crm.lead.list", ["ID"])


# =========================
# CONVERSIÓN A DATAFRAME
# =========================
def test_leads_frame_works_with_prospects_index():
    leads = [lead(1, "+57 300 111 1111".replace(" ", ""), "7"), lead(2, "3002222222", "99")]
    frame = leads_to_frame(leads, {"7": "Carla Pérez"})
    result = prospects_index(frame)

    assert result["key"].tolist() == ["3001111111", "3002222222"]
    assert result["prospecto"].tolist() == ["Carla Pérez", "Usuario 99"]   # sin nombre -> ID
    assert result["created_in_bitrix"].iloc[0] == "2026-10-20 10:02:27"    # hora de Colombia


def test_lead_with_several_phones_gives_one_row_per_phone():
    multi = {"ID": "5", "PHONE": [{"VALUE": "3001111111"}, {"VALUE": "3002222222"}], "ASSIGNED_BY_ID": "7"}
    assert len(leads_to_frame([multi], {})) == 2


def _ids(index, key_type):
    rows = index[index["key_type"] == key_type]
    return dict(zip(rows["key"], rows.iloc[:, -1], strict=True))


def test_contacts_frame_works_with_contacts_index():
    contacts = [
        {"ID": "10", "UF_CRM_TE0": "+573009999999", "PHONE": [{"VALUE": "+573001111111"}]},
        {"ID": "11", "UF_CRM_TE0": "", "PHONE": [{"VALUE": "3009999999"}, {"VALUE": "3002222222"}]},
        {"ID": "12", "UF_CRM_TE0": "", "PHONE": [{"VALUE": "+CO.1234567890123456"}],
         "UF_CRM_1788445889871": "CO.1234567890123456", "UF_CRM_1786458989056": "@Ana_G"},
    ]
    index = contacts_index(contacts_to_frame(contacts))
    phones, bsuids, users = _ids(index, KEY_PHONE), _ids(index, KEY_BSUID), _ids(index, KEY_USERNAME)

    assert phones["3009999999"] == "10"   # UF_CRM_TE0 tiene prioridad
    assert phones["3001111111"] == "10"
    assert phones["3002222222"] == "11"
    assert bsuids == {"CO.1234567890123456": "12"}
    assert users == {"ana_g": "12"}


def test_whatsapp_only_lead_is_kept():
    wa_lead = {"ID": "7", "PHONE": [], "ASSIGNED_BY_ID": "7",
               "UF_CRM_1788446092051": "CO.1111111111111111", "UF_CRM_1788446081893": "@maria"}
    frame = leads_to_frame([wa_lead], {"7": "Carla"})
    assert len(frame) == 1
    index = prospects_index(frame)
    assert dict(zip(index["key_type"], index["key"], strict=True)) == {KEY_BSUID: "CO.1111111111111111", KEY_USERNAME: "maria"}
    assert set(index["lead_id"]) == {"7"} and set(index["prospecto"]) == {"Carla"}
    assert KEY_PHONE not in set(index["key_type"])          # no tiene teléfono: no entra por teléfono


def test_fetch_leads_merges_filters_without_duplicates():
    fake = FakeBitrix([lead(1), lead(2)])          # el falso ignora filtros: 3 descargas iguales
    leads = fetch_leads(make_client(fake))
    assert [l["ID"] for l in leads] == ["1", "2"]
    assert fake.calls.count("batch") == 3          # teléfono + BSUID + @usuario


# =========================
# REPOSITORIO Y CACHÉ
# =========================
def test_repository_caches_until_refresh():
    fake = FakeBitrix([lead(1)], users=[{"ID": "7", "NAME": "Carla", "LAST_NAME": "Pérez", "ACTIVE": True}])
    now = [1000.0]
    repo = BitrixRepository(make_client(fake), cache_minutes=30, clock=lambda: now[0])

    first = repo.prospects()
    assert first["Persona responsable"].tolist() == ["Carla Pérez"]
    calls = len(fake.calls)

    repo.prospects()                       # dentro de los 30 min: usa caché
    assert len(fake.calls) == calls

    repo.prospects(refresh=True)           # forzado: vuelve a consultar
    assert len(fake.calls) > calls

    calls = len(fake.calls)
    now[0] += 31 * 60                      # caché vencida
    repo.prospects()
    assert len(fake.calls) > calls


def test_repository_without_user_permission_shows_ids():
    fake = FakeBitrix([lead(1, user="714")], users=None)   # webhook sin permiso de usuarios
    repo = BitrixRepository(make_client(fake))
    assert repo.prospects()["Persona responsable"].tolist() == ["Usuario 714"]


# =========================
# ENDPOINTS USANDO LA API
# =========================
@pytest.fixture
def fake_api(monkeypatch):
    fake = FakeBitrix(
        [lead(1, "3001111111"), lead(2, "3189999999", "8")],
        users=[{"ID": "7", "NAME": "Carla", "ACTIVE": True}, {"ID": "8", "NAME": "Ana", "ACTIVE": False}],
    )
    repo = BitrixRepository(make_client(fake))
    monkeypatch.setattr("src.orchestrator.get_bitrix_repository", lambda: repo)
    monkeypatch.setattr("src.api.routes.get_bitrix_repository", lambda: repo)
    return fake


def test_preview_uses_api_when_no_bitrix_file(post_files, fake_api):
    body = post_files("/process-preview", "completo", ["ciencuadras", "fincaraiz", "metro", "web", "palomma"]).json()

    assert body["success"] is True
    assert body["metrics"]["coinciden_bitrix"] == 1        # 3001111111 está en la API simulada
    assert body["metrics"]["fuente_bitrix"].startswith("Prospectos: API")


def test_uploaded_file_takes_priority_over_api(post_files, fake_api):
    body = post_files("/process-preview", "completo",
                      ["ciencuadras", "fincaraiz", "metro", "web", "palomma", "bitrix"]).json()
    assert body["metrics"]["fuente_bitrix"].startswith("Prospectos: archivo")
    assert "Contactos: API" in body["metrics"]["fuente_bitrix"]   # contactos sin archivo -> API


def test_palomma_bitrix_mode_uses_api_for_prospects_and_contacts(post_files, fake_api):
    body = post_files("/process-preview", "palomma_bitrix", ["palomma"]).json()
    assert body["metrics"]["en_prospectos"] == 2
    assert body["metrics"]["fuente_bitrix"].startswith("Prospectos: API")
    assert "Contactos: API" in body["metrics"]["fuente_bitrix"]


def test_bitrix_status_endpoint(client, fake_api):
    assert client.get("/bitrix/status").json()["configurado"] is True


def test_missing_bitrix_file_without_api_gives_clear_error(post_files):
    response = post_files("/process-preview", "completo", ["ciencuadras", "fincaraiz", "metro", "web", "palomma"])
    assert response.status_code == 400
    assert "BITRIX_WEBHOOK_URL" in response.json()["error"]


def test_bitrix_failure_returns_502(post_files, monkeypatch):
    repo = BitrixRepository(make_client(FakeBitrix([], fail_with="INVALID_CREDENTIALS")))
    monkeypatch.setattr("src.orchestrator.get_bitrix_repository", lambda: repo)
    response = post_files("/process-preview", "palomma_bitrix", ["palomma"])
    assert response.status_code == 502
    assert "No se pudo consultar Bitrix" in response.json()["error"]


# =========================
# PORTAL / MEDIO
# =========================
def test_repository_translates_portal_list_ids():
    fake = FakeBitrix([lead(1, portal="50"), lead(2, "3002222222", portal="99"), lead(3, "3003333333")],
                      users=[{"ID": "7", "NAME": "Carla", "ACTIVE": True}])
    frame = BitrixRepository(make_client(fake)).prospects()
    portals = frame["Portal / Medio"].astype(object)
    assert portals.where(portals.notna(), None).tolist() == ["Finca Raíz", "99", None]   # ID desconocido -> el ID
