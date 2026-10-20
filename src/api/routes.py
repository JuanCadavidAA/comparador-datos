"""
Endpoints HTTP de la aplicación.

Los endpoints de procesamiento son funciones normales (def, no async def): FastAPI los ejecuta
en un hilo aparte, así una consulta larga a Bitrix no bloquea al resto de usuarios.
"""

import re
import unicodedata
from typing import Any

import pandas as pd
from fastapi import APIRouter, Depends
from fastapi.responses import FileResponse, StreamingResponse
from pydantic import BaseModel, Field

from src.api.dependencies import ComparisonRequest, comparison_request
from src.config import BITRIX_CACHE_MINUTES, STATIC_DIR
from src.exports import filter_by_export_states, to_excel_bytes
from src.integrations.bitrix_repository import get_bitrix_repository
from src.integrations.metrocuadrado_repository import get_metrocuadrado_repository
from src.orchestrator import run_comparison

PREVIEW_ROWS = 20
MAX_EXPORT_ROWS = 300_000
XLSX_MEDIA_TYPE = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"

router = APIRouter()


def _safe_filename(name):
    """Nombre de archivo ASCII seguro para la cabecera de descarga, siempre .xlsx."""
    ascii_name = unicodedata.normalize("NFKD", name).encode("ascii", "ignore").decode()
    ascii_name = re.sub(r"[^\w\- .]", "", ascii_name).strip().replace(" ", "_") or "resultado"
    return ascii_name if ascii_name.lower().endswith(".xlsx") else f"{ascii_name}.xlsx"


def _excel_response(df, filename):
    return StreamingResponse(
        to_excel_bytes(df),
        media_type=XLSX_MEDIA_TYPE,
        headers={"Content-Disposition": f"attachment; filename={_safe_filename(filename)}"},
    )


class ExportRequest(BaseModel):
    """Filas que el usuario está viendo en pantalla (ya filtradas) para descargar en Excel."""
    nombre: str = "resultado"
    columnas: list[str] = Field(..., min_length=1)
    filas: list[list[Any]] = Field(..., max_length=MAX_EXPORT_ROWS)


@router.get("/")
def index():
    return FileResponse(STATIC_DIR / "index.html")


@router.get("/bitrix/status")
def bitrix_status():
    """Indica si la API de Bitrix está configurada y qué datos hay en caché."""
    repository = get_bitrix_repository()
    if repository is None:
        return {"configurado": False}
    return {"configurado": True, "cache_minutos": BITRIX_CACHE_MINUTES, **repository.status()}


@router.get("/portales/status")
def portals_status():
    """Qué portales se pueden traer solos (sin subir el archivo)."""
    return {"metro": get_metrocuadrado_repository() is not None}


@router.post("/api/comparar")
def compare(request: ComparisonRequest = Depends(comparison_request)):
    """Resultado completo (para filtrar en pantalla) + métricas."""
    result, metrics = run_comparison(request)
    return {
        "success": True,
        "modo": request.mode,
        "metrics": metrics,
        "columnas": list(result.columns),
        "filas": result.to_numpy().tolist(),
    }


@router.post("/api/exportar")
def export(body: ExportRequest):
    """Convierte en Excel las filas que se ven en pantalla con los filtros aplicados."""
    if any(len(row) != len(body.columnas) for row in body.filas):
        raise ValueError("Cada fila debe tener el mismo número de valores que columnas")
    return _excel_response(pd.DataFrame(body.filas, columns=body.columnas), body.nombre)


# =========================
# ENDPOINTS ANTERIORES (se mantienen por compatibilidad)
# =========================
@router.post("/process-preview")
def process_preview(request: ComparisonRequest = Depends(comparison_request)):
    """Métricas + primeras filas del resultado para mostrar en pantalla."""
    result, metrics = run_comparison(request)
    return {
        "success": True,
        "data": result.head(PREVIEW_ROWS).to_dict(orient="records"),
        "metrics": metrics,
    }


@router.post("/process-excel")
def process_excel(request: ComparisonRequest = Depends(comparison_request)):
    """Resultado completo en Excel."""
    result, _ = run_comparison(request)
    return _excel_response(result, "resultado.xlsx")


@router.post("/process-excel-filtered")
def process_excel_filtered(request: ComparisonRequest = Depends(comparison_request)):
    """Resultado filtrado por los estados de interés de Palomma."""
    result, _ = run_comparison(request)
    return _excel_response(filter_by_export_states(result), "resultado_filtrado.xlsx")
