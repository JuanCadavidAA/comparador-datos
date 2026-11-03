"""
Configuración central del proyecto: rutas y constantes de negocio.

Si cambia el formato de un portal o los estados que interesan en Palomma,
este es el único archivo que hay que tocar.
"""

import os
from pathlib import Path

from dotenv import load_dotenv

# =========================
# RUTAS
# =========================
BASE_DIR = Path(__file__).resolve().parent.parent
STATIC_DIR = BASE_DIR / "static"

# Variables privadas (webhook de Bitrix) en el archivo .env, que no se sube a git
load_dotenv(BASE_DIR / ".env")

# =========================
# API DE BITRIX
# =========================
# URL del webhook entrante, p. ej. https://<portal>.bitrix24.es/rest/<usuario>/<token>/
# Si está vacía, Bitrix solo se puede cargar subiendo los archivos exportados.
BITRIX_WEBHOOK_URL = os.getenv("BITRIX_WEBHOOK_URL", "").strip()

# Minutos que se reutilizan los datos descargados antes de volver a consultar la API.
BITRIX_CACHE_MINUTES = int(os.getenv("BITRIX_CACHE_MINUTES", "30"))

# =========================
# METROCUADRADO (conexión directa, sin API oficial)
# =========================
# Si están, en el modo de portales Metrocuadrado se trae solo cuando no se sube el archivo.
METRO_USUARIO = os.getenv("METRO_USUARIO", "").strip()
METRO_CLAVE = os.getenv("METRO_CLAVE", "")
# Días que se consultan si no se eligen fechas
METRO_DEFAULT_DAYS = 30

# =========================
# PÁGINA WEB: lista InboxCorreos de SharePoint por Microsoft Graph
# =========================
# Aplicación registrada en Microsoft Entra ID con permiso Sites.Selected (solo lectura del sitio).
# Si están los tres datos, en el modo de portales la página web se trae sola cuando no se sube archivo.
GRAPH_TENANT_ID = os.getenv("GRAPH_TENANT_ID", "").strip()
GRAPH_CLIENT_ID = os.getenv("GRAPH_CLIENT_ID", "").strip()
GRAPH_CLIENT_SECRET = os.getenv("GRAPH_CLIENT_SECRET", "").strip()
WEB_SITE_URL = os.getenv(
    "WEB_SITE_URL", "https://albertoalvarezcom-my.sharepoint.com/personal/soportetic_albertoalvarez_com"
).strip().rstrip("/")
WEB_LIST_NAME = os.getenv("WEB_LIST_NAME", "InboxCorreos").strip()

# =========================
# MODOS DE COMPARACIÓN
# (deben coincidir con los "value" del formulario en index.html)
# =========================
MODE_FULL = "completo"
MODE_PALOMMA_BITRIX = "palomma_bitrix"

# =========================
# PORTALES
# =========================
# Formato ANTERIOR de Metrocuadrado (sin encabezado): índice de la columna de teléfono (0 = primera).
# El formato actual ("contactos_recibidos", con encabezado Telefono) se detecta solo.
METRO_TEL_COL = 7

# =========================
# PALOMMA
# =========================
PALOMMA_RENAME = {
    "precio mínimo - perfilamiento": "canon_min",
    "precio máximo - perfilamiento": "canon_max",
}

# Estados que cuentan como prioritarios en la métrica "Faltan en CRM (Pre-cita / Redirección)".
PRIORITY_STATES = ["pre-cita", "precita", "redirección humano", "redireccion humano", "pre cita"]

# =========================
# BITRIX
# =========================
BITRIX_RENAME = {"creado": "created_in_bitrix"}

# Posibles nombres de la columna del vendedor en Bitrix Prospectos.
VENDOR_COLUMN_OPTIONS = [
    "persona responsable", "responsable", "vendedor", "asignada",
    "asignado", "asignado a", "prospecto", "asesor",
]

# Posibles nombres de la columna ID en Bitrix Contactos (en orden de prioridad).
CONTACT_ID_OPTIONS = ["id", "id crm", "id de crm", "id contacto", "id de contacto"]

# Campo de teléfono principal en Bitrix Contactos (se apila primero).
CONTACT_MAIN_PHONE_FIELD = "UF_CRM_TE0"                      # nombre en la API
CONTACT_MAIN_PHONE_COLUMN = CONTACT_MAIN_PHONE_FIELD.lower()  # nombre normalizado en el DataFrame

# Fragmentos que identifican columnas de teléfono en Bitrix Contactos.
CONTACT_PHONE_HINTS = ["tel", "móvil", "movil", "vil", "uf_crm_te"]

# =========================
# IDENTIDAD DE WHATSAPP (BSUID y @usuario)
# =========================
# Clientes que escriben por WhatsApp sin mostrar su número se identifican por:
#   - BSUID:   "CO.1234567890123456" (ID de WhatsApp de Meta)
#   - Usuario: "@nombre" (nombre de usuario de WhatsApp)
# Campos personalizados en Bitrix (nombres en la API):
LEAD_BSUID_FIELD = "UF_CRM_1788446092051"       # Prospecto: "BSUID para validar."
LEAD_USERNAME_FIELD = "UF_CRM_1788446081893"    # Prospecto: "@Usuario para validar."
CONTACT_BSUID_FIELD = "UF_CRM_1788445889871"    # Contacto:  "BSUID"
CONTACT_USERNAME_FIELD = "UF_CRM_1786458989056" # Contacto:  "@Nombre de Usuario"

# Posibles nombres de columna en los archivos (en minúsculas y sin puntos)
BSUID_COLUMNS = [
    "bsuid", "bsuid para validar", "id de whatsapp",
    LEAD_BSUID_FIELD.lower(), CONTACT_BSUID_FIELD.lower(),
]
USERNAME_COLUMNS = [
    "usuario de whatsapp", "@nombre de usuario", "@usuario para validar",
    LEAD_USERNAME_FIELD.lower(), CONTACT_USERNAME_FIELD.lower(),
]

# Un @usuario más corto que esto se ignora (evita coincidencias por casualidad)
MIN_USERNAME_LENGTH = 3

# =========================
# PORTAL / MEDIO (de dónde llegó el lead)
# =========================
# Campos de lista del prospecto en Bitrix, en orden de preferencia:
#   UF_CRM_1728934499 "Portal / Medio.*"  (lista completa: Finca Raíz, Página Web, Aviso, MLS…)
#   UF_CRM_1727189949 "Portal / Medio"    (solo portales)
LEAD_PORTAL_FIELDS = ["UF_CRM_1728934499", "UF_CRM_1727189949"]

# Posibles nombres de esas columnas en el Excel exportado de Bitrix (minúsculas y sin puntos)
PORTAL_COLUMNS = ["portal / medio*", "portal / medio", "portal/medio"] + [f.lower() for f in LEAD_PORTAL_FIELDS]

# Columna de Palomma con el canal por el que llegó la persona
PALOMMA_ORIGIN_COLUMN = "origen"

NOT_FOUND = "No encontrado"
