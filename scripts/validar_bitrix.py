"""
Validación de la integración con Bitrix usando una exportación real de Palomma.

Descarga Bitrix con el mismo código de la app, ejecuta la comparación Palomma vs Bitrix
(teléfono; si no hay teléfono, @usuario y luego BSUID) y la contrasta con el "ID CRM" que
Palomma guarda de cada registro (el prospecto que Palomma creó en Bitrix).

Todo corre en este equipo y el reporte solo muestra conteos e IDs de registro:
ningún teléfono, BSUID, usuario ni nombre de cliente.

Uso (desde la raíz del proyecto):
    python -m scripts.validar_bitrix "C:\\ruta\\exportacion_palomma.xlsx"

Opcional: validar también el modo de portales con los archivos de cada portal
(nombres: ciencuadras, fincaraiz, metro, web):
    python -m scripts.validar_bitrix "C:\\ruta\\palomma.xlsx" --portal metro="C:\\ruta\\contactos.xlsx"
"""

import argparse
import sys
import time
from collections import Counter
from pathlib import Path

import pandas as pd

from src.cleaning.identity import KEY_BSUID, KEY_PHONE, KEY_PRIORITY, KEY_USERNAME, NORMALIZERS, allowed_keys
from src.comparisons.full import run_full_comparison
from src.comparisons.palomma_bitrix import run_palomma_bitrix_comparison
from src.config import (
    BITRIX_WEBHOOK_URL,
    CONTACT_BSUID_FIELD,
    CONTACT_USERNAME_FIELD,
    LEAD_BSUID_FIELD,
    LEAD_USERNAME_FIELD,
)
from src.integrations.bitrix_client import BitrixClient, BitrixError
from src.integrations.bitrix_repository import contacts_to_frame, fetch_contacts, fetch_leads, leads_to_frame
from src.loaders import load_portals
from src.sources.bitrix import contacts_index, prospects_index
from src.sources.palomma import process_palomma_identities

MAX_EXAMPLES = 10
PORTAL_NAMES = ("ciencuadras", "fincaraiz", "metro", "web")


# =========================
# UTILIDADES DE REPORTE
# =========================
def pct(part, total):
    return f"{part:>7,}  ({part / total:6.1%})" if total else f"{part:>7,}"


def section(title):
    print(f"\n{'=' * 78}\n{title}\n{'=' * 78}")


def line(label, value):
    print(f"  {label:<66} {value}")


def examples(ids):
    ids = [str(i) for i in ids]
    if ids:
        more = f" … y {len(ids) - MAX_EXAMPLES} más" if len(ids) > MAX_EXAMPLES else ""
        print(f"      ejemplos (ID CRM): {', '.join(ids[:MAX_EXAMPLES])}{more}")


def phones_of(record):
    return [p.get("VALUE") for p in (record or {}).get("PHONE") or [] if p.get("VALUE")]


def keys_of(values, key_type):
    normalize = NORMALIZERS[key_type]
    return {k for k in map(normalize, values) if k}


def lead_keys(lead):
    """Claves de un prospecto: teléfonos, BSUID (campo o '+CO.' en el teléfono) y @usuario."""
    phones = phones_of(lead)
    return {
        KEY_PHONE: keys_of(phones, KEY_PHONE),
        KEY_BSUID: keys_of(phones + [lead.get(LEAD_BSUID_FIELD)], KEY_BSUID),
        KEY_USERNAME: keys_of([lead.get(LEAD_USERNAME_FIELD)], KEY_USERNAME),
    }


