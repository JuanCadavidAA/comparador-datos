"""
Modo "Comparación Completa": portales externos vs CRMs internos (Palomma y Bitrix Prospectos).

Responde: ¿qué leads de los portales ya existen en los CRMs y cuáles son nuevos?
"""

import pandas as pd

from src.comparisons.common import blank_to_none, sanitize_for_output
from src.sources.bitrix import process_bitrix_prospects
from src.sources.palomma import process_palomma
from src.sources.portals import combine_portals

RESULT_COLUMNS = [
    "clean_phone",
    "source",
    "palomma_phone",
    "estado",
    "canon_min",
    "canon_max",
    "bitrix_phone",
    "created_in_bitrix",
]

# Columna interna -> nombre que ve el usuario (pantalla y Excel)
OUTPUT_NAMES = {
    "clean_phone": "Teléfono",
    "source": "Portal",
    "palomma_phone": "Teléfono Palomma",
    "estado": "Estado Palomma",
    "canon_min": "Canon mínimo",
    "canon_max": "Canon máximo",
    "bitrix_phone": "Teléfono Bitrix",
    "created_in_bitrix": "Creado en Bitrix",
}

# Valores de la columna "Resultado"
IN_BOTH = "En Palomma y Bitrix"
ONLY_PALOMMA = "Solo en Palomma"
ONLY_BITRIX = "Solo en Bitrix"
NEW = "Nuevo"


def run_full_comparison(portal_frames, df_palomma, df_bitrix):
    """
    portal_frames: lista de tuplas (DataFrame, nombre_del_portal).
    Devuelve (resultado, métricas).
    """
    portals = combine_portals(portal_frames)
    palomma = process_palomma(df_palomma)
    bitrix = process_bitrix_prospects(df_bitrix)

    result = (
        portals
        .merge(palomma, how="left", on="clean_phone")
        .merge(bitrix, how="left", on="clean_phone")
    )[RESULT_COLUMNS]

    result = blank_to_none(result, ["palomma_phone", "bitrix_phone"])
    metrics = calculate_metrics(portals, result)

    in_palomma, in_bitrix = _match_counts(result)
    outcome = pd.Series(NEW, index=result.index)
    outcome[in_palomma & ~in_bitrix] = ONLY_PALOMMA
    outcome[~in_palomma & in_bitrix] = ONLY_BITRIX
    outcome[in_palomma & in_bitrix] = IN_BOTH

    result = result.rename(columns=OUTPUT_NAMES)
    result.insert(0, "Resultado", outcome)
    return sanitize_for_output(result), metrics


# =========================
# MÉTRICAS
# =========================
def _match_counts(df):
    in_palomma = df["palomma_phone"].notnull()
    in_bitrix = df["bitrix_phone"].notnull()
    return in_palomma, in_bitrix


def calculate_metrics(portals, result):
    in_palomma, in_bitrix = _match_counts(result)

    return {
        "total_externos": len(portals),
        "telefonos_unicos_externos": int(portals["clean_phone"].nunique()),
        "coinciden_palomma": int(in_palomma.sum()),
        "coinciden_bitrix": int(in_bitrix.sum()),
        "coinciden_ambos": int((in_palomma & in_bitrix).sum()),
        "solo_externos": int((~in_palomma & ~in_bitrix).sum()),
        "desglose_origen": _breakdown_by_source(result),
        "estados_palomma": _palomma_states(result),
    }


def _breakdown_by_source(result):
    """Métricas de coincidencia por cada portal."""
    breakdown = {}
    for source in result["source"].dropna().unique():
        subset = result[result["source"] == source]
        in_palomma, in_bitrix = _match_counts(subset)
        breakdown[str(source)] = {
            "total": int(len(subset)),
            "coinciden_palomma": int(in_palomma.sum()),
            "coinciden_bitrix": int(in_bitrix.sum()),
            "solo_externos": int((~in_palomma & ~in_bitrix).sum()),
        }
    return breakdown


def _palomma_states(result):
    """Conteo de estados de Palomma entre los leads que coinciden con Palomma."""
    matched = result[result["palomma_phone"].notnull()]
    counts = matched["estado"].value_counts().to_dict()
    return {
        (str(state) if pd.notna(state) and str(state).strip() else "Sin Estado"): int(count)
        for state, count in counts.items()
    }
