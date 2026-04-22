import pandas as pd
from src.cleaners import clean_phone_number

# =========================
# DETECCIÓN DE TELÉFONO
# =========================
def detect_phone_column(df):
    for col in df.columns:
        clean_col = col.strip().lower()

        if clean_col in ["telefono", "teléfono"]:
            return col

        if clean_col.startswith("tel"):
            return col

    return None

# =========================
# LIMPIEZA BASE
# =========================
def apply_cleaning(df, tel_col):
    df = df.copy()

    df["clean_phone"] = df[tel_col].apply(clean_phone_number)

    # Filtrar inválidos
    df = df[df["clean_phone"].notnull()]

    return df

# =========================
# PROCESAR DATAFRAME GENÉRICO
# =========================
def process_dataframe(df, source):
    df = df.copy()

    df.columns = [col.strip().lower() for col in df.columns]

    tel_col = detect_phone_column(df)
    if not tel_col:
        raise ValueError(f"No se encontró columna teléfono en {source}")

    df = apply_cleaning(df, tel_col)

    df["source"] = source

    return df[["clean_phone", "source"]]

# =========================
# CASOS ESPECIALES
# =========================
def process_metrocuadrado(df):
    df = df.copy()

    tel_col = 7  # columna fija
    df = apply_cleaning(df, tel_col)

    df["source"] = "Metrocuadrado"

    return df[["clean_phone", "source"]]

# =========================
# PALOMMA
# =========================
def process_palomma(df):
    df = df.copy()

    df.columns = [col.strip().lower() for col in df.columns] #renombra las columnas a minúsculas
    df = df.rename(columns={
    "precio mínimo - perfilamiento": "canon_min",
    "precio máximo - perfilamiento": "canon_max"
    })

    tel_col = detect_phone_column(df)
    if not tel_col:
        raise ValueError("No se encontró columna teléfono en Palomma")

    df["palomma_phone"] = df[tel_col].astype(str)
    df["clean_phone"] = df[tel_col].apply(clean_phone_number)

    return df[["clean_phone", "palomma_phone", "estado", "canon_min", "canon_max"]]

# =========================
# BITRIX
# =========================
def process_bitrix(df):
    df = df.copy()

    df.columns = [col.strip().lower() for col in df.columns]
    df = df.rename(columns={
        "creado": "created_in_bitrix"
    })

    if "created_in_bitrix" not in df.columns:
        df["created_in_bitrix"] = "No encontrado"

    tel_col = detect_phone_column(df)
    if not tel_col:
        raise ValueError("No se encontró columna teléfono en Bitrix")

    df["bitrix_phone"] = df[tel_col]
    df["clean_phone"] = df[tel_col].apply(clean_phone_number)

    # Buscar Vendedor / Persona Responsable
    vendor_options = ["persona responsable", "responsable", "vendedor", "asignada", "asignado", "asignado a", "prospecto", "asesor"]
    vendor_col = next((c for c in df.columns if c in vendor_options), None)
    df["prospecto"] = df[vendor_col] if vendor_col else "No encontrado"

    return df[["clean_phone", "bitrix_phone", "created_in_bitrix", "prospecto"]]

