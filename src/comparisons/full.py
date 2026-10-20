"""
Modo "Comparación Completa": portales externos vs CRMs internos (Palomma y Bitrix).

Responde: ¿qué leads de los portales ya existen en los CRMs y cuáles son nuevos?

Los portales solo traen teléfono. Para no contar como "nuevo" a alguien que Palomma sí atendió
por WhatsApp sin ver su número, se usa Bitrix como puente:

    teléfono del portal -> prospecto/contacto de Bitrix con ese teléfono -> su @usuario o BSUID
                        -> persona de Palomma SIN teléfono con ese @usuario (o, si no, ese BSUID)

Regla (la misma del modo Palomma vs Bitrix): primero teléfono; @usuario y BSUID solo para
personas de Palomma sin teléfono, en ese orden.
"""

import pandas as pd

from src.cleaning.identity import (
    KEY_BSUID,
    KEY_PHONE,
    KEY_USERNAME,
    dedupe_index,
    whatsapp_keys_by_phone,
)
from src.comparisons.common import sanitize_for_output
from src.sources.bitrix import contacts_index, prospects_index
from src.sources.palomma import process_palomma_identities
from src.sources.portals import combine_portals

# Valores de la columna "Resultado"
IN_BOTH = "En Palomma y Bitrix"
ONLY_PALOMMA = "Solo en Palomma"
ONLY_BITRIX = "Solo en Bitrix"
NEW = "En ningún CRM"   # no usar "Nuevo": se confunde con el estado "Nuevo" de Palomma

# Cómo se encontró al lead en Palomma
BY_PHONE = "Teléfono"
BY_USERNAME = "Usuario (vía Bitrix)"
BY_BSUID = "BSUID (vía Bitrix)"
PALOMMA_KEYS = [BY_PHONE, BY_USERNAME, BY_BSUID]

# Dónde está en Bitrix
IN_LEAD_AND_CONTACT = "Prospecto y contacto"
ONLY_LEAD = "Solo prospecto"
ONLY_CONTACT = "Solo contacto"

PALOMMA_FIELDS = ["palomma_phone", KEY_USERNAME, KEY_BSUID, "estado", "canon_min", "canon_max"]
LEAD_FIELDS = ["lead_id", "prospecto", "created_in_bitrix", "portal_medio"]

EMPTY_INDEX = pd.DataFrame(columns=["key_type", "key", "valor", "record", "id_crm"])


def run_full_comparison(portal_frames, df_palomma, df_bitrix, df_contacts=None):
    """
    portal_frames: lista de tuplas (DataFrame, nombre_del_portal).
    df_contacts: Bitrix Contactos (opcional, pero mejora mucho el cruce).
    Devuelve (resultado, métricas).
    """
    portals = combine_portals(portal_frames).reset_index(drop=True)
    palomma = process_palomma_identities(df_palomma)

    leads_all = prospects_index(df_bitrix, dedupe=False)
    contacts_all = contacts_index(df_contacts, dedupe=False) if df_contacts is not None else EMPTY_INDEX
    leads_by_phone = _phone_lookup(leads_all)
    contacts_by_phone = _phone_lookup(contacts_all)

    # ---------- Palomma: por teléfono o por el puente de Bitrix ----------
    with_phone = palomma[palomma[KEY_PHONE].notna()].drop_duplicates(KEY_PHONE).set_index(KEY_PHONE)
    whatsapp_only = palomma[palomma[KEY_PHONE].isna()]
    by_username = whatsapp_only[whatsapp_only[KEY_USERNAME].notna()].drop_duplicates(KEY_USERNAME).set_index(KEY_USERNAME)
    by_bsuid = whatsapp_only[whatsapp_only[KEY_BSUID].notna()].drop_duplicates(KEY_BSUID).set_index(KEY_BSUID)
    bridge = whatsapp_keys_by_phone(leads_all, contacts_all)

    palomma_rows, palomma_match = [], []
    for phone in portals["clean_phone"]:
        row, how = _find_in_palomma(phone, with_phone, by_username, by_bsuid, bridge)
        palomma_rows.append(row)
        palomma_match.append(how)

    found_palomma = pd.DataFrame(palomma_rows, columns=PALOMMA_FIELDS, index=portals.index)
    palomma_match = pd.Series(palomma_match, index=portals.index, dtype=object)

    # ---------- Bitrix: por teléfono en prospectos y contactos ----------
    lead = portals["clean_phone"].map(lambda p: leads_by_phone.get(p))
    contact = portals["clean_phone"].map(lambda p: contacts_by_phone.get(p))
    in_lead, in_contact = lead.notna(), contact.notna()

    where = pd.Series(None, index=portals.index, dtype=object)
    where[in_lead & in_contact] = IN_LEAD_AND_CONTACT
    where[in_lead & ~in_contact] = ONLY_LEAD
    where[~in_lead & in_contact] = ONLY_CONTACT

    in_palomma = palomma_match.notna()
    in_bitrix = in_lead | in_contact

    outcome = pd.Series(NEW, index=portals.index, dtype=object)
    outcome[in_palomma & ~in_bitrix] = ONLY_PALOMMA
    outcome[~in_palomma & in_bitrix] = ONLY_BITRIX
    outcome[in_palomma & in_bitrix] = IN_BOTH

    lead_info = lambda field: lead.map(lambda info: info.get(field) if isinstance(info, dict) else None)
    whatsapp_id = found_palomma[KEY_USERNAME].where(found_palomma[KEY_USERNAME].notna(), found_palomma[KEY_BSUID])

    result = pd.DataFrame({
        "Resultado": outcome,
        "Teléfono": portals["clean_phone"],
        "Portal": portals["source"],
        "Palomma: coincide por": palomma_match,
        "Teléfono Palomma": found_palomma["palomma_phone"],
        "Usuario / BSUID Palomma": whatsapp_id.where(palomma_match != BY_PHONE, None),
        "Estado Palomma": found_palomma["estado"],
        "Canon mínimo": found_palomma["canon_min"],
        "Canon máximo": found_palomma["canon_max"],
        "Bitrix: dónde está": where,
        "ID Prospecto": lead_info("lead_id"),
        "Vendedor": lead_info("prospecto"),
        "Creado en Bitrix": lead_info("created_in_bitrix"),
        "Portal / Medio en Bitrix": lead_info("portal_medio"),
        "ID Contacto": contact.map(lambda info: info.get("id_crm") if isinstance(info, dict) else None),
    })

    metrics = calculate_metrics(portals, result, in_palomma, in_bitrix, palomma_match)
    return sanitize_for_output(result), metrics


