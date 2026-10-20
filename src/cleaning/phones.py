"""Limpieza y normalización de teléfonos colombianos."""

import re

import pandas as pd

_DIGITS = re.compile(r"\d{7,15}")

# ID de WhatsApp de usuarios que ocultan su número (BSUID de Meta): "CO.1234567890123456".
# Palomma lo trae en "ID de WhatsApp" y Bitrix lo guarda en el teléfono como "+CO.1234...".
_WHATSAPP_ID = re.compile(r"\b([a-z]{2})\.(\d{6,})", re.IGNORECASE)


def normalize_whatsapp_id(value):
    """'+CO.1234567890123456' o 'co.1234567890123456' -> 'CO.1234567890123456'; None si no es un ID de WhatsApp."""
    if value is None or pd.isna(value):
        return None
    match = _WHATSAPP_ID.search(str(value))
    return f"{match.group(1).upper()}.{match.group(2)}" if match else None


def clean_phone_number(value):
    """
    Devuelve el teléfono normalizado (solo dígitos, sin prefijo 57) o None si no es válido.

    - Descarta enlaces e IDs de WhatsApp ("+CO.1234..."), que no son teléfonos.
    - Corrige números en notación científica que vienen de Excel (3.0012e+09).
    - Toma la primera secuencia de 7 a 15 dígitos.
    - Exige entre 9 y 15 dígitos.
    - Quita el prefijo 57 cuando el número tiene más de 10 dígitos.
    """
    if value is None or pd.isna(value):
        return None

    text = str(value).strip().lower()

    if text in ("nan", "none", "") or "http" in text or _WHATSAPP_ID.search(text):
        return None

    if "e+" in text:
        try:
            text = str(int(float(text)))
        except (ValueError, OverflowError):
            return None

    candidates = _DIGITS.findall(text)
    if not candidates:
        return None

    phone = candidates[0]

    if not 9 <= len(phone) <= 15:
        return None

    if phone.startswith("57") and len(phone) > 10:
        phone = phone[2:]

    return phone


def display_value(value):
    """
    Valor original para mostrar al usuario. Excel guarda los teléfonos como número:
    573001234567.0 -> "573001234567". Vacíos -> None.
    """
    if value is None or pd.isna(value):
        return None
    if isinstance(value, float) and value.is_integer():
        return str(int(value))
    text = str(value).strip()
    return text or None


def add_clean_phone(df, phone_col):
    """Agrega la columna clean_phone y descarta las filas sin teléfono válido."""
    df = df.copy()
    df["clean_phone"] = df[phone_col].apply(clean_phone_number)
    return df[df["clean_phone"].notnull()]
