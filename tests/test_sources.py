import pandas as pd
import pytest

from src.cleaning.identity import KEY_BSUID, KEY_PHONE, KEY_USERNAME, normalize_username
from src.comparisons.palomma_bitrix import run_palomma_bitrix_comparison
from src.sources.bitrix import contacts_index, prospects_index
from src.sources.palomma import process_palomma_identities
from src.sources.portals import process_metrocuadrado, process_portal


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
    assert process_palomma_identities(df)[KEY_PHONE].tolist() == ["3001111111"]


def test_palomma_missing_columns_gives_clear_error():
    with pytest.raises(ValueError, match="le faltan las columnas"):
        process_palomma_identities(pd.DataFrame({"Teléfono": ["3001111111"]}))


def test_invalid_phones_do_not_match_each_other():
    """Un teléfono vacío en Palomma no debe 'coincidir' con uno vacío en Bitrix."""
    bitrix = pd.DataFrame({"Teléfono": [None, "xyz"], "Persona responsable": ["A", "B"]})
    assert prospects_index(bitrix).empty


def test_bitrix_vendor_and_default_created():
    bitrix = pd.DataFrame({"Teléfono": ["3001111111"], "Responsable": ["Carla"]})
    row = prospects_index(bitrix).iloc[0]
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


def test_metrocuadrado_unknown_format():
    with pytest.raises(ValueError, match="No se reconoce el archivo de Metrocuadrado"):
        process_metrocuadrado(pd.DataFrame([[1, 2, 3]]))


def test_metrocuadrado_current_format_with_header():
    """Formato actual 'contactos_recibidos': encabezado y el código del inmueble parece un teléfono."""
    raw = pd.DataFrame([
        ["Nombre", "Telefono", "Correo electrónico", "Inmueble", "Fecha"],
        ["Ana", "3001234567", "ana@x.co", "1234-M1234567", "2026-10-01"],
        ["Luis", "573109876543", "luis@x.co", "1234-M7654321", "2026-10-02"],
    ])   # así llega: leído sin encabezado (header=None)
    result = process_metrocuadrado(raw)
    assert result["clean_phone"].tolist() == ["3001234567", "3109876543"]
    assert set(result["source"]) == {"Metrocuadrado"}


def test_metrocuadrado_old_format_without_header_still_works():
    raw = pd.DataFrame([["a"] * 7 + ["3001234567"], ["b"] * 7 + ["3109876543"]])
    assert process_metrocuadrado(raw)["clean_phone"].tolist() == ["3001234567", "3109876543"]


def test_metrocuadrado_no_valid_phones():
    with pytest.raises(ValueError, match="No se encontraron teléfonos válidos"):
        process_metrocuadrado(pd.DataFrame([[0] * 7 + ["abc"]]))



def test_portal_attribution_compares_palomma_origin_with_bitrix_portal():
    palomma = pd.DataFrame({
        "Teléfono": ["573001111111", "573002222222", "573003333333", "573004444444"],
        "Estado": ["Inactivo"] * 4,
        "Origen": ["Finca Raíz", "Finca Raíz", "Finca Raíz", "Ciencuadras"],
    })
    prospects = pd.DataFrame({
        "ID": [1, 2, 4],
        "Teléfono": ["3001111111", "3002222222", "3004444444"],
        "Persona responsable": ["A", "B", "C"],
        "Portal / Medio": ["Finca Raiz", "WhatsApp", None],
    })
    result, metrics = run_palomma_bitrix_comparison(palomma, prospects)

    assert result["Origen Palomma"].tolist() == ["Finca Raíz", "Finca Raíz", "Finca Raíz", "Ciencuadras"]
    assert result["Portal / Medio en Bitrix"].tolist() == ["Finca Raiz", "WhatsApp", None, None]
    finca = next(item for item in metrics["atribucion_portal"] if item["origen"] == "Finca Raíz")
    assert finca == {"origen": "Finca Raíz", "personas": 3, "en_crm": 2, "con_prospecto": 2, "mismo_portal": 1,
                     "en_bitrix": [["Finca Raiz", 1], ["WhatsApp", 1]]}
    ciencuadras = next(item for item in metrics["atribucion_portal"] if item["origen"] == "Ciencuadras")
    assert ciencuadras["en_bitrix"] == [["Sin dato", 1]] and ciencuadras["mismo_portal"] == 0



# =========================
# MODO PORTALES: PUENTE POR BITRIX
# =========================
from src.comparisons.full import run_full_comparison   # noqa: E402


