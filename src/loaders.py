"""Lectura de los archivos subidos (Excel, CSV o Excel 'falso' en HTML que exporta Bitrix)."""

import pandas as pd

CSV_EXTENSIONS = (".csv", ".txt")


def read_upload(upload, label, header="infer"):
    """
    Lee un archivo subido y devuelve un DataFrame.

    - .csv / .txt -> read_csv
    - cualquier otro -> read_excel; si falla, read_html
      (Bitrix exporta HTML con extensión .xls).

    header="infer" usa la primera fila como encabezado; header=None lee sin encabezado.
    """
    file = upload.file
    file.seek(0)
    name = (upload.filename or "").lower()

    try:
        if name.endswith(CSV_EXTENSIONS):
            return pd.read_csv(file, header=header)
        return pd.read_excel(file, header=0 if header == "infer" else header)
    except Exception:
        file.seek(0)
        try:
            tables = pd.read_html(file) if header == "infer" else pd.read_html(file, header=header)
            return tables[0]
        except Exception as exc:
            raise ValueError(f"No se pudo leer el archivo de {label} ({upload.filename})") from exc


def load_portals(ciencuadras=None, fincaraiz=None, metro=None, web=None):
    """Lee los portales que se hayan subido. Devuelve una lista de tuplas (DataFrame, nombre)."""
    portals = []

    if ciencuadras:
        portals.append((read_upload(ciencuadras, "Ciencuadras"), "Ciencuadras"))
    if fincaraiz:
        portals.append((read_upload(fincaraiz, "FincaRaíz"), "FincaRaiz"))
    if metro:
        portals.append((read_upload(metro, "Metrocuadrado", header=None), "Metrocuadrado"))
    if web:
        portals.append((read_upload(web, "Página Web"), "PaginaWeb"))

    return portals
