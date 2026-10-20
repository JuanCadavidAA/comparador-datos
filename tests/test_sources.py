import pandas as pd
import pytest

from src.cleaning.identity import KEY_BSUID, KEY_PHONE, KEY_USERNAME, normalize_username
from src.comparisons.palomma_bitrix import run_palomma_bitrix_comparison
from src.sources.bitrix import contacts_index, process_bitrix_prospects
from src.sources.palomma import process_palomma, process_palomma_identities
from src.sources.portals import process_metrocuadrado


@pytest.mark.parametrize("raw, expected", [
    ("@Juan_Perez", "juan_perez"),
    (" juan perez ", "juanperez"),
    ("@ab", None),           # muy corto
    ("", None),
    (None, None),
])
def test_normalize_username(raw, expected):
    assert normalize_username(raw) == expected


def test_palomma_discards_invalid_phones():
    df = pd.DataFrame({
        "Teléfono": ["3001111111", "", "abc"],
        "Estado": ["Pre-cita", "Inactivo", "Pre-cita"],
        "Precio mínimo - Perfilamiento": [1, 2, 3],
        "Precio máximo - Perfilamiento": [10, 20, 30],
    })
    assert process_palomma(df)["clean_phone"].tolist() == ["3001111111"]


def test_palomma_missing_columns_gives_clear_error():
    with pytest.raises(ValueError, match="le faltan las columnas"):
        process_palomma(pd.DataFrame({"Teléfono": ["3001111111"]}))


def test_invalid_phones_do_not_match_each_other():
    """Un teléfono vacío en Palomma no debe 'coincidir' con uno vacío en Bitrix."""
    bitrix = pd.DataFrame({"Teléfono": [None, "xyz"], "Persona responsable": ["A", "B"]})
    assert process_bitrix_prospects(bitrix).empty


def test_bitrix_vendor_and_default_created():
    bitrix = pd.DataFrame({"Teléfono": ["3001111111"], "Responsable": ["Carla"]})
    row = process_bitrix_prospects(bitrix).iloc[0]
    assert row["prospecto"] == "Carla"
    assert row["created_in_bitrix"] == "No encontrado"


def _lookup(index, key_type, key, col):
    rows = index[(index["key_type"] == key_type) & (index["key"] == key)]
    return rows.iloc[0][col] if len(rows) else None


def test_bitrix_contacts_main_phone_first():
    contacts = pd.DataFrame({
        "ID": [1, 2],
        "Teléfono móvil": ["3001111111", "3009999999"],
        "UF_CRM_TE0.": ["3009999999", None],
    })
    index = contacts_index(contacts)
    # 3009999999 aparece en ambos contactos: gana UF_CRM_TE0 (contacto 1)
    assert _lookup(index, KEY_PHONE, "3009999999", "id_crm") == 1


def test_contacts_index_includes_bsuid_and_username():
    contacts = pd.DataFrame({
        "ID": [1, 2, 3],
        "Teléfono": ["3001111111", "+CO.1111111111111111", "3003333333"],
        "BSUID": [None, None, "CO.2222222222222222"],
        "@Nombre de Usuario": [None, None, "@Juan_Perez"],
    })
    index = contacts_index(contacts)
    assert _lookup(index, KEY_BSUID, "CO.1111111111111111", "id_crm") == 2   # BSUID guardado en el teléfono
    assert _lookup(index, KEY_BSUID, "CO.2222222222222222", "id_crm") == 3   # campo BSUID
    assert _lookup(index, KEY_USERNAME, "juan_perez", "id_crm") == 3
    assert _lookup(index, KEY_PHONE, "1111111111111111", "id_crm") is None   # el BSUID no es teléfono


def test_palomma_identities_keeps_whatsapp_only_rows():
    df = pd.DataFrame({
        "Teléfono": ["573001111111", None, None, "573001111111", None],
        "ID de WhatsApp": [None, "CO.1111111111111111", None, None, "co.1111111111111111"],
        "Usuario de WhatsApp": [None, None, "Maria.Gomez", None, None],
        "Estado": ["Pre-cita", "Inactivo", "Nuevo", "Repetido", "Repetido"],
    })
    result = process_palomma_identities(df)
    assert result[KEY_PHONE].tolist() == ["3001111111", None, None]          # repetidos fuera
    assert result[KEY_BSUID].tolist() == [None, "CO.1111111111111111", None]
    assert result[KEY_USERNAME].tolist() == [None, None, "maria.gomez"]
    assert result["estado"].tolist() == ["Pre-cita", "Inactivo", "Nuevo"]


