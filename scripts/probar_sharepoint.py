"""
Prueba la conexión con la lista InboxCorreos de SharePoint (la misma que usa la app al comparar).

Usa GRAPH_TENANT_ID, GRAPH_CLIENT_ID y GRAPH_CLIENT_SECRET del .env y muestra solo información
técnica y conteos: si el token funciona, si se ve el sitio y la lista, los NOMBRES de las columnas
y cuántos contactos tienen un teléfono válido. Nunca muestra datos de clientes.

Uso (desde la raíz del proyecto, con el venv activo):
    python -m scripts.probar_sharepoint            # últimos 7 días
    python -m scripts.probar_sharepoint --dias 30
    python -m scripts.probar_sharepoint --todo     # lista completa, sin filtrar por fechas (como la app)
"""

import argparse
import logging
import sys
import time
from datetime import date, timedelta

import pandas as pd

from src import config
from src.cleaning.columns import detect_phone_column, normalize_columns
from src.cleaning.phones import clean_phone_number
from src.integrations.sharepoint_client import SharePointError, SharePointListClient


def step(text):
    print(f"  {text}")


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--dias", type=int, default=7, help="Días hacia atrás, incluido hoy (por defecto 7)")
    parser.add_argument("--todo", action="store_true", help="Traer la lista completa, sin filtrar por fechas")
    args = parser.parse_args(argv)

    missing = [name for name in ("GRAPH_TENANT_ID", "GRAPH_CLIENT_ID", "GRAPH_CLIENT_SECRET")
               if not getattr(config, name)]
    if missing:
        sys.exit(f"Faltan en el archivo .env: {', '.join(missing)}")

    logging.basicConfig(level=logging.INFO, format="  %(message)s")
    end = None if args.todo else date.today()
    start = None if args.todo else end - timedelta(days=args.dias - 1)
    print(f"Probando SharePoint: lista '{config.WEB_LIST_NAME}' en {config.WEB_SITE_URL}")
    print("Periodo: lista completa\n" if args.todo else f"Periodo: {start} a {end}\n")

    client = SharePointListClient(config.GRAPH_TENANT_ID, config.GRAPH_CLIENT_ID, config.GRAPH_CLIENT_SECRET,
                                  config.WEB_SITE_URL, config.WEB_LIST_NAME)
    started = time.monotonic()
    try:
        client._access_token()
        step("1. Token de Microsoft: OK")
        client.site_id()
        step("2. Sitio de SharePoint: OK")
        client.list_id()
        step(f"3. Lista '{config.WEB_LIST_NAME}': OK")
        columns = client.columns()
        rows = client.items(start, end)
    except SharePointError as exc:
        sys.exit(f"\nNo funcionó: {exc}")

    visible = [name for key, name in columns.items() if not key.startswith("_")]
    step(f"4. Columnas de la lista ({len(visible)}): {', '.join(visible)}")

    stats = client.last_stats
    frame = pd.DataFrame(rows)
    print(f"\nFuncionó en {time.monotonic() - started:.1f} s")
    step(f"Filas en toda la lista: {stats.get('total', 0):,}")
    if stats.get("columna_fecha"):
        step(f"Columna '{stats['columna_fecha']}': del {stats['fecha_min']} al {stats['fecha_max']}")
    else:
        step(f"No hay columna '{client.date_column}': se filtra por la fecha en que se creó la fila")
    step(f"Filas creadas en SharePoint: del {stats.get('creado_min')} al {stats.get('creado_max')}")
    step(f"Contactos en el periodo: {len(frame):,}")
    if frame.empty:
        return

    phone_column = detect_phone_column(normalize_columns(frame))
    if phone_column is None:
        step("No se encontró una columna de teléfono (Teléfono, Tel…, Celular, Móvil o WhatsApp).")
        step("Envía la lista de columnas de arriba para ajustar la lectura.")
        return
    valid = normalize_columns(frame)[phone_column].map(clean_phone_number).notna().sum()
    step(f"Columna de teléfono: '{phone_column}'  ·  con teléfono válido: {valid:,} de {len(frame):,}")


if __name__ == "__main__":
    main()
