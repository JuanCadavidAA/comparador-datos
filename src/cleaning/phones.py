"""Limpieza y normalización de teléfonos colombianos."""

import re

import pandas as pd

_DIGITS = re.compile(r"\d{7,15}")
_FLOAT_TEXT = re.compile(r"\d+\.0+")                       # 3001234567.0 (número leído como texto)
_SEPARATOR_BETWEEN_DIGITS = re.compile(r"(?<=\d)[\s\-.()]+(?=\d)")   # 300 123-45.67, (300) 123 4567
_SEVERAL_PHONES = re.compile(r"[/,;|]|\s+(?:y|o)\s+")       # "300... / 310..." o "300... y 310..."

# ID de WhatsApp de usuarios que ocultan su número (BSUID de Meta): "CO.1234567890123456".
# Palomma lo trae en "ID de WhatsApp" y Bitrix lo guarda en el teléfono como "+CO.1234...".
_WHATSAPP_ID = re.compile(r"\b([a-z]{2})\.(\d{6,})", re.IGNORECASE)


def normalize_whatsapp_id(value):
    """'+CO.1234567890123456' o 'co.1234567890123456' -> 'CO.1234567890123456'; None si no es un ID de WhatsApp."""
    if value is None or pd.isna(value):
        return None
    match = _WHATSAPP_ID.search(str(value))
    return f"{match.group(1).upper()}.{match.group(2)}" if match else None


def _first_phone(text):
    """
    Primer teléfono del texto. Si una celda trae varios ("300... / 310..."), se toma el primero.
    Los espacios, guiones, puntos y paréntesis entre dígitos se ignoran ("+57 (300) 123-4567").
    """
    for chunk in _SEVERAL_PHONES.split(text):
        joined = _SEPARATOR_BETWEEN_DIGITS.sub("", chunk)
        for digits in re.findall(r"\d+", joined):
            if 9 <= len(digits) <= 15:
                return digits
        # Dos números separados solo por espacio quedan pegados (más de 15 dígitos): se miran por separado
        for digits in _DIGITS.findall(chunk):
            if 9 <= len(digits) <= 15:
                return digits
    return None


def clean_phone_number(value):
    """
    Devuelve el teléfono normalizado (solo dígitos, sin prefijo 57) o None si no es válido.

    - Descarta enlaces e IDs de WhatsApp ("+CO.1234..."), que no son teléfonos.
    - Corrige números en notación científica que vienen de Excel (3.0012e+09).
    - Ignora espacios, guiones, puntos y paréntesis entre dígitos ("+57 300 123 4567").
    - Si la celda trae varios teléfonos, toma el primero con 9 a 15 dígitos.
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

    if _FLOAT_TEXT.fullmatch(text):
        text = text.split(".")[0]

    phone = _first_phone(text)
    if phone is None:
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
