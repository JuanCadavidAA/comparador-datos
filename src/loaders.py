"""Lectura de los archivos subidos (Excel, CSV o Excel 'falso' en HTML que exporta Bitrix)."""

import warnings

import pandas as pd

CSV_EXTENSIONS = (".csv", ".txt")

# Excel en español guarda los CSV con ";" y en codificación Windows: se prueban ambas cosas.
CSV_ENCODINGS = ("utf-8-sig", "latin-1")


def _read_csv(file, header):
    """CSV con separador detectado automáticamente (",", ";" o tabulador) y codificación UTF-8 o Windows."""
    for encoding in CSV_ENCODINGS:
        file.seek(0)
        try:
            return pd.read_csv(file, header=header, sep=None, engine="python", encoding=encoding, dtype=str)
        except UnicodeDecodeError:
            continue
    raise ValueError("No se pudo leer el CSV (codificación desconocida)")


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
            return _read_csv(file, header)
        with warnings.catch_warnings():
            # Los Excel que generan los portales no traen estilo por defecto; openpyxl solo avisa
            warnings.filterwarnings("ignore", message="Workbook contains no default style")
            return pd.read_excel(file, header=0 if header == "infer" else header)
    except Exception:
        file.seek(0)
        try:
            tables = pd.read_html(file) if header == "infer" else pd.read_html(file, header=header)
            return tables[0]
        except Exception as exc:
            raise ValueError(f"No se pudo leer el archivo de {label} ({upload.filename})") from exc


def read_bytes(content, filename, label, header="infer"):
    """Lee un archivo que llegó por red (no subido): Excel, o HTML con extensión .xls."""
    import io

    class _Upload:
        pass

    upload = _Upload()
    upload.file, upload.filename = io.BytesIO(content), filename
    return read_upload(upload, label, header=header)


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
