"""Generación del Excel que se descarga desde la pantalla."""

import io

import pandas as pd


def to_excel_bytes(df):
    """Convierte el DataFrame en un archivo .xlsx en memoria."""
    output = io.BytesIO()
    with pd.ExcelWriter(output, engine="openpyxl") as writer:
        df.to_excel(writer, index=False)
    output.seek(0)
    return output
