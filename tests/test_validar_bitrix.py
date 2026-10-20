"""Prueba del script de validación con un Bitrix simulado que tiene un caso de cada tipo."""

import re

import pandas as pd

from scripts import validar_bitrix as v
from src.integrations.bitrix_client import BitrixClient
from src.integrations.bitrix_repository import contacts_to_frame, leads_to_frame
from tests.test_bitrix_api import FakeResponse

LB, LU = "UF_CRM_1788446092051", "UF_CRM_1788446081893"     # prospecto: BSUID / @usuario
CB, CU = "UF_CRM_1788445889871", "UF_CRM_1786458989056"     # contacto:  BSUID / @usuario


class FakeBitrixByMethod:
    """Bitrix simulado con prospectos y contactos separados; respeta HAS_PHONE y 'campo no vacío'."""

    def __init__(self, leads, contacts):
        self.data = {"crm.lead.list": leads, "crm.contact.list": contacts}

    def post(self, url, json, timeout):
        method = url.rsplit("/", 1)[-1].removesuffix(".json")
        if method == "user.get":
            return FakeResponse({"error": "insufficient_scope"}, 401)

        results = {}
        for key, command in json["cmd"].items():
            list_method = command.split("?")[0]
            records = sorted(self.data[list_method], key=lambda r: int(r["ID"]))
            if "filter[HAS_PHONE]=Y" in command:
                records = [r for r in records if r.get("PHONE")]
            for field in re.findall(r"filter\[!(\w+)\]=(?:&|$)", command):
                records = [r for r in records if r.get(field)]
            after = re.search(r"filter\[>ID\]=([^&]*)", command).group(1)
            if after.startswith("$result"):
                ref, idx = re.match(r"\$result\[(c\d+)\]\[(\d+)\]", after).groups()
                previous = results[ref]
                after = previous[int(idx)]["ID"] if int(idx) < len(previous) else ""
            start_id = int(after) if after else 0
            results[key] = [r for r in records if int(r["ID"]) > start_id][:50]
        return FakeResponse({"result": {"result": results, "result_error": []}})


def phone(value):
    return [{"VALUE": value}]


LEADS = [
    {"ID": "100", "PHONE": phone("+573001111111"), "CONTACT_ID": "40"},   # A por teléfono
    {"ID": "102", "PHONE": phone("+573009999999")},                       # B: distinto, pero...
    {"ID": "104", "PHONE": phone("+573002222222")},                       # ...está en otro prospecto
    {"ID": "106", "PHONE": []},                                           # C: sin datos y no está
    {"ID": "110", "PHONE": [], LB: "CO.1111111111111111"},                # A por BSUID (sin teléfono)
    {"ID": "112", "PHONE": [], LU: "@maria_g"},                           # A por @usuario
    {"ID": "114", "PHONE": []},                                           # B: lo encuentra por BSUID del contacto
]
CONTACTS = [
    {"ID": "40", "UF_CRM_TE0": "+573001111111", "PHONE": phone("+573001111111")},
    {"ID": "50", "UF_CRM_TE0": "", "PHONE": phone("+CO.3333333333333333")},
]


def palomma_file(tmp_path):
    path = tmp_path / "palomma.xlsx"
    pd.DataFrame({
        "Teléfono":            ["573001111111", "573002222222", "573003333333", "573005555555", None, None, None, None],
        "ID de WhatsApp":      [None, None, None, None, "CO.1111111111111111", None, "CO.3333333333333333", None],
        "Usuario de WhatsApp": [None, None, None, None, None, "Maria_G", None, None],
        "ID CRM":              ["100", "102", "106", "999", "110", "112", "114", "116"],
        "Estado":              ["Pre-cita"] * 8,
    }).to_excel(path, index=False)
    return path


def test_validation_report_classifies_every_case(tmp_path, capsys):
    client = BitrixClient("https://x/rest/1/t/", session=FakeBitrixByMethod(LEADS, CONTACTS), sleep=lambda s: None)

    leads, contacts, all_leads, users = v.download(client)
    v.bitrix_quality(leads, contacts)
    raw, df = v.load_palomma(palomma_file(tmp_path))
    lead_frame, contact_frame = leads_to_frame(leads, users), contacts_to_frame(contacts)
    metrics = v.run_app(raw, lead_frame, contact_frame)
    v.cross_check(df, all_leads, lead_frame, contact_frame)
    out = capsys.readouterr().out

    # La app descarga prospectos con teléfono, con BSUID o con @usuario (no el 106 ni el 114)
    assert re.search(r"Prospectos que usa la app.*\s5\s+IDs únicos: OK", out)
    assert "contados en 'todos'" in out and "DIFERENCIA" not in out
    assert "SIN PERMISO" in out

    expected = {
        "A. Coincide con su prospecto por BSUID": 1,
        "A. Coincide con su prospecto por Teléfono": 1,
        "A. Coincide con su prospecto por Usuario": 1,
        "B. No coincide con su prospecto, pero la app lo encuentra en el CRM": 2,
        "C. No coincide con su prospecto y no está en el CRM": 1,
        "E2. El ID CRM ya no existe y no está en el CRM": 2,   # 999 y 116
    }
    for label, count in expected.items():
        assert re.search(re.escape(label) + rf"\s+{count}\s+\(", out), label

    assert "casos 'A' que la app encuentra en Prospectos" in out and "3 / 3   OK" in out
    assert metrics["coincidencias_por"] == {"Teléfono": 2, "BSUID": 2, "Usuario": 1}
    # El reporte no muestra teléfonos, BSUID ni usuarios
    assert not re.search(r"3\d{9}|CO\.\d|maria", out, re.IGNORECASE)


def test_validation_report_portal_mode(tmp_path, capsys):
    client = BitrixClient("https://x/rest/1/t/", session=FakeBitrixByMethod(LEADS, CONTACTS), sleep=lambda s: None)
    leads, contacts, _, users = v.download(client)
    raw, _ = v.load_palomma(palomma_file(tmp_path))
    portal = tmp_path / "contactos.xlsx"
    pd.DataFrame({"Nombre": ["Ana", "Luis"], "Teléfono": ["3001112233", "3209998877"]}).to_excel(portal, index=False)

    files = v.parse_portals([f'metro="{portal}"'])
    capsys.readouterr()
    v.run_portals(files, raw, leads_to_frame(leads, users), contacts_to_frame(contacts))
    out = capsys.readouterr().out

    assert "6. MODO PORTALES" in out
    assert re.search(r"Leads de portales.*\s2$", out, re.MULTILINE)
    assert "Metrocuadrado: en Palomma / en Bitrix / solo portal" in out
    assert not re.search(r"3\d{9}|CO\.\d|maria", out, re.IGNORECASE)


def test_validation_portal_argument_errors(tmp_path):
    import pytest

    with pytest.raises(SystemExit, match="NOMBRE=ruta"):
        v.parse_portals(["otro=x.xlsx"])
    with pytest.raises(SystemExit, match="No existe el archivo"):
        v.parse_portals([f"metro={tmp_path / 'no.xlsx'}"])
