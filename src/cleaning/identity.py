"""
Claves para reconocer a la misma persona en Palomma y en Bitrix.

Regla de negocio:
    1. Teléfono  (normalizado, sin 57). Si el registro tiene teléfono, se valida SOLO por teléfono.
    2. Usuario   (@usuario de WhatsApp, en minúsculas y sin "@"). Solo si NO tiene teléfono.
    3. BSUID     (ID de WhatsApp: "CO.1234567890123456"). Última opción: sin teléfono y sin
                 coincidencia por @usuario.
"""

import re

import pandas as pd

from src.cleaning.phones import clean_phone_number, display_value, normalize_whatsapp_id
from src.config import MIN_USERNAME_LENGTH

KEY_PHONE = "Teléfono"
KEY_BSUID = "BSUID"
KEY_USERNAME = "Usuario"
KEY_PRIORITY = [KEY_PHONE, KEY_USERNAME, KEY_BSUID]
FALLBACK_KEYS = [KEY_USERNAME, KEY_BSUID]   # solo para registros sin teléfono


def normalize_username(value):
    """'@Juan_Perez ' -> 'juan_perez'; None si está vacío o es muy corto."""
    if value is None or pd.isna(value):
        return None
    text = re.sub(r"\s+", "", str(value)).lower().lstrip("@")
    if text in ("", "nan", "none") or len(text) < MIN_USERNAME_LENGTH:
        return None
    return text


NORMALIZERS = {
    KEY_PHONE: clean_phone_number,
    KEY_BSUID: normalize_whatsapp_id,
    KEY_USERNAME: normalize_username,
}


def strip_dots(name):
    return str(name).replace(".", "").strip()


def find_columns(df, options):
    """Columnas cuyo nombre (sin puntos) está en options, en el orden del DataFrame."""
    return [col for col in df.columns if strip_dots(col) in options]


def first_key(df, columns, key_type):
    """Por cada fila, la primera clave válida entre las columnas indicadas."""
    normalize = NORMALIZERS[key_type]
    result = pd.Series([None] * len(df), index=df.index, dtype=object)
    for col in columns:
        values = df[col].map(normalize).astype(object)
        result = result.where(result.notna(), values)
    # Vacíos siempre como None (no NaN), para que las comparaciones sean claras
    return result.astype(object).where(result.notna(), None)


def build_index(df, key_columns, info_columns):
    """
    Tabla de búsqueda: una fila por (tipo de clave, clave) con la información del registro.

    key_columns: {KEY_PHONE: [...], KEY_BSUID: [...], KEY_USERNAME: [...]} -> columnas de df
                 donde buscar cada clave (en orden de prioridad).
    info_columns: columnas de df que se devuelven cuando hay coincidencia.
    "valor" guarda el dato original de Bitrix con el que coincidió.
    Si una clave aparece en varios registros, gana el primero (menor ID).
    """
    frames = []
    for key_type, columns in key_columns.items():
        normalize = NORMALIZERS[key_type]
        for col in columns:
            part = df[info_columns].copy()
            part["key_type"] = key_type
            part["key"] = df[col].map(normalize)
            part["valor"] = df[col].map(display_value)
            frames.append(part[part["key"].notna()])

    columns = ["key_type", "key", "valor", *info_columns]
    if not frames:
        return pd.DataFrame(columns=columns)
    index = pd.concat(frames, ignore_index=True)
    return index.drop_duplicates(subset=["key_type", "key"])[columns]


def allowed_keys(row_keys):
    """Claves que se pueden usar para un registro según la regla de negocio (ver arriba)."""
    phone = row_keys.get(KEY_PHONE)
    return [KEY_PHONE] if phone is not None and pd.notna(phone) and phone != "" else FALLBACK_KEYS


def match_by_priority(keys, index, info_columns):
    """
    keys: DataFrame con columnas KEY_PHONE, KEY_USERNAME, KEY_BSUID (claves ya normalizadas).
    Devuelve un DataFrame alineado con keys: "match" (clave con la que coincidió),
    "valor" (dato en Bitrix) e info_columns. Sin coincidencia -> todo None.

    Registros con teléfono: solo se buscan por teléfono.
    Registros sin teléfono: primero por @usuario y, si no coincide, por BSUID.
    """
    out = pd.DataFrame(None, index=keys.index, columns=["match", "valor", *info_columns], dtype=object)
    has_phone = keys[KEY_PHONE].notna()

    for key_type in KEY_PRIORITY:
        lookup = index[index["key_type"] == key_type].set_index("key")
        if lookup.empty:
            continue
        eligible = has_phone if key_type == KEY_PHONE else ~has_phone
        pending = out["match"].isna() & eligible & keys[key_type].notna()
        candidates = keys.loc[pending, key_type]
        hits = candidates[candidates.isin(lookup.index)]
        if hits.empty:
            continue
        out.loc[hits.index, "match"] = key_type
        for col in ["valor", *info_columns]:
            out.loc[hits.index, col] = hits.map(lookup[col]).to_numpy()

    return out
