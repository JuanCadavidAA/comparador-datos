"""Procesamiento de los portales externos (Ciencuadras, FincaRaíz, Metrocuadrado, Página Web)."""

import pandas as pd

from src.cleaning.columns import detect_phone_column, normalize_columns, require_phone_column
from src.cleaning.phones import add_clean_phone
from src.config import METRO_TEL_COL

OUTPUT_COLUMNS = ["clean_phone", "source"]


def process_portal(df, source):
    """
    Portal con encabezados: detecta la columna de teléfono por nombre.
    Si el encabezado no está en la primera fila (el portal puso un título antes), lo busca más abajo.
    """
    if detect_phone_column(normalize_columns(df)) is None:
        raw = pd.DataFrame([list(df.columns), *df.astype(object).to_numpy().tolist()])
        promoted = promote_header(raw)
        if promoted is not None:
            df = promoted

    df = normalize_columns(df)
    phone_col = require_phone_column(df, source)

    df = add_clean_phone(df, phone_col)
    if df.empty:
        raise ValueError(f"El archivo de {source} no tiene teléfonos válidos en la columna \"{phone_col}\"")

    df["source"] = source
    return df[OUTPUT_COLUMNS]


# Filas iniciales donde se busca un encabezado (algunos portales ponen títulos antes de la tabla)
HEADER_SEARCH_ROWS = 10


def promote_header(df):
    """
    Si el archivo se leyó sin encabezado pero una de sus primeras filas lo es
    (tiene una celda "Teléfono" / "Telefono" / "Tel…"), usa esa fila como encabezado.
    Devuelve None si no encuentra ninguna.
    """
    for i in range(min(HEADER_SEARCH_ROWS, len(df))):
        names = [str(value).strip() for value in df.iloc[i].tolist()]
        candidate = pd.DataFrame(columns=names)
        if detect_phone_column(normalize_columns(candidate)) is not None:
            body = df.iloc[i + 1:].copy()
            body.columns = names
            return body.reset_index(drop=True)
    return None


def process_metrocuadrado(df):
    """
    Metrocuadrado tiene dos formatos de exportación:
      - Actual ("contactos_recibidos"): con encabezado Nombre, Telefono, Correo electrónico, Inmueble, Fecha.
      - Anterior: sin encabezado, con el teléfono en una columna fija (METRO_TEL_COL).
    El archivo se lee sin encabezado; si una de las primeras filas tiene "Teléfono", se usa el formato actual.
    """
    with_header = promote_header(df)
    if with_header is not None:
        return process_portal(with_header, "Metrocuadrado")

    if df.shape[1] <= METRO_TEL_COL:
        raise ValueError(
            "No se reconoce el archivo de Metrocuadrado: no tiene una columna \"Teléfono\" "
            f"ni el formato anterior (teléfono en la columna {METRO_TEL_COL + 1}; el archivo tiene {df.shape[1]} columnas)"
        )

    df = add_clean_phone(df, METRO_TEL_COL)

    if df.empty:
        raise ValueError(
            f"No se encontraron teléfonos válidos en la columna {METRO_TEL_COL + 1} del archivo de Metrocuadrado"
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
