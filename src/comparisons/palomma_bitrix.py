"""
Modo "Solo Palomma vs Bitrix": cruce interno entre Palomma y Bitrix (Prospectos y Contactos).

Cada persona de Palomma se busca en Bitrix por teléfono. Si no tiene teléfono, por @usuario
y, como última opción, por BSUID (ID de WhatsApp). El resultado indica con qué clave coincidió.
"""

import pandas as pd

from src.cleaning.columns import normalize_text
from src.cleaning.identity import KEY_BSUID, KEY_PHONE, KEY_PRIORITY, KEY_USERNAME, match_by_priority
from src.comparisons.common import sanitize_for_output
from src.config import PRIORITY_STATES
from src.sources.bitrix import contacts_index, prospects_index
from src.sources.palomma import process_palomma_identities

PROSPECT_INFO = ["lead_id", "prospecto", "portal_medio"]
CONTACT_INFO = ["id_crm"]

# Valores de la columna "Resultado"
IN_BOTH = "En prospectos y contactos"
ONLY_CONTACTS = "Solo en contactos"
ONLY_PROSPECTS = "Solo en prospectos"
NOT_IN_CRM = "No está en el CRM"


def run_palomma_bitrix_comparison(df_palomma, df_bitrix, df_bitrix_contacts=None):
    """Devuelve (resultado, métricas). Bitrix Contactos es opcional."""
    palomma = process_palomma_identities(df_palomma)
    keys = palomma[KEY_PRIORITY]

    in_prospects = match_by_priority(keys, prospects_index(df_bitrix), PROSPECT_INFO)

    if df_bitrix_contacts is not None:
        in_contacts = match_by_priority(keys, contacts_index(df_bitrix_contacts), CONTACT_INFO)
    else:
        in_contacts = pd.DataFrame(None, index=palomma.index, columns=["match", "valor", *CONTACT_INFO])

    metrics = calculate_metrics(palomma, in_prospects, in_contacts)

    found_prospect = in_prospects["match"].notna()
    found_contact = in_contacts["match"].notna()
    outcome = pd.Series(NOT_IN_CRM, index=palomma.index)
    outcome[found_prospect & ~found_contact] = ONLY_PROSPECTS
    outcome[~found_prospect & found_contact] = ONLY_CONTACTS
    outcome[found_prospect & found_contact] = IN_BOTH
    priority = (outcome == NOT_IN_CRM) & _is_priority(palomma["estado"])

    result = pd.DataFrame({
        "Resultado": outcome,
        "Prioritario": priority.map({True: "Sí", False: None}),
        "Teléfono Palomma": palomma["palomma_phone"],
        "BSUID Palomma": palomma[KEY_BSUID],
        "Usuario Palomma": palomma[KEY_USERNAME],
        "Estado Palomma": palomma["estado"],
        "Origen Palomma": palomma["origen"],
        "Prospecto: coincide por": in_prospects["match"],
        "ID Prospecto": in_prospects["lead_id"],
        "Prospecto: dato en Bitrix": in_prospects["valor"],
        "Vendedor": in_prospects["prospecto"],
        "Portal / Medio en Bitrix": in_prospects["portal_medio"],
        "Contacto: coincide por": in_contacts["match"],
        "ID Contacto": in_contacts["id_crm"],
        "Contacto: dato en Bitrix": in_contacts["valor"],
    }).reset_index(drop=True)

    return sanitize_for_output(result), metrics


def _is_priority(states):
    """Pre-cita / Redirección humano: clientes que esperan respuesta de un asesor."""
    return states.astype(str).str.strip().str.lower().isin(PRIORITY_STATES)


def calculate_metrics(palomma, in_prospects, in_contacts):
    found_prospect = in_prospects["match"].notna()
    found_contact = in_contacts["match"].notna()
    not_in_crm = ~found_prospect & ~found_contact

    is_priority = _is_priority(palomma["estado"])

    # Con qué clave se encontró a cada persona (la del prospecto, si no la del contacto)
    matched_by = in_prospects["match"].where(found_prospect, in_contacts["match"])

    return {
        "total_palomma": len(palomma),
        "en_prospectos": int(found_prospect.sum()),
        "en_contactos": int(found_contact.sum()),
        "en_ambos": int((found_prospect & found_contact).sum()),
        "no_crm": int(not_in_crm.sum()),
        "no_crm_prioritarios": int((not_in_crm & is_priority).sum()),
        "coincidencias_por": {key: int((matched_by == key).sum()) for key in KEY_PRIORITY},
        "palomma_por_clave": {
            "con_telefono": int(palomma[KEY_PHONE].notna().sum()),
            "solo_whatsapp": int((palomma[KEY_PHONE].isna()).sum()),
        },
        "atribucion_portal": _portal_attribution(palomma, found_prospect | found_contact, in_prospects),
    }


def _same_portal(origin, portal):
    """'Finca Raíz' = 'Finca Raiz'; 'Página web inmobiliaria' contiene 'Página Web'."""
    a, b = normalize_text(origin), normalize_text(portal)
    return bool(a and b) and (a == b or a in b or b in a)


def _portal_attribution(palomma, found_in_crm, in_prospects):
    """
    Por cada origen de Palomma (Finca Raíz, Ciencuadras, Directo a WhatsApp…): cuántas personas hay,
    cuántas están en el CRM y si su prospecto en Bitrix quedó con el mismo "Portal / Medio".
    """
    origins = palomma["origen"]
    if origins.isna().all():
        return []

    summary = []
    for origin in origins.dropna().unique():
        rows = origins == origin
        with_prospect = rows & in_prospects["match"].notna()
        portals = in_prospects.loc[with_prospect, "portal_medio"].fillna("Sin dato")
        same = portals.map(lambda value, origin=origin: _same_portal(origin, value))
        summary.append({
            "origen": str(origin),
            "personas": int(rows.sum()),
            "en_crm": int((rows & found_in_crm).sum()),
            "con_prospecto": int(with_prospect.sum()),
            "mismo_portal": int(same.sum()),
            "en_bitrix": [[str(value), int(count)] for value, count in portals.value_counts().head(4).items()],
        })
    return sorted(summary, key=lambda item: item["personas"], reverse=True)
