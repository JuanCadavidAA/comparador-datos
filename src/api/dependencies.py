"""Parámetros comunes de las peticiones: el modo y los archivos subidos."""

from dataclasses import dataclass
from typing import Optional

from fastapi import File, Form, UploadFile

from src.config import MODE_FULL


@dataclass
class ComparisonRequest:
    mode: str
    palomma: UploadFile
    bitrix: Optional[UploadFile] = None            # si falta, se usa la API de Bitrix
    bitrix_contactos: Optional[UploadFile] = None  # si falta, se usa la API de Bitrix
    ciencuadras: Optional[UploadFile] = None
    fincaraiz: Optional[UploadFile] = None
    metro: Optional[UploadFile] = None
    web: Optional[UploadFile] = None
    refresh_bitrix: bool = False                   # ignorar la caché y volver a consultar la API


def comparison_request(
    modo: str = Form(MODE_FULL),
    actualizar_bitrix: bool = Form(False),
    palomma: UploadFile = File(...),
    bitrix: Optional[UploadFile] = File(None),
    bitrix_contactos: Optional[UploadFile] = File(None),
    ciencuadras: Optional[UploadFile] = File(None),
    fincaraiz: Optional[UploadFile] = File(None),
    metro: Optional[UploadFile] = File(None),
    web: Optional[UploadFile] = File(None),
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
    )
