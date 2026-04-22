import re
import pandas as pd

def clean_phone_number(number):
    if number is None or pd.isna(number):
        return None

    number = str(number).strip().lower()

    if number in ["nan", "none", ""]:
        return None

    if "http" in number:
        return None

    # corregir notación científica
    if "e+" in number:
        try:
            number = str(int(float(number)))
        except:
            return None

    # =========================
    # EXTRAER POSIBLES NÚMEROS
    # =========================
    candidates = re.findall(r'\d{7,15}', number)

    if not candidates:
        return None

    phone = candidates[0]

    # =========================
    # VALIDACIÓN LONGITUD GLOBAL
    # =========================
    if not (9 <= len(phone) <= 15):
        return None

    # =========================
    # NORMALIZACIÓN COLOMBIA
    # =========================
    if len(phone) == 10 and phone.startswith("3"):
        return "57" + phone

    if phone.startswith("57") and len(phone) == 12:
        return phone

    # =========================
    # INTERNACIONALES
    # =========================
    return phone
