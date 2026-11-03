import pandas as pd
import pytest

from src.cleaning.columns import detect_phone_column
from src.cleaning.phones import clean_phone_number, normalize_whatsapp_id


@pytest.mark.parametrize("raw, expected", [
    ("3001234567", "3001234567"),
    ("300 123 4567", "3001234567"),          # espacios, guiones y paréntesis se ignoran
    ("+57 300 123 4567", "3001234567"),
    ("+57 (300) 123-4567", "3001234567"),
    ("300.123.4567", "3001234567"),
    ("3001234567.0", "3001234567"),          # número leído como texto desde Excel
    ("3001234567 / 3109876543", "3001234567"),   # varios teléfonos: el primero
    ("3001234567 3109876543", "3001234567"),
    ("Cel: 300 123 4567 y fijo 604 123 4567", "3001234567"),
    ("2026-10-20", None),                    # una fecha no es un teléfono
    ("+573001234567", "3001234567"),         # quita el prefijo 57
    ("573001234567", "3001234567"),
    (3.001234567e9, "3001234567"),           # notación científica de Excel
    ("6041234567", "6041234567"),            # fijo con indicativo
    ("123", None),                           # muy corto
    ("", None),
    (None, None),
    (float("nan"), None),
    ("abc", None),
    ("https://wa.me/573001234567", None),    # enlaces se descartan
    ("+CO.1234567890123456", None),          # ID de WhatsApp, no es teléfono
    ("CO.123456789012345", None),
])
def test_clean_phone_number(raw, expected):
    assert clean_phone_number(raw) == expected


@pytest.mark.parametrize("raw, expected", [
    ("+CO.1234567890123456", "CO.1234567890123456"),
    ("co.12345678901234567", "CO.12345678901234567"),
    ("+573001234567", None),
    ("juan.perez@correo.co", None),
    (None, None),
    (float("nan"), None),
])
def test_normalize_whatsapp_id(raw, expected):
    assert normalize_whatsapp_id(raw) == expected


def test_detect_phone_column_prefers_exact_name():
    df = pd.DataFrame(columns=["tel. fijo", "teléfono", "nombre"])
    assert detect_phone_column(df) == "teléfono"


def test_detect_phone_column_falls_back_to_prefix():
    df = pd.DataFrame(columns=["nombre", "telefono contacto"])
    assert detect_phone_column(df) == "telefono contacto"


def test_detect_phone_column_none():
    assert detect_phone_column(pd.DataFrame(columns=["nombre", "email"])) is None


@pytest.mark.parametrize("name", ["Celular", "Número de celular", "Móvil", "WhatsApp"])
def test_detect_phone_column_accepts_mobile_names(name):
    df = pd.DataFrame(columns=["nombre", name.lower(), "correo"])
    assert detect_phone_column(df) == name.lower()
