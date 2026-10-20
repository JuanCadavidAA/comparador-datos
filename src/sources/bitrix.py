"""Procesamiento de los datos de Bitrix24 (Prospectos y Contactos), vengan de archivo o de la API."""

from src.cleaning.columns import first_matching_column, normalize_columns, require_phone_column
from src.cleaning.identity import KEY_BSUID, KEY_PHONE, KEY_USERNAME, build_index, find_columns, strip_dots
from src.cleaning.phones import add_clean_phone, display_value
from src.config import (
    BITRIX_RENAME,
    BSUID_COLUMNS,
    CONTACT_ID_OPTIONS,
    CONTACT_MAIN_PHONE_COLUMN,
    CONTACT_PHONE_HINTS,
    NOT_FOUND,
    USERNAME_COLUMNS,
    VENDOR_COLUMN_OPTIONS,
)

PROSPECT_COLUMNS = ["clean_phone", "bitrix_phone", "created_in_bitrix", "prospecto"]


# =========================
# PROSPECTOS
# =========================
def _prepare_prospects(df):
    """Columnas normalizadas + fecha de creación y vendedor (o 'No encontrado')."""
    df = normalize_columns(df).rename(columns=BITRIX_RENAME)

    if "created_in_bitrix" not in df.columns:
        df["created_in_bitrix"] = NOT_FOUND

    vendor_col = first_matching_column(df, VENDOR_COLUMN_OPTIONS)
    df["prospecto"] = df[vendor_col] if vendor_col else NOT_FOUND
    df["lead_id"] = df["id"] if "id" in df.columns else None
    return df


def process_bitrix_prospects(df):
    """Modo completo (portales): un registro por teléfono válido, con fecha de creación y vendedor."""
    df = _prepare_prospects(df)
    phone_col = require_phone_column(df, "Bitrix Prospectos")

    df["bitrix_phone"] = df[phone_col].map(display_value)
    df = add_clean_phone(df, phone_col)

    return df[PROSPECT_COLUMNS].drop_duplicates(subset=["clean_phone"])


def prospects_index(df):
    """Modo Palomma vs Bitrix: tabla de búsqueda de prospectos por teléfono, BSUID y @usuario."""
    df = _prepare_prospects(df)
    phone_cols = [col for col in [require_phone_column(df, "Bitrix Prospectos")]]
    key_columns = {
        KEY_PHONE: phone_cols,
        KEY_BSUID: find_columns(df, BSUID_COLUMNS) + phone_cols,   # el BSUID a veces está en el teléfono
        KEY_USERNAME: find_columns(df, USERNAME_COLUMNS),
    }
    return build_index(df, key_columns, ["lead_id", "prospecto", "created_in_bitrix"])


# =========================
# CONTACTOS
# =========================
def _find_contact_id_column(df):
    """Columna ID según CONTACT_ID_OPTIONS (en orden de prioridad), ignorando puntos."""
    for option in CONTACT_ID_OPTIONS:
        for col in df.columns:
            if strip_dots(col) == option:
                return col
    return None


def _find_contact_phone_columns(df):
    """Todas las columnas que parecen teléfono, con la principal (UF_CRM_TE0) primero."""
    excluded = set(find_columns(df, BSUID_COLUMNS + USERNAME_COLUMNS))
    main, others = [], []
    for col in df.columns:
        if col in excluded:
            continue
        name = strip_dots(col)
        if name == CONTACT_MAIN_PHONE_COLUMN:
            main.append(col)
        elif any(hint in name for hint in CONTACT_PHONE_HINTS):
            others.append(col)
    return main + others


def contacts_index(df):
    """
    Tabla de búsqueda de contactos. Un contacto puede tener varios teléfonos (móvil, trabajo, etc.),
    su BSUID y su @usuario: cada uno es una clave que apunta al mismo ID CRM.
    """
    df = normalize_columns(df)

    id_col = _find_contact_id_column(df)
    df["id_crm"] = df[id_col] if id_col else NOT_FOUND

    phone_cols = _find_contact_phone_columns(df)
    key_columns = {
        KEY_PHONE: phone_cols,
        KEY_BSUID: find_columns(df, BSUID_COLUMNS) + phone_cols,
        KEY_USERNAME: find_columns(df, USERNAME_COLUMNS),
    }
    return build_index(df, key_columns, ["id_crm"])