def test_portal_lead_found_in_palomma_through_bitrix_username_and_bsuid():
    """
    El portal solo trae teléfono. En Palomma la persona escribió por WhatsApp sin número (solo @usuario o BSUID).
    Bitrix tiene un contacto con el teléfono del portal Y el @usuario/BSUID: ese es el puente.
    """
    portal = pd.DataFrame({"Teléfono": ["3001111111", "3002222222", "3003333333", "3004444444", "3005555555"]})
    palomma = pd.DataFrame({
        "Teléfono": ["573001111111", None, None, None, "573009999999"],
        "Usuario de WhatsApp": [None, "maria_g", None, "pedro", None],
        "ID de WhatsApp": [None, "CO.2222222222222222", "CO.3333333333333333", None, "CO.5555555555555555"],
        "Estado": ["Pre-cita", "Inactivo", "Redirección humano", "Nuevo", "Inactivo"],
    })
    prospects = pd.DataFrame({"ID": [10], "Teléfono": ["3001111111"], "Persona responsable": ["Ana"]})
    contacts = pd.DataFrame({
        "ID": [20, 21, 22, 23],
        "Teléfono": ["3002222222", "3003333333", "3004444444", "3005555555"],
        "@Nombre de Usuario": ["@Maria_G", None, None, None],
        "BSUID": ["CO.2222222222222222", "CO.3333333333333333", None, "CO.5555555555555555"],
    })
    result, metrics = run_full_comparison([(portal, "Ciencuadras")], palomma, prospects, contacts)
    by_phone = result.set_index("Teléfono")

    assert by_phone.loc["3001111111", "Palomma: coincide por"] == "Teléfono"
    assert by_phone.loc["3002222222", "Palomma: coincide por"] == "Usuario (vía Bitrix)"   # @usuario antes que BSUID
    assert by_phone.loc["3002222222", "Usuario / BSUID Palomma"] == "maria_g"
    assert by_phone.loc["3003333333", "Palomma: coincide por"] == "BSUID (vía Bitrix)"
    assert by_phone.loc["3003333333", "Estado Palomma"] == "Redirección humano"
    # 3004444444: su contacto no tiene @usuario ni BSUID -> no hay puente
    assert by_phone.loc["3004444444", "Resultado"] == "Solo en Bitrix"
    # 3005555555: el BSUID es de una persona de Palomma CON teléfono (otro) -> regla: no se usa el puente
    assert by_phone.loc["3005555555", "Resultado"] == "Solo en Bitrix"

    assert by_phone.loc["3001111111", "Bitrix: dónde está"] == "Solo prospecto"
    assert by_phone.loc["3002222222", "Bitrix: dónde está"] == "Solo contacto"
    assert metrics["palomma_encontrado_por"] == {"Teléfono": 1, "Usuario (vía Bitrix)": 1, "BSUID (vía Bitrix)": 1}
    assert metrics["coinciden_palomma"] == 3 and metrics["coinciden_bitrix"] == 5 and metrics["solo_externos"] == 0


def test_full_mode_without_contacts_still_works():
    portal = pd.DataFrame({"Teléfono": ["3001111111", "3002222222"]})
    palomma = pd.DataFrame({"Teléfono": ["573001111111"], "Estado": ["Inactivo"]})
    prospects = pd.DataFrame({"Teléfono": ["3002222222"], "Persona responsable": ["Ana"]})
    result, metrics = run_full_comparison([(portal, "FincaRaiz")], palomma, prospects)
    assert result["Resultado"].tolist() == ["Solo en Palomma", "Solo en Bitrix"]



# =========================
# ARCHIVOS CON FORMATOS DIFÍCILES
# =========================
def test_portal_with_title_rows_before_header():
    """Algunos portales ponen un título y una fila vacía antes de la tabla."""
    raw = pd.DataFrame({
        "Reporte de contactos FincaRaíz": ["Generado 2026-10-20", None, "Nombre", "Ana", "Luis"],
        "Unnamed: 1": [None, None, "Teléfono", "3001234567", "3109876543"],
    })   # así lo deja pandas: la primera fila (título) quedó como encabezado
    result = process_portal(raw, "FincaRaiz")
    assert result["clean_phone"].tolist() == ["3001234567", "3109876543"]


def test_portal_without_valid_phones_gives_clear_error():
    with pytest.raises(ValueError, match="no tiene teléfonos válidos"):
        process_portal(pd.DataFrame({"Teléfono": ["abc", None]}), "Ciencuadras")


def test_palomma_without_any_key_gives_clear_error():
    with pytest.raises(ValueError, match="ningún registro con teléfono"):
        process_palomma_identities(pd.DataFrame({"Teléfono": ["", "abc"], "Estado": ["Nuevo", "Nuevo"]}))


def test_csv_with_semicolons_and_windows_encoding():
    """CSV guardado desde Excel en español: separador ';' y tildes en latin-1."""
    import io

    from src.loaders import read_upload

    class Upload:
        filename = "web.csv"
        file = io.BytesIO("Nombre;Teléfono;Correo\nMaría;300 123 4567;m@x.co\nJosé;3109876543;j@x.co\n".encode("latin-1"))

    df = read_upload(Upload(), "Página Web")
    assert list(df.columns) == ["Nombre", "Teléfono", "Correo"]
    assert df["Nombre"].tolist() == ["María", "José"]