# =========================
# 1. DESCARGA
# =========================
def download(client):
    section("1. DESCARGA DE BITRIX (mismo código que usa la app)")
    started = time.monotonic()
    leads = fetch_leads(client)
    contacts = fetch_contacts(client)
    line("Tiempo prospectos + contactos (como la app)", f"{time.monotonic() - started:.0f} s")

    # Solo para la validación: todos los prospectos, tengan o no datos de contacto
    all_leads = client.list_all("crm.lead.list", ["ID", "PHONE", "CONTACT_ID", LEAD_BSUID_FIELD, LEAD_USERNAME_FIELD])

    try:
        users = client.list_users()
        users_note = f"{len(users):,} usuarios (se muestran nombres de vendedor)"
    except BitrixError as exc:
        users = {}
        users_note = f"SIN PERMISO ({exc.code or exc}) -> Vendedor mostrará 'Usuario <ID>'"

    for name, records in (("Prospectos que usa la app (teléfono, BSUID o @usuario)", leads),
                          ("Contactos que usa la app", contacts),
                          ("Prospectos (todos)", all_leads)):
        ids = [r["ID"] for r in records]
        duplicated = len(ids) - len(set(ids))
        status = "OK" if duplicated == 0 else f"ERROR: {duplicated} IDs repetidos"
        line(name, f"{len(records):>7,}   IDs únicos: {status}")

    # Bitrix recibe prospectos nuevos cada minuto: entre descargas puede haber unos pocos más
    usable = sum(1 for r in all_leads if phones_of(r) or r.get(LEAD_BSUID_FIELD) or r.get(LEAD_USERNAME_FIELD))
    diff = usable - len(leads)
    status = "OK" if diff == 0 else (f"OK (+{diff} creados durante la descarga)" if 0 < diff <= 20
                                     else f"DIFERENCIA ({diff:+,})")
    line("Prospectos con teléfono/BSUID/@usuario contados en 'todos'", f"{usable:>7,}   {status}")
    line("Usuarios", users_note)
    return leads, contacts, all_leads, users


# =========================
# 2. DATOS EN BITRIX
# =========================
def bitrix_quality(leads, contacts):
    section("2. DATOS DE IDENTIFICACIÓN EN BITRIX")
    for name, records, bsuid_field, user_field in (
        ("Prospectos", leads, LEAD_BSUID_FIELD, LEAD_USERNAME_FIELD),
        ("Contactos", contacts, CONTACT_BSUID_FIELD, CONTACT_USERNAME_FIELD),
    ):
        total = len(records)
        with_phone = sum(1 for r in records if keys_of(phones_of(r), KEY_PHONE))
        with_bsuid = sum(1 for r in records if keys_of(phones_of(r) + [r.get(bsuid_field)], KEY_BSUID))
        with_user = sum(1 for r in records if keys_of([r.get(user_field)], KEY_USERNAME))
        bsuid_only_in_phone = sum(1 for r in records
                                  if keys_of(phones_of(r), KEY_BSUID) and not keys_of([r.get(bsuid_field)], KEY_BSUID))
        print(f"  {name}: {total:,}")
        line("    con teléfono válido", pct(with_phone, total))
        line("    con BSUID (campo BSUID o '+CO.' en el teléfono)", pct(with_bsuid, total))
        line("      ...solo como '+CO.' en el teléfono", pct(bsuid_only_in_phone, total))
        line("    con @usuario", pct(with_user, total))
        line("    solo WhatsApp (BSUID o @usuario, sin teléfono)",
             pct(sum(1 for r in records if not keys_of(phones_of(r), KEY_PHONE)), total))


# =========================
# 3. PALOMMA
# =========================
def load_palomma(path):
    section("3. ARCHIVO DE PALOMMA")
    raw = pd.read_excel(path, dtype=str)
    people = process_palomma_identities(raw)

    # Mismas claves por fila (sin quitar repetidos) para el contraste con ID CRM
    norm = raw.copy()
    norm.columns = [str(c).strip().lower() for c in norm.columns]

    def column(name):
        return norm[name] if name in norm.columns else pd.Series([None] * len(norm), index=norm.index, dtype=object)

    df = pd.DataFrame({
        KEY_PHONE: column("teléfono").map(NORMALIZERS[KEY_PHONE]),
        KEY_BSUID: column("id de whatsapp").map(NORMALIZERS[KEY_BSUID]),
        KEY_USERNAME: column("usuario de whatsapp").map(NORMALIZERS[KEY_USERNAME]),
    }).astype(object)
    df = df.where(df.notna(), None)
    ids = pd.to_numeric(column("id crm"), errors="coerce")
    df["id_crm"] = [str(int(i)) if pd.notna(i) else None for i in ids]

    total = len(df)
    no_phone = df[KEY_PHONE].isna()
    line("Registros", f"{total:>7,}")
    line("Con teléfono válido", pct((~no_phone).sum(), total))
    line("Con BSUID (ID de WhatsApp)", pct(df[KEY_BSUID].notna().sum(), total))
    line("Con @usuario de WhatsApp", pct(df[KEY_USERNAME].notna().sum(), total))
    line("Sin teléfono pero con BSUID o @usuario", pct((no_phone & (df[KEY_BSUID].notna() | df[KEY_USERNAME].notna())).sum(), total))
    line("Sin ningún dato para cruzar", pct((no_phone & df[KEY_BSUID].isna() & df[KEY_USERNAME].isna()).sum(), total))
    line("Con ID CRM (prospecto creado por Palomma)", pct(df["id_crm"].notna().sum(), total))
    line("Personas únicas (las que compara la app)", f"{len(people):>7,}")
    return raw, df


