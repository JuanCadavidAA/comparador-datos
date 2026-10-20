"""Preparación de los resultados para descarga en Excel."""

import io

import pandas as pd

from src.config import EXPORT_FILTER_STATES

# Nombre de la columna de estado según el modo de comparación
STATE_COLUMNS = ["estado", "Estado Palomma"]


def filter_by_export_states(df):
    """Conserva solo los estados de interés (pre-cita, redirección humano, inactivo)."""
    state_col = next((col for col in STATE_COLUMNS if col in df.columns), None)
    if state_col is None:
        return df

    states = df[state_col].fillna("").astype(str).str.strip().str.lower()
    return df[states.isin(EXPORT_FILTER_STATES)]


def to_excel_bytes(df):
    """Convierte el DataFrame en un archivo .xlsx en memoria."""
    output = io.BytesIO()
    with pd.ExcelWriter(output, engine="openpyxl") as writer:
        df.to_excel(writer, index=False)
    output.seek(0)
    return output
