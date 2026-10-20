"""Procesamiento de los portales externos (Ciencuadras, FincaRaíz, Metrocuadrado, Página Web)."""

import pandas as pd

from src.cleaning.columns import normalize_columns, require_phone_column
from src.cleaning.phones import add_clean_phone
from src.config import METRO_TEL_COL

OUTPUT_COLUMNS = ["clean_phone", "source"]


def process_portal(df, source):
    """Portal con encabezados: detecta la columna de teléfono por nombre."""
    df = normalize_columns(df)
    phone_col = require_phone_column(df, source)

    df = add_clean_phone(df, phone_col)
    df["source"] = source
    return df[OUTPUT_COLUMNS]


def process_metrocuadrado(df):
    """Metrocuadrado llega sin encabezado: el teléfono está en una columna fija (METRO_TEL_COL)."""
    if df.shape[1] <= METRO_TEL_COL:
        raise ValueError(
            f"El archivo de Metrocuadrado tiene {df.shape[1]} columnas; "
            f"se esperaba el teléfono en la columna {METRO_TEL_COL}"
        )

    df = add_clean_phone(df, METRO_TEL_COL)

    if df.empty:
        raise ValueError(
            f"No se encontraron teléfonos válidos en la columna {METRO_TEL_COL} del archivo de Metrocuadrado"
        )

    df["source"] = "Metrocuadrado"
    return df[OUTPUT_COLUMNS]


def combine_portals(portal_frames):
    """
    Procesa cada portal y los une en un solo DataFrame sin teléfonos repetidos.

    portal_frames: lista de tuplas (DataFrame, nombre_del_portal).
    """
    processed = [
        process_metrocuadrado(df) if source.lower() == "metrocuadrado" else process_portal(df, source)
        for df, source in portal_frames
    ]

    if not processed:
        raise ValueError("No se cargó ningún archivo de portales")

    combined = pd.concat(processed, ignore_index=True)
    return combined.drop_duplicates(subset=["clean_phone"])
