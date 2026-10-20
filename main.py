"""
Punto de entrada del servidor.

Ejecutar desde la raíz del proyecto:
    uvicorn main:app --reload
"""

from src.api.app import create_app

app = create_app()
