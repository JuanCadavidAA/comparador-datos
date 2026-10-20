"""
Orquestador: obtiene los datos de la petición (archivos o API de Bitrix)
y ejecuta el modo de comparación elegido.
"""

from src.comparisons.full import run_full_comparison
from src.comparisons.palomma_bitrix import run_palomma_bitrix_comparison
from src.config import MODE_FULL, MODE_PALOMMA_BITRIX
from src.integrations.bitrix_repository import get_bitrix_repository
from src.loaders import load_portals, read_upload


# =========================
# ORIGEN DE LOS DATOS DE BITRIX
# =========================
def _load_bitrix_prospects(request, sources):
    """Si se subió el archivo se usa; si no, se consulta la API."""
    if request.bitrix:
        sources.append("Prospectos: archivo")
        return read_upload(request.bitrix, "Bitrix Prospectos")

    repository = get_bitrix_repository()
    if repository is None:
        raise ValueError(
            "Sube el archivo de Bitrix Prospectos o configura BITRIX_WEBHOOK_URL en el archivo .env"
        )

    frame = repository.prospects(refresh=request.refresh_bitrix)
    sources.append(f"Prospectos: API ({repository.fetched_at('prospectos')})")
    return frame


def _load_bitrix_contacts(request, sources):
    """Contactos es opcional: archivo si se subió, API si está configurada, o nada."""
    if request.bitrix_contactos:
        sources.append("Contactos: archivo")
        return read_upload(request.bitrix_contactos, "Bitrix Contactos")

    repository = get_bitrix_repository()
    if repository is None:
        return None

    frame = repository.contacts(refresh=request.refresh_bitrix)
    sources.append(f"Contactos: API ({repository.fetched_at('contactos')})")
    return frame


# =========================
# EJECUCIÓN
# =========================
def run_comparison(request):
    """
    request: ComparisonRequest (ver src/api/dependencies.py).
    Devuelve (DataFrame resultado, dict métricas).
    """
    if request.mode not in (MODE_FULL, MODE_PALOMMA_BITRIX):
        raise ValueError(f"Modo de comparación desconocido: {request.mode}")

    sources = []
    df_palomma = read_upload(request.palomma, "Palomma")

    if request.mode == MODE_PALOMMA_BITRIX:
        df_bitrix = _load_bitrix_prospects(request, sources)
        df_contacts = _load_bitrix_contacts(request, sources)
        result, metrics = run_palomma_bitrix_comparison(df_palomma, df_bitrix, df_contacts)
    else:
        portals = load_portals(request.ciencuadras, request.fincaraiz, request.metro, request.web)
        df_bitrix = _load_bitrix_prospects(request, sources)
        df_contacts = _load_bitrix_contacts(request, sources)
        result, metrics = run_full_comparison(portals, df_palomma, df_bitrix, df_contacts)

    metrics["fuente_bitrix"] = " · ".join(sources)
    return result, metrics
