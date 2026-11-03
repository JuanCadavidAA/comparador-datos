"""Parámetros comunes de las peticiones: el modo y los archivos subidos."""

from dataclasses import dataclass

from fastapi import File, Form, UploadFile

from src.config import MODE_FULL


@dataclass
class ComparisonRequest:
    mode: str
    palomma: UploadFile
    bitrix: UploadFile | None = None            # si falta, se usa la API de Bitrix
    bitrix_contactos: UploadFile | None = None  # si falta, se usa la API de Bitrix
    ciencuadras: UploadFile | None = None
    fincaraiz: UploadFile | None = None
    metro: UploadFile | None = None
    web: UploadFile | None = None
    refresh_bitrix: bool = False                   # ignorar la caché y volver a consultar la API
    metro_desde: str = ""                          # fechas del reporte de Metrocuadrado (AAAA-MM-DD)
    metro_hasta: str = ""
    web_por_fechas: bool = False                   # aplicar el periodo también a la página web


def comparison_request(
    modo: str = Form(MODE_FULL),
    actualizar_bitrix: bool = Form(False),
    metro_desde: str = Form(""),
    metro_hasta: str = Form(""),
    web_por_fechas: bool = Form(False),
    palomma: UploadFile = File(...),
    bitrix: UploadFile | None = File(None),
    bitrix_contactos: UploadFile | None = File(None),
    ciencuadras: UploadFile | None = File(None),
    fincaraiz: UploadFile | None = File(None),
    metro: UploadFile | None = File(None),
    web: UploadFile | None = File(None),
) -> ComparisonRequest:
    """Dependencia de FastAPI: los nombres de los parámetros coinciden con los campos del formulario."""
    return ComparisonRequest(
        mode=modo,
        palomma=palomma,
        bitrix=bitrix,
        bitrix_contactos=bitrix_contactos,
        ciencuadras=ciencuadras,
        fincaraiz=fincaraiz,
        metro=metro,
        web=web,
        refresh_bitrix=actualizar_bitrix,
        metro_desde=metro_desde,
        metro_hasta=metro_hasta,
        web_por_fechas=web_por_fechas,
    )