def test_palomma_vs_bitrix_matches_by_priority():
    palomma = pd.DataFrame({
        "Teléfono": ["573001111111", None, None, "573004444444"],
        "ID de WhatsApp": [None, "CO.2222222222222222", None, None],
        "Usuario de WhatsApp": [None, None, "maria", None],
        "Estado": ["Pre-cita", "Redirección humano", "Inactivo", "Pre-cita"],
    })
    prospects = pd.DataFrame({
        "ID": [10, 11, 12],
        "Teléfono": ["+573001111111", None, None],
        "Persona responsable": ["Ana", "Luis", "Sofía"],
        "BSUID": [None, "CO.2222222222222222", None],
        "Usuario de WhatsApp": [None, None, "@Maria"],
    })
    result, metrics = run_palomma_bitrix_comparison(palomma, prospects)

    assert result["Prospecto: coincide por"].tolist() == ["Teléfono", "BSUID", "Usuario", None]
    assert result["ID Prospecto"].tolist() == [10, 11, 12, None]
    assert result["Vendedor"].tolist() == ["Ana", "Luis", "Sofía", None]
    assert metrics["coincidencias_por"] == {"Teléfono": 1, "Usuario": 1, "BSUID": 1}
    assert metrics["no_crm"] == 1 and metrics["no_crm_prioritarios"] == 1


def test_with_phone_only_phone_is_used():
    """Regla: si el registro tiene teléfono, NO se valida por @usuario ni BSUID aunque coincidan."""
    palomma = pd.DataFrame({
        "Teléfono": ["573009999999"],                   # teléfono que no está en Bitrix
        "ID de WhatsApp": ["CO.2222222222222222"],      # BSUID que sí está
        "Usuario de WhatsApp": ["maria"],               # usuario que sí está
        "Estado": ["Pre-cita"],
    })
    prospects = pd.DataFrame({
        "ID": [11], "Teléfono": [None], "Persona responsable": ["Luis"],
        "BSUID": ["CO.2222222222222222"], "Usuario de WhatsApp": ["@maria"],
    })
    result, metrics = run_palomma_bitrix_comparison(palomma, prospects)
    assert result["Prospecto: coincide por"].tolist() == [None]
    assert metrics["no_crm"] == 1


def test_without_phone_username_goes_before_bsuid():
    """Sin teléfono: primero @usuario; el BSUID solo si el usuario no está o no coincide."""
    palomma = pd.DataFrame({
        "Teléfono": [None, None, None],
        "ID de WhatsApp": ["CO.1111111111111111", "CO.1111111111111111", "CO.1111111111111111"],
        "Usuario de WhatsApp": ["maria", "nadie_tiene_este", None],
        "Estado": ["Nuevo", "Nuevo", "Nuevo"],
    })
    prospects = pd.DataFrame({
        "ID": [20, 21], "Teléfono": [None, None], "Persona responsable": ["Por usuario", "Por BSUID"],
        "BSUID": [None, "CO.1111111111111111"], "Usuario de WhatsApp": ["@maria", None],
    })
    result, _ = run_palomma_bitrix_comparison(palomma, prospects)
    # Las 3 filas son personas distintas para Palomma (distinto usuario); cada una sigue la regla
    assert result["Prospecto: coincide por"].tolist() == ["Usuario", "BSUID", "BSUID"]
    assert result["Vendedor"].tolist() == ["Por usuario", "Por BSUID", "Por BSUID"]


def test_metrocuadrado_too_few_columns():
    with pytest.raises(ValueError, match="columnas"):
        process_metrocuadrado(pd.DataFrame([[1, 2, 3]]))


def test_metrocuadrado_no_valid_phones():
    with pytest.raises(ValueError, match="No se encontraron teléfonos válidos"):
        process_metrocuadrado(pd.DataFrame([[0] * 7 + ["abc"]]))
