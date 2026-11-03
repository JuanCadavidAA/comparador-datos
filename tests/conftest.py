"""Datos de prueba que imitan las exportaciones reales, incluidos casos sucios."""

import pandas as pd
import pytest
from fastapi.testclient import TestClient

from main import app


@pytest.fixture(autouse=True)
def no_bitrix_api(monkeypatch):
    """Las pruebas nunca llaman la API real de Bitrix, aunque exista un .env con el webhook."""
    monkeypatch.setattr("src.orchestrator.get_bitrix_repository", lambda: None)
    monkeypatch.setattr("src.api.routes.get_bitrix_repository", lambda: None)
    monkeypatch.setattr("src.orchestrator.get_metrocuadrado_repository", lambda: None)
    monkeypatch.setattr("src.api.routes.get_metrocuadrado_repository", lambda: None)
    monkeypatch.setattr("src.orchestrator.get_sharepoint_repository", lambda: None)
    monkeypatch.setattr("src.api.routes.get_sharepoint_repository", lambda: None)


@pytest.fixture
def client():
    return TestClient(app)


@pytest.fixture
def sample_files(tmp_path):
    """Crea los archivos de entrada y devuelve {campo_del_formulario: ruta}."""
    files = {}

    files["ciencuadras"] = tmp_path / "ciencuadras.xlsx"
    pd.DataFrame({
        "Nombre": ["Ana", "Luis", "Sin tel", "Notacion"],
        "Teléfono": ["300 111 1111", "+57 310 222 2222", None, 3.001234567e9],
    }).to_excel(files["ciencuadras"], index=False)

    files["fincaraiz"] = tmp_path / "fincaraiz.xlsx"
    pd.DataFrame({
        "Nombre": ["Pedro", "Repetido", "Link"],
        "Telefono contacto": ["3203333333", "3001111111", "http://x.com/3001112222"],
    }).to_excel(files["fincaraiz"], index=False)

    files["metro"] = tmp_path / "metro.xlsx"
    pd.DataFrame([
        ["a", "b", "c", "d", "e", "f", "g", "3154444444"],
        ["a", "b", "c", "d", "e", "f", "g", "573165555555"],
        ["a", "b", "c", "d", "e", "f", "g", "123"],
    ]).to_excel(files["metro"], index=False, header=False)

    files["web"] = tmp_path / "web.csv"
    pd.DataFrame({
        "email": ["x@y.com", "z@y.com"],
        "telefono": ["3176666666", "3008888888"],
    }).to_csv(files["web"], index=False)

    files["palomma"] = tmp_path / "palomma.xlsx"
    pd.DataFrame({
        "Teléfono": ["3001111111", "573203333333", "", "abc", "3008888888", "3189999999", "3190000000"],
        "Estado": ["Pre-cita", "Inactivo", "Pre-cita", "Redirección humano", None, "Redirección humano", "Cerrado"],
        "Precio mínimo - Perfilamiento": [1, 2, 3, 4, 5, 6, 7],
        "Precio máximo - Perfilamiento": [10, 20, 30, 40, 50, 60, 70],
    }).to_excel(files["palomma"], index=False)

    files["bitrix"] = tmp_path / "bitrix.xlsx"
    pd.DataFrame({
        "Teléfono": ["3001111111", "3154444444", None, "xyz", "3189999999"],
        "Creado": ["2026-01-01", "2026-02-01", "2026-03-01", "2026-04-01", "2026-05-01"],
        "Persona responsable": ["Carla", "Mario", "Sofía", "Luis", "Ana"],
    }).to_excel(files["bitrix"], index=False)

    # Bitrix exporta "Excel" que en realidad es HTML
    files["bitrix_contactos"] = tmp_path / "bitrix_contactos.xls"
    contacts = pd.DataFrame({
        "ID": [101, 102, 103],
        "Teléfono móvil": ["3203333333", None, "3001111111"],
        "UF_CRM_TE0.": ["3189999999", "3176666666", None],
    })
    files["bitrix_contactos"].write_text(contacts.to_html(index=False), encoding="utf-8")

    return files


@pytest.fixture
def post_files(client, sample_files):
    """Envía al endpoint los archivos indicados en el modo indicado."""
    def _post(endpoint, mode, fields):
        upload = [(field, (sample_files[field].name, sample_files[field].read_bytes())) for field in fields]
        return client.post(endpoint, data={"modo": mode}, files=upload)
    return _post
