"""Utilidades compartidas por los dos modos de comparación."""

import numpy as np


def blank_to_none(df, columns):
    """Convierte en None los valores vacíos o solo espacios de las columnas indicadas."""
    df = df.copy()
    for col in columns:
        df[col] = df[col].replace(r"^\s*$", None, regex=True)
    return df


def sanitize_for_output(df):
    """Reemplaza NaN e infinitos por None para que el resultado se pueda enviar como JSON."""
    return df.replace([np.nan, np.inf, -np.inf], None)
