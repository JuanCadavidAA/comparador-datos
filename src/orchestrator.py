import pandas as pd
from src.pipeline import execute_pipeline, execute_pipeline_pb

def read_bitrix(file):
    """
    Bitrix puede venir como:
    - Excel real
    - HTML disfrazado
    """
    try:
        return pd.read_excel(file)
    except Exception:
        file.seek(0)
        try:
            return pd.read_html(file)[0]
        except Exception:
            raise ValueError("Archivo Bitrix inválido")

def load_sources(ciencuadras, fincaraiz, metro, web):
    """
    Construye la estructura de portales.
    """
    sources = []
    
    if ciencuadras:
        df_ciencuadras = pd.read_excel(ciencuadras.file)
        sources.append((df_ciencuadras, "Ciencuadras"))

    if fincaraiz:
        df_fincaraiz = pd.read_excel(fincaraiz.file)
        sources.append((df_fincaraiz, "FincaRaiz"))

    if metro:
        df_metro = pd.read_excel(metro.file, header=None)
        sources.append((df_metro, "Metrocuadrado"))

    if web:
        df_web = pd.read_csv(web.file)
        sources.append((df_web, "PaginaWeb"))

    return sources

def execute_request(mode, palomma, bitrix, bitrix_contactos=None, ciencuadras=None, fincaraiz=None, metro=None, web=None):
    """
    Controla el orquestamiento global de las lecturas y llamadas al pipeline respectivo.
    """
    # 1. Archivos internos (siempre presentes)
    df_palomma = pd.read_excel(palomma.file)
    df_bitrix = read_bitrix(bitrix.file)
    df_bitrix_contactos = read_bitrix(bitrix_contactos.file) if bitrix_contactos else None

    # 2. Selección de modo
    if mode == "palomma_bitrix":
        result, metrics = execute_pipeline_pb(df_palomma, df_bitrix, df_bitrix_contactos)
    else:
        # Fuentes externas
        sources = load_sources(ciencuadras, fincaraiz, metro, web)
        result, metrics = execute_pipeline(sources, df_palomma, df_bitrix)
        
    return result, metrics
