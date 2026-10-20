"""Procesamiento de la exportación del CRM Palomma."""

import pandas as pd

from src.cleaning.columns import detect_phone_column, normalize_columns, require_columns, require_phone_column
from src.cleaning.identity import KEY_BSUID, KEY_PHONE, KEY_PRIORITY, KEY_USERNAME, find_columns, first_key
from src.cleaning.phones import add_clean_phone, display_value
from src.config import BSUID_COLUMNS, PALOMMA_RENAME, USERNAME_COLUMNS

OUTPUT_COLUMNS = ["clean_phone", "palomma_phone", "estado", "canon_min", "canon_max"]


def process_palomma(df):
    """
    Modo completo (portales): un registro por teléfono válido con su estado y rango de canon.
    Los portales solo traen teléfono, así que aquí no se usan BSUID ni @usuario.
    """
    df = normalize_columns(df).rename(columns=PALOMMA_RENAME)

    phone_col = require_phone_column(df, "Palomma")
    require_columns(df, ["estado", "canon_min", "canon_max"], "Palomma")

    df["palomma_phone"] = df[phone_col].map(display_value)
    df = add_clean_phone(df, phone_col)

    return df[OUTPUT_COLUMNS].drop_duplicates(subset=["clean_phone"])


def process_palomma_identities(df):
    """
    Modo Palomma vs Bitrix: un registro por persona con sus tres claves (teléfono, BSUID, @usuario).

    Se conservan también los registros sin teléfono que tienen BSUID o @usuario.
    Personas repetidas: se toma la primera aparición de su clave principal.
    """
    df = normalize_columns(df).rename(columns=PALOMMA_RENAME)
    require_columns(df, ["estado"], "Palomma")

    phone_col = detect_phone_column(df)
    bsuid_cols = find_columns(df, BSUID_COLUMNS)
    username_cols = find_columns(df, USERNAME_COLUMNS)
    if not (phone_col or bsuid_cols or username_cols):
        raise ValueError("El archivo de Palomma no tiene columna de teléfono, ID de WhatsApp ni usuario de WhatsApp")

    out = pd.DataFrame(index=df.index)
    out["palomma_phone"] = df[phone_col].map(display_value) if phone_col else None
    out[KEY_PHONE] = first_key(df, [phone_col] if phone_col else [], KEY_PHONE)
    out[KEY_BSUID] = first_key(df, bsuid_cols, KEY_BSUID)
    out[KEY_USERNAME] = first_key(df, username_cols, KEY_USERNAME)
    out["estado"] = df["estado"]

    # Clave principal de la persona: teléfono, si no @usuario, si no BSUID
    identity = pd.Series([None] * len(out), index=out.index, dtype=object)
    for key in KEY_PRIORITY:
        tagged = out[key].map(lambda v, k=key: f"{k}:{v}" if pd.notna(v) else None).astype(object)
        identity = identity.where(identity.notna(), tagged)

    out = out[identity.notna()]
    return out.loc[~identity[identity.notna()].duplicated()]