# =========================
# 4. RESULTADO DE LA APP
# =========================
def run_app(raw_palomma, lead_frame, contact_frame):
    section("4. RESULTADO DE LA APP (modo Palomma vs Bitrix, datos de la API)")
    _, metrics = run_palomma_bitrix_comparison(raw_palomma, lead_frame, contact_frame)
    total = metrics["total_palomma"]
    line("Personas de Palomma comparadas", f"{total:>7,}")
    line("Encontradas en Prospectos", pct(metrics["en_prospectos"], total))
    line("Encontradas en Contactos", pct(metrics["en_contactos"], total))
    line("En ambos", pct(metrics["en_ambos"], total))
    line("No están en el CRM", pct(metrics["no_crm"], total))
    line("No están en el CRM y son Pre-cita / Redirección", pct(metrics["no_crm_prioritarios"], total))
    print("  Encontradas por:")
    for key, count in metrics["coincidencias_por"].items():
        line(f"    {key}", pct(count, total - metrics["no_crm"]))
    return metrics


# =========================
# 5. CONTRASTE CON EL ID CRM DE PALOMMA
# =========================
def cross_check(df, all_leads, lead_frame, contact_frame):
    section("5. CONTRASTE CON EL 'ID CRM' QUE GUARDA PALOMMA")
    print("  Para cada registro de Palomma con ID CRM se busca ese prospecto en Bitrix y se compara\n"
          "  con la misma regla de la app: teléfono; si no hay teléfono, @usuario y luego BSUID.\n")

    leads_by_id = {r["ID"]: r for r in all_leads}
    p_index, c_index = prospects_index(lead_frame), contacts_index(contact_frame)
    in_prospects = {k: set(p_index.loc[p_index["key_type"] == k, "key"]) for k in KEY_PRIORITY}
    in_contacts = {k: set(c_index.loc[c_index["key_type"] == k, "key"]) for k in KEY_PRIORITY}

    # Misma regla que la app: con teléfono solo se usa el teléfono; sin teléfono, @usuario y luego BSUID
    def found_by_app(row):
        return any(row[k] and (row[k] in in_prospects[k] or row[k] in in_contacts[k]) for k in allowed_keys(row))

    rows = df[df["id_crm"].notna()]
    outcome, ids_by_outcome, incoherent = Counter(), {}, []

    for _, row in rows.iterrows():
        lead = leads_by_id.get(row["id_crm"])
        if lead is None:
            key = ("E1. El ID CRM ya no existe (prospecto borrado); la app lo encuentra en el CRM"
                   if found_by_app(row) else "E2. El ID CRM ya no existe y no está en el CRM")
        else:
            lk = lead_keys(lead)
            same = next((k for k in allowed_keys(row) if row[k] and row[k] in lk[k]), None)
            if same:
                key = f"A. Coincide con su prospecto por {same}"
                if row[same] not in in_prospects[same]:
                    incoherent.append(row["id_crm"])
            elif not any(row[k] for k in KEY_PRIORITY):
                key = "D. El registro de Palomma no tiene ningún dato para cruzar"
            elif found_by_app(row):
                key = "B. No coincide con su prospecto, pero la app lo encuentra en el CRM"
            else:
                key = "C. No coincide con su prospecto y no está en el CRM"

        outcome[key] += 1
        ids_by_outcome.setdefault(key, []).append(row["id_crm"])

    total = len(rows)
    for key in sorted(outcome):
        line(key, pct(outcome[key], total))
        if key[0] in "CDE" and key[:2] != "E1":
            examples(ids_by_outcome[key])

    coinciden = sum(v for k, v in outcome.items() if k.startswith("A."))
    status = "OK" if not incoherent else f"ERROR: {len(incoherent)} no encontrados"
    print()
    line("Coherencia: casos 'A' que la app encuentra en Prospectos",
         f"{coinciden - len(incoherent):>7,} / {coinciden:,}   {status}")
    examples(incoherent)

    found = sum(1 for _, r in df.iterrows() if found_by_app(r))
    line("Registros de Palomma (todos) que la app encuentra en el CRM", pct(found, len(df)))


