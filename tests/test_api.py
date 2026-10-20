import io

import pandas as pd

PORTALS = ["ciencuadras", "fincaraiz", "metro", "web"]
FULL = PORTALS + ["palomma", "bitrix"]
PB = ["palomma", "bitrix", "bitrix_contactos"]


def test_index_is_served(client):
    response = client.get("/")
    assert response.status_code == 200
    assert "Comparador de datos" in response.text
    assert response.headers["cache-control"].startswith("no-cache")


def test_full_preview_metrics(post_files):
    body = post_files("/process-preview", "completo", FULL).json()

    assert body["success"] is True
    # "+57 310 222 2222" (con espacios) también cuenta: 8 teléfonos únicos
    assert body["metrics"]["total_externos"] == 8
    assert body["metrics"]["coinciden_palomma"] == 3
    assert body["metrics"]["coinciden_bitrix"] == 2
    assert body["metrics"]["coinciden_ambos"] == 1
    assert body["metrics"]["solo_externos"] == 4
    assert set(body["metrics"]["desglose_origen"]) == {"Ciencuadras", "FincaRaiz", "Metrocuadrado", "PaginaWeb"}


def test_palomma_bitrix_preview_metrics(post_files):
    body = post_files("/process-preview", "palomma_bitrix", PB).json()

    assert body["metrics"] == {
        "total_palomma": 5,
        "en_prospectos": 2,
        "en_contactos": 3,
        "en_ambos": 2,
        "no_crm": 2,
        "no_crm_prioritarios": 0,
        "coincidencias_por": {"Teléfono": 3, "BSUID": 0, "Usuario": 0},
        "palomma_por_clave": {"con_telefono": 5, "solo_whatsapp": 0},
        "atribucion_portal": [],
        "fuente_bitrix": "Prospectos: archivo · Contactos: archivo",
    }
    assert list(body["data"][0]) == [
        "Resultado", "Prioritario",
        "Teléfono Palomma", "BSUID Palomma", "Usuario Palomma", "Estado Palomma", "Origen Palomma",
        "Prospecto: coincide por", "ID Prospecto", "Prospecto: dato en Bitrix", "Vendedor", "Portal / Medio en Bitrix",
        "Contacto: coincide por", "ID Contacto", "Contacto: dato en Bitrix",
    ]


def test_excel_download(post_files):
    response = post_files("/process-excel", "completo", FULL)
    assert response.status_code == 200
    df = pd.read_excel(io.BytesIO(response.content))
    assert len(df) == 8


def test_filtered_excel_only_keeps_target_states(post_files):
    response = post_files("/process-excel-filtered", "palomma_bitrix", PB)
    df = pd.read_excel(io.BytesIO(response.content))
    states = set(df["Estado Palomma"].str.lower())
    assert states <= {"pre-cita", "redirección humano", "redireccion humano", "inactivo"}
    assert len(df) == 3


def test_bad_file_returns_clear_400(client, sample_files):
    files = [
        ("palomma", ("web.csv", sample_files["web"].read_bytes())),   # archivo equivocado
        ("bitrix", ("bitrix.xlsx", sample_files["bitrix"].read_bytes())),
    ]
    response = client.post("/process-preview", data={"modo": "palomma_bitrix"}, files=files)
    assert response.status_code == 400
    assert response.json() == {
        "success": False,
        "error": "Al archivo de Palomma le faltan las columnas: estado",
    }


def test_unknown_mode_returns_400(post_files):
    response = post_files("/process-preview", "otro", PB)
    assert response.status_code == 400


# =========================
# VISTA EN PANTALLA: /api/comparar y /api/exportar
# =========================
def test_compare_returns_all_rows_with_result_column(post_files):
    body = post_files("/api/comparar", "palomma_bitrix", PB).json()

    assert body["modo"] == "palomma_bitrix"
    assert body["columnas"][:2] == ["Resultado", "Prioritario"]
    assert len(body["filas"]) == body["metrics"]["total_palomma"] == 5
    resultados = [fila[0] for fila in body["filas"]]
    assert resultados.count("No está en el CRM") == body["metrics"]["no_crm"]


def test_compare_full_mode_uses_friendly_column_names(post_files):
    body = post_files("/api/comparar", "completo", FULL).json()

    assert body["columnas"] == [
        "Resultado", "Teléfono", "Portal", "Palomma: coincide por", "Teléfono Palomma", "Usuario / BSUID Palomma",
        "Estado Palomma", "Canon mínimo", "Canon máximo", "Bitrix: dónde está", "ID Prospecto", "Vendedor",
        "Creado en Bitrix", "Portal / Medio en Bitrix", "ID Contacto",
    ]
    resultados = [fila[0] for fila in body["filas"]]
    assert resultados.count("En ningún CRM") == body["metrics"]["solo_externos"]
    assert resultados.count("En Palomma y Bitrix") == body["metrics"]["coinciden_ambos"]


def test_export_returns_the_rows_on_screen(client):
    response = client.post("/api/exportar", json={
        "nombre": "No están en el CRM",
        "columnas": ["Resultado", "Teléfono Palomma"],
        "filas": [["No está en el CRM", "573001111111"], ["No está en el CRM", None]],
    })
    assert response.status_code == 200
    assert "No_estan_en_el_CRM.xlsx" in response.headers["content-disposition"]
    df = pd.read_excel(io.BytesIO(response.content), dtype=str)
    assert df.shape == (2, 2)


def test_export_rejects_rows_with_wrong_length(client):
    response = client.post("/api/exportar", json={"columnas": ["A", "B"], "filas": [["solo uno"]]})
    assert response.status_code == 400


def test_full_mode_works_with_a_single_portal(post_files):
    """No hace falta subir los cuatro portales: con uno basta."""
    response = post_files("/api/comparar", "completo", ["fincaraiz", "palomma", "bitrix"])
    assert response.status_code == 200
    metrics = response.json()["metrics"]
    assert list(metrics["desglose_origen"]) == ["FincaRaiz"]


def test_full_mode_without_portals_returns_clear_400(post_files):
    response = post_files("/api/comparar", "completo", ["palomma", "bitrix"])
    assert response.status_code == 400
    assert response.json()["error"] == "No se cargó ningún archivo de portales"
