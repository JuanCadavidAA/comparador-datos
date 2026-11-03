"""Utilidades para normalizar y encontrar columnas en los archivos de entrada."""

import unicodedata

import pandas as pd


def normalize_text(value):
    """'Finca Raíz ' -> 'finca raiz' (minúsculas, sin tildes ni espacios repetidos). Vacío -> ""."""
    if value is None or (not isinstance(value, str) and pd.isna(value)):
        return ""
    text = unicodedata.normalize("NFKD", str(value)).encode("ascii", "ignore").decode()
    return " ".join(text.lower().split())


def normalize_columns(df):
    """Devuelve una copia con los nombres de columna en minúsculas y sin espacios en los extremos."""
    df = df.copy()
    df.columns = [str(col).strip().lower() for col in df.columns]
    return df


def detect_phone_column(df):
    """
    Busca la columna de teléfono: primero un nombre exacto ("telefono"/"teléfono"),
    luego cualquier columna que empiece por "tel" y por último "celular", "móvil" o "WhatsApp".
    """
    names = {col: str(col).strip().lower() for col in df.columns}

    for col, name in names.items():
        if name in ("telefono", "teléfono"):
            return col

    for col, name in names.items():
        if name.startswith("tel"):
            return col

    for col, name in names.items():
        plain = normalize_text(name)
        if "celular" in plain or plain.startswith(("cel", "movil", "whatsapp", "numero de contacto")):
            return col

    return None


def require_phone_column(df, source):
    """Igual que detect_phone_column, pero lanza un error claro si no existe."""
    col = detect_phone_column(df)
    if col is None:
        raise ValueError(f"No se encontró columna de teléfono en {source}")
    return col


def require_columns(df, columns, source):
    """Lanza un error claro si al archivo le faltan columnas obligatorias."""
    missing = [col for col in columns if col not in df.columns]
    if missing:
        raise ValueError(f"Al archivo de {source} le faltan las columnas: {', '.join(missing)}")


def first_matching_column(df, options):
    """Primera columna del DataFrame (en su orden) cuyo nombre esté en options."""
    return next((col for col in df.columns if col in options), None)