# =========================
# 6. MODO PORTALES (opcional)
# =========================
class LocalFile:
    """Archivo local con la misma forma que un archivo subido a la app (filename + file)."""

    def __init__(self, path):
        self.filename = Path(path).name
        self.file = open(path, "rb")  # noqa: SIM115 - se cierra al terminar el proceso


def parse_portals(values):
    portals = {}
    for value in values:
        name, _, path = value.partition("=")
        name, path = name.strip().lower(), path.strip().strip('"')
        if name not in PORTAL_NAMES or not path:
            sys.exit(f"--portal debe ser NOMBRE=ruta con NOMBRE en: {', '.join(PORTAL_NAMES)}  (recibido: {value})")
        if not Path(path).is_file():
            sys.exit(f"No existe el archivo del portal {name}: {path}")
        portals[name] = LocalFile(path)
    return portals


def run_portals(portal_files, raw_palomma, lead_frame, contact_frame):
    section("6. MODO PORTALES (portales vs Palomma y Bitrix)")
    frames = load_portals(**portal_files)
    _, metrics = run_full_comparison(frames, raw_palomma, lead_frame, contact_frame)
    total = metrics["total_externos"]
    line("Leads de portales (teléfonos válidos, sin repetir)", f"{total:>7,}")
    line("Están en Palomma", pct(metrics["coinciden_palomma"], total))
    line("Están en Bitrix", pct(metrics["coinciden_bitrix"], total))
    line("En ambos", pct(metrics["coinciden_ambos"], total))
    line("Solo en el portal (no llegaron a Palomma ni a Bitrix)", pct(metrics["solo_externos"], total))
    print("  Encontrados en Palomma por:")
    for key, count in metrics["palomma_encontrado_por"].items():
        line(f"    {key}", pct(count, metrics["coinciden_palomma"]))
    print("  Por portal:")
    for portal, values in metrics["desglose_origen"].items():
        line(f"    {portal}: en Palomma / en Bitrix / solo portal",
             f"{values['coinciden_palomma']:>5,} / {values['coinciden_bitrix']:,} / {values['solo_externos']:,}"
             f"  de {values['total']:,}")


# =========================
# MAIN
# =========================
def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("palomma", help="Ruta del Excel exportado de Palomma")
    parser.add_argument("--portal", action="append", default=[], metavar="NOMBRE=RUTA",
                        help="Archivo de un portal para validar también ese modo (se puede repetir)")
    args = parser.parse_args()

    if not BITRIX_WEBHOOK_URL:
        sys.exit("Falta BITRIX_WEBHOOK_URL en el archivo .env")
    if not Path(args.palomma).is_file():
        sys.exit(f"No existe el archivo: {args.palomma}\n"
                 "Tip: escribe python -m scripts.validar_bitrix y arrastra el Excel a la terminal para pegar su ruta.")

    portal_files = parse_portals(args.portal)

    print("Validación Bitrix vs Palomma  (solo conteos e IDs de registro, sin datos de clientes)")
    client = BitrixClient(BITRIX_WEBHOOK_URL)

    leads, contacts, all_leads, users = download(client)
    bitrix_quality(leads, contacts)
    raw, df = load_palomma(args.palomma)
    lead_frame, contact_frame = leads_to_frame(leads, users), contacts_to_frame(contacts)
    run_app(raw, lead_frame, contact_frame)
    cross_check(df, all_leads, lead_frame, contact_frame)
    if portal_files:
        run_portals(portal_files, raw, lead_frame, contact_frame)
    print("\nFin de la validación.")


if __name__ == "__main__":
    main()