# =========================
# BÚSQUEDAS
# =========================
def _phone_lookup(index):
    """{teléfono: información del primer registro con ese teléfono}."""
    phones = dedupe_index(index[index["key_type"] == KEY_PHONE])
    info_columns = [c for c in phones.columns if c not in ("key_type", "key")]
    return {key: dict(zip(info_columns, values, strict=True))
            for key, values in zip(phones["key"], phones[info_columns].itertuples(index=False, name=None), strict=True)}


def _palomma_values(person):
    return [person.get(field) for field in PALOMMA_FIELDS]


def _find_in_palomma(phone, with_phone, by_username, by_bsuid, bridge):
    """Devuelve (valores de la persona de Palomma, cómo se encontró) o ([None...], None)."""
    if phone in with_phone.index:
        person = with_phone.loc[phone].to_dict()
        person[KEY_USERNAME] = person.get(KEY_USERNAME)
        return _palomma_values(person), BY_PHONE

    keys = bridge.get(phone)
    if keys:
        for username in sorted(keys[KEY_USERNAME]):
            if username in by_username.index:
                person = by_username.loc[username].to_dict()
                person[KEY_USERNAME] = username
                return _palomma_values(person), BY_USERNAME
        for bsuid in sorted(keys[KEY_BSUID]):
            if bsuid in by_bsuid.index:
                person = by_bsuid.loc[bsuid].to_dict()
                person[KEY_BSUID] = bsuid
                return _palomma_values(person), BY_BSUID

    return [None] * len(PALOMMA_FIELDS), None


# =========================
# MÉTRICAS
# =========================
def calculate_metrics(portals, result, in_palomma, in_bitrix, palomma_match):
    return {
        "total_externos": len(portals),
        "telefonos_unicos_externos": int(portals["clean_phone"].nunique()),
        "coinciden_palomma": int(in_palomma.sum()),
        "coinciden_bitrix": int(in_bitrix.sum()),
        "coinciden_ambos": int((in_palomma & in_bitrix).sum()),
        "solo_externos": int((~in_palomma & ~in_bitrix).sum()),
        "desglose_origen": _breakdown_by_source(result, in_palomma, in_bitrix),
        "estados_palomma": _palomma_states(result, in_palomma),
        "palomma_encontrado_por": {key: int((palomma_match == key).sum()) for key in PALOMMA_KEYS},
    }


def _breakdown_by_source(result, in_palomma, in_bitrix):
    """Métricas de coincidencia por cada portal."""
    breakdown = {}
    for source in result["Portal"].dropna().unique():
        rows = result["Portal"] == source
        breakdown[str(source)] = {
            "total": int(rows.sum()),
            "coinciden_palomma": int((rows & in_palomma).sum()),
            "coinciden_bitrix": int((rows & in_bitrix).sum()),
            "solo_externos": int((rows & ~in_palomma & ~in_bitrix).sum()),
        }
    return breakdown


def _palomma_states(result, in_palomma):
    """Conteo de estados de Palomma entre los leads que coinciden con Palomma."""
    counts = result.loc[in_palomma, "Estado Palomma"].value_counts(dropna=False).to_dict()
    return {
        (str(state) if pd.notna(state) and str(state).strip() else "Sin Estado"): int(count)
        for state, count in counts.items()
    }
