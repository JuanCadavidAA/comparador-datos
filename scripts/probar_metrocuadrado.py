"""
Prueba la conexión directa con Metrocuadrado (la misma que usa la app al comparar).

Inicia sesión con METRO_USUARIO / METRO_CLAVE del .env, descarga el reporte de contactos y
muestra solo conteos (sin datos de clientes). Si algo falla, muestra el motivo.

Uso (desde la raíz del proyecto, con el venv activo):
    python -m scripts.probar_metrocuadrado            # últimos 7 días
    python -m scripts.probar_metrocuadrado --dias 30
"""

import argparse
import logging
import sys
import time
from datetime import date, timedelta

from src.config import METRO_CLAVE, METRO_USUARIO
from src.integrations.metrocuadrado_client import MetrocuadradoClient, MetrocuadradoError
from src.loaders import read_bytes
from src.sources.portals import process_metrocuadrado


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--dias", type=int, default=7, help="Días hacia atrás, incluido hoy (por defecto 7)")
    args = parser.parse_args(argv)

    if not (METRO_USUARIO and METRO_CLAVE):
        sys.exit("Faltan METRO_USUARIO y METRO_CLAVE en el archivo .env")

    logging.basicConfig(level=logging.INFO, format="  %(message)s")
    end = date.today()
    start = end - timedelta(days=args.dias - 1)
    print(f"Probando Metrocuadrado: {start} a {end}")

    started = time.monotonic()
    client = MetrocuadradoClient(METRO_USUARIO, METRO_CLAVE)
    try:
        content, filename = client.download_report(start, end)
    except MetrocuadradoError as exc:
        sys.exit(f"\nNo funcionó: {exc}")

    frame = read_bytes(content, filename, "Metrocuadrado", header=None)
    try:
        valid = len(process_metrocuadrado(frame))
    except ValueError as exc:
        valid = f"0 ({exc})"
    print(f"\nFuncionó en {time.monotonic() - started:.1f} s")
    print(f"  Archivo: {filename} ({len(content):,} bytes)")
    print(f"  Filas: {len(frame) - 1:,}   con teléfono válido: {valid}")


if __name__ == "__main__":
    main()