# =========================
# BITRIX CONTACTOS
# =========================
def process_bitrix_contacts(df):
    df = df.copy()

    df.columns = [str(col).strip().lower() for col in df.columns]

    # Limpieza más profunda de las columnas para Bitrix
    clean_mapped_columns = {c: c.replace(".", "").strip() for c in df.columns}
    
    # Buscar ID CRM en contactos de forma prioritaria
    id_options = ["id", "id crm", "id de crm", "id contacto", "id de contacto"]
    
    id_col = None
    for option in id_options:
        for col_original, col_clean in clean_mapped_columns.items():
            if col_clean == option:
                id_col = col_original
                break
        if id_col:
            break
            
    df["id_crm"] = df[id_col] if id_col else "No encontrado"
    
    # Encontrar TODAS las columnas de teléfono (Móvil, Teléfono, etc.)
    phone_cols = []
    for c in df.columns:
        c_str = c.strip().lower()
        if "teléfono" in c_str or "telefono" in c_str or "móvil" in c_str or "movil" in c_str or "uf_crm_te" in c_str:
            phone_cols.append(c)
            
    if not phone_cols:
        return pd.DataFrame(columns=["clean_phone", "bitrix_contacts_phone", "id_crm"])

    # Hacer un melt para apilar todos los números, manteniendo el id_crm
    df_melt = df.melt(id_vars=["id_crm"], value_vars=phone_cols, value_name="bitrix_contacts_phone")
    df_melt = df_melt[df_melt["bitrix_contacts_phone"].notnull()]
    
    df_melt["clean_phone"] = df_melt["bitrix_contacts_phone"].apply(clean_phone_number)
    df_melt = df_melt[df_melt["clean_phone"].notnull()]

    return df_melt[["clean_phone", "bitrix_contacts_phone", "id_crm"]]

# =========================
# DETECCIÓN DE TELÉFONO Y METRICAS GLOBALES
# =========================
def calculate_metrics(externals, df_palomma, df_bitrix, result):
    metrics = {}

    # EXTERNOS
    metrics["total_externos"] = len(externals)
    metrics["telefonos_unicos_externos"] = externals["clean_phone"].nunique()

    # MATCH CON PALOMMA
    match_palomma = result["palomma_phone"].notnull()
    metrics["coinciden_palomma"] = int(match_palomma.sum())

    # MATCH CON BITRIX
    match_bitrix = result["bitrix_phone"].notnull()
    metrics["coinciden_bitrix"] = int(match_bitrix.sum())

    # AMBOS
    both = match_palomma & match_bitrix
    metrics["coinciden_ambos"] = int(both.sum())

    # NINGUNO
    none = (~match_palomma) & (~match_bitrix)
    metrics["solo_externos"] = int(none.sum())
    
    # =========================
    # PUNTO A: DESGLOSE POR ORIGEN
    # =========================
    metrics["desglose_origen"] = {}
    for source in result["source"].dropna().unique():
        df_source = result[result["source"] == source]
        m_pal = df_source["palomma_phone"].notnull()
        m_bit = df_source["bitrix_phone"].notnull()
        m_nin = (~m_pal) & (~m_bit)
        
        metrics["desglose_origen"][str(source)] = {
            "total": int(len(df_source)),
            "coinciden_palomma": int(m_pal.sum()),
            "coinciden_bitrix": int(m_bit.sum()),
            "solo_externos": int(m_nin.sum())
        }

    # =========================
    # PUNTO B: ANÁLISIS DE ESTADOS (PALOMMA)
    # =========================
    df_states = result[result["palomma_phone"].notnull()]
    if "estado" in df_states.columns:
        state_counts = df_states["estado"].value_counts().to_dict()
        import pandas as pd
        metrics["estados_palomma"] = {
            (str(k) if pd.notna(k) and str(k).strip() else "Sin Estado"): int(v) 
            for k, v in state_counts.items()
        }
    else:
        metrics["estados_palomma"] = {}

    return metrics

# =========================
# UNIÓN FINAL
# =========================
def build_result(externals, df_palomma, df_bitrix):
    result = externals.merge(
        df_palomma,
        how="left",
        on="clean_phone"
    )

    result = result.merge(
        df_bitrix,
        how="left",
        on="clean_phone"
    )

    columns = [
        "clean_phone",
        "source",
        "palomma_phone",
        "estado",
        "canon_min",
        "canon_max",
        "bitrix_phone",
        "created_in_bitrix"
    ]

    return result[columns]

