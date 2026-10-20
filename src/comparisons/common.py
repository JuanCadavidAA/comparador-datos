"""Utilidades compartidas por los modos de comparación."""

import numpy as np


def sanitize_for_output(df):
    """Reemplaza NaN e infinitos por None para que el resultado se pueda enviar como JSON."""
    return df.replace([np.nan, np.inf, -np.inf], None)