def execute_pipeline(source_dataframes, df_palomma, df_bitrix):

    processed = []

    for df, source in source_dataframes:
        if source.lower() == "metrocuadrado":
            df_proc = process_metrocuadrado(df)
        else:
            df_proc = process_dataframe(df, source)

        processed.append(df_proc)

    if not processed:
        raise ValueError("No se procesaron fuentes externas")

    externals = pd.concat(processed, ignore_index=True)

    df_palomma = process_palomma(df_palomma)
    df_bitrix = process_bitrix(df_bitrix)

    externals = externals.drop_duplicates(subset=["clean_phone"])
    df_palomma = df_palomma.drop_duplicates(subset=["clean_phone"])
    df_bitrix = df_bitrix.drop_duplicates(subset=["clean_phone"])

    result = build_result(externals, df_palomma, df_bitrix)

    result["palomma_phone"] = result["palomma_phone"].replace(r'^\s*$', None, regex=True)
    result["bitrix_phone"] = result["bitrix_phone"].replace(r'^\s*$', None, regex=True)

    print("Palomma null:", result["palomma_phone"].isnull().sum())
    print("Bitrix null:", result["bitrix_phone"].isnull().sum())

    metrics = calculate_metrics(externals, df_palomma, df_bitrix, result)

    # LIMPIEZA GLOBAL
    import numpy as np
    result = result.replace([np.nan, np.inf, -np.inf], None)

    return result, metrics

# =========================
# PIPELINE PALOMMA VS BITRIX
# =========================
def calculate_metrics_pb(df_palomma, result):
    metrics = {}
    
    metrics["total_palomma"] = len(df_palomma)
    
    match_prospects = result["bitrix_phone"].notnull()
    match_contacts = result.get("bitrix_contacts_phone", pd.Series(dtype=bool)).notnull()
    
    metrics["en_prospectos"] = int(match_prospects.sum())
    metrics["en_contactos"] = int(match_contacts.sum())
    
    metrics["en_ambos"] = int((match_prospects & match_contacts).sum())
    metrics["no_crm"] = int((~match_prospects & ~match_contacts).sum())
    
    return metrics

def execute_pipeline_pb(df_palomma, df_bitrix, df_bitrix_contactos=None):
    df_palomma = process_palomma(df_palomma)
    df_bitrix = process_bitrix(df_bitrix)

    df_palomma = df_palomma.drop_duplicates(subset=["clean_phone"])
    df_bitrix = df_bitrix.drop_duplicates(subset=["clean_phone"])

    # LEFT join desde palomma
    result = df_palomma.merge(
        df_bitrix,
        how="left",
        on="clean_phone"
    )

    if df_bitrix_contactos is not None:
        df_contacts = process_bitrix_contacts(df_bitrix_contactos)
        df_contacts = df_contacts.drop_duplicates(subset=["clean_phone"])
        result = result.merge(
            df_contacts,
            how="left",
            on="clean_phone"
        )
    else:
        result["bitrix_contacts_phone"] = None

    result["palomma_phone"] = result["palomma_phone"].replace(r'^\s*$', None, regex=True)
    result["bitrix_phone"] = result["bitrix_phone"].replace(r'^\s*$', None, regex=True)
    result["bitrix_contacts_phone"] = result["bitrix_contacts_phone"].replace(r'^\s*$', None, regex=True)

    metrics = calculate_metrics_pb(df_palomma, result)

    import numpy as np
    result = result.replace([np.nan, np.inf, -np.inf], None)

    # Dejar solo las columnas requeridas y formatearlas
    final_columns = ["palomma_phone", "estado", "bitrix_phone", "id_crm", "prospecto", "bitrix_contacts_phone"]
    for c in final_columns:
        if c not in result.columns:
            result[c] = None

    result = result[final_columns]
    result = result.rename(columns={
        "palomma_phone": "Teléfono Palomma",
        "estado": "Estado Palomma",
        "bitrix_phone": "Teléfono Bitrix (Prospectos)",
        "id_crm": "ID CRM",
        "prospecto": "Vendedor",
        "bitrix_contacts_phone": "Teléfono Bitrix (Contactos)"
    })

    return result, metrics