# Radar de Leads - Alberto Álvarez S.A.

> Antes llamado "Comparador de datos". El repositorio y la carpeta conservan el nombre `comparador_datos`.

Aplicación web interna de Alberto Álvarez S.A. para **cruzar, normalizar y comparar** los leads que llegan de los portales inmobiliarios y de la página web contra los CRMs de la compañía (Palomma y Bitrix24), y encontrar los que no quedaron registrados. El cruce usa teléfono, @usuario de WhatsApp y BSUID.

---

## Stack Tecnológico

* **Backend (API):** FastAPI (Python 3)
* **Procesamiento de datos:** Pandas, Openpyxl (generación de Excel)
* **Integraciones:** Bitrix24 (webhook REST), Metrocuadrado (conexión directa) y SharePoint (Microsoft Graph), con Requests y lxml
* **Frontend:** JavaScript, HTML5 y CSS3 sin frameworks

---

## Características Principales

1. **Limpieza de teléfonos colombianos:** corrige la notación científica de Excel, ignora espacios, guiones y paréntesis (`+57 (300) 123-4567`), toma el primero si una celda trae varios, descarta enlaces y textos sin número, y quita el prefijo `57`, para que el cruce compare los números sin código de país.
2. **Apilado de teléfonos en Bitrix Contactos:** un contacto puede tener varios teléfonos (móvil, trabajo, etc.). Se apilan todos conservando el `ID CRM`, con `UF_CRM_TE0` como teléfono principal.
3. **Resultados en pantalla con filtros:** el resultado completo se revisa en el navegador sin descargarlo. Se ve así:
   * **Resumen:** una frase con la respuesta (cuántos faltan y cuántos son prioritarios) y una barra de composición. Cada tramo de la barra filtra la tabla.
   * **Hallazgos:** cómo se encontró a cada persona, faltantes por estado y, en el modo de portales, el desglose por portal.
   * **Tabla de detalle:**
     * Filtros rápidos por resultado y "Prioritarios sin CRM".
     * Filtro por estado de Palomma, con el atajo "Pre-cita, Redirección e Inactivo".
     * Filtro por "Encontrado por" (teléfono, @usuario o BSUID) o por portal.
     * Búsqueda: acepta teléfonos con espacios.
     * Orden por columna y paginación.
   * **Descargas:** "Descargar esta vista" baja en Excel exactamente lo que se ve con los filtros aplicados, y "Descargar todo" baja el resultado completo.
4. **Fuentes automáticas:** si no se sube el archivo, la app trae los datos sola: prospectos y contactos de **Bitrix24** por API, el reporte de **Metrocuadrado** y la lista de la **Página web** (SharePoint). Ver las secciones de cada integración más abajo.
5. **Archivos tal como llegan:** Excel, HTML exportado como `.xls` (Bitrix) y CSV con `,` o `;` en UTF-8 o codificación de Windows (CSV guardado desde Excel en español). Si un portal pone un título antes de la tabla, el encabezado se busca en las primeras filas. En el modo de portales basta con subir uno o varios portales; no hacen falta los cuatro.
6. **Mensajes de error claros:** si a un archivo le falta una columna, no tiene ningún teléfono válido o no se puede leer, la pantalla dice cuál y por qué.
7. **Modo claro y oscuro:** sigue el tema del sistema y se puede cambiar con el botón de la barra superior; la elección se recuerda.
8. **Sin caché en el navegador:** el servidor obliga al navegador a cargar siempre la versión más reciente de la página.

---

## Modos de Comparación

### 1. Comparación Completa (Portales + Internos)
Valida si los leads de Ciencuadras, FincaRaíz, Metrocuadrado y la Página Web ya existen en Palomma o en Bitrix (Prospectos y Contactos). Identifica clientes nuevos y muestra métricas por portal y por estado de Palomma.

Los portales solo traen **teléfono**. Si la persona después escribió a Palomma por WhatsApp sin mostrar su número, en Palomma solo tiene @usuario o BSUID. Para no contarla como "nueva", se usa **Bitrix como puente**:

```text
teléfono del portal → prospecto/contacto de Bitrix con ese teléfono → su @usuario o BSUID → persona de Palomma sin teléfono
```

La regla es la misma del otro modo: primero teléfono; @usuario y luego BSUID solo para personas de Palomma sin teléfono. La columna **"Palomma: coincide por"** dice si se encontró por *Teléfono*, *Usuario (vía Bitrix)* o *BSUID (vía Bitrix)*, y **"Bitrix: dónde está"** dice si está en el prospecto, en el contacto o en ambos.

### 2. Solo Palomma vs Bitrix
Cruce interno entre Palomma y Bitrix (Prospectos y Contactos). La regla para validar a cada persona de Palomma es:

1. **Teléfono:** si el registro tiene teléfono, se valida **solo** por teléfono.
2. **@usuario** de WhatsApp: solo si el registro **no tiene teléfono**.
3. **BSUID** (ID de WhatsApp, `CO.1234567890123456`): última opción, cuando no hay teléfono y el @usuario no está o no coincide.

El resultado dice con qué dato coincidió ("coincide por"), además del ID del prospecto, el vendedor y el ID del contacto. También calcula cuántas personas de Palomma faltan en el CRM.

**Portal / Medio.** Cada persona trae su **Origen en Palomma** (Finca Raíz, Ciencuadras, Metro Cuadrado, Directo a WhatsApp…) y el **Portal / Medio** con el que quedó su prospecto en Bitrix. Este último sale de los campos de lista `UF_CRM_1728934499` ("Portal / Medio.*") o `UF_CRM_1727189949` ("Portal / Medio"); en el Excel de Bitrix, de la columna "Portal / Medio". El cuadro **"¿El portal llegó bien a Bitrix?"** muestra, por cada origen:
* cuántas personas hay;
* cuántas están en el CRM;
* cuántas quedaron en Bitrix con el mismo portal y cuántas con otro valor (por ejemplo, WhatsApp o sin dato).

Cada valor del cuadro filtra la tabla.

| Dato | Palomma | Bitrix Prospectos | Bitrix Contactos |
|---|---|---|---|
| Teléfono | Teléfono | Teléfono | Teléfonos y `UF_CRM_TE0` |
| @usuario | Usuario de WhatsApp | @Usuario para validar. | @Nombre de Usuario |
| BSUID | ID de WhatsApp | BSUID para validar. | BSUID (o `+CO.…` en el teléfono) |

---

## Estructura del Proyecto

```text
comparador_datos/
│
├── main.py                     # Punto de entrada: uvicorn main:app
├── requirements.txt            # Dependencias para ejecutar la app
├── requirements-dev.txt        # Dependencias para correr las pruebas
├── .env                        # Credenciales de Bitrix, Metrocuadrado y Microsoft Graph (privado, no se sube a git)
├── .env.example                # Plantilla del .env
│
├── src/
│   ├── config.py               # Rutas y constantes de negocio (estados, columnas, etc.)
│   ├── loaders.py              # Lectura de archivos subidos (Excel, CSV, HTML de Bitrix)
│   ├── orchestrator.py         # Decide el modo y ejecuta la comparación
│   ├── exports.py              # Generación del Excel que se descarga
│   │
│   ├── api/                    # Capa web
│   │   ├── app.py              # Crea la app: middleware, errores, estáticos
│   │   ├── routes.py           # Endpoints
│   │   └── dependencies.py     # Modo + archivos recibidos en cada petición
│   │
│   ├── cleaning/               # Limpieza genérica
│   │   ├── phones.py           # Normalización de teléfonos y BSUID
│   │   ├── identity.py         # Claves de cruce (teléfono, BSUID, @usuario) y búsqueda por prioridad
│   │   └── columns.py          # Búsqueda y validación de columnas
│   │
│   ├── integrations/           # Conexión con sistemas externos
│   │   ├── bitrix_client.py    # Cliente de la API REST de Bitrix24 (lotes, reintentos)
│   │   ├── bitrix_repository.py# Prospectos/Contactos como DataFrame + caché
│   │   ├── metrocuadrado_client.py     # Metrocuadrado: inicio de sesión CAS + reporte reportxls
│   │   ├── metrocuadrado_repository.py # Reporte de Metrocuadrado como DataFrame + caché
│   │   ├── sharepoint_client.py        # Página web: lista InboxCorreos por Microsoft Graph
│   │   └── sharepoint_repository.py    # Lista de SharePoint como DataFrame + caché
│   │
│   ├── sources/                # Una función por fuente de datos
│   │   ├── portals.py          # Ciencuadras, FincaRaíz, Metrocuadrado, Página Web
│   │   ├── palomma.py          # CRM Palomma
│   │   └── bitrix.py           # Bitrix Prospectos y Contactos
│   │
│   └── comparisons/            # Un archivo por modo de comparación
│       ├── full.py             # Portales vs CRMs + métricas
│       ├── palomma_bitrix.py   # Palomma vs Bitrix + métricas
│       └── common.py           # Utilidades compartidas
│
├── static/                     # Frontend (JavaScript en módulos, sin compilación)
│   ├── index.html              # Estructura: panel de carga + espacio de resultados
│   ├── styles.css              # Sistema de diseño (colores, tipografía, componentes)
│   ├── app.js                  # Punto de entrada: conecta los módulos
│   ├── js/
│   │   ├── form.js             # Panel de carga: modo, archivos, arrastrar y soltar
│   │   ├── summary.js          # Frase de resultado, barra de composición y hallazgos
│   │   ├── table.js            # Tabla: filtros, búsqueda, orden, paginación
│   │   ├── modes.js            # Resultados, colores y filtros de cada modo
│   │   ├── api.js              # Llamadas al servidor
│   │   └── dom.js              # Utilidades (formato de números, creación de elementos)
│   └── logo.png
│
├── scripts/
│   ├── validar_bitrix.py       # Validación con datos reales (ver "API de Bitrix")
│   ├── probar_metrocuadrado.py # Prueba la conexión directa con Metrocuadrado
│   └── probar_sharepoint.py    # Prueba la conexión con la lista InboxCorreos
│
└── tests/                      # Pruebas automáticas (pytest)
```

### ¿Dónde cambio...?

| Si necesitas...                                             | Edita                          |
|-------------------------------------------------------------|--------------------------------|
| Columna de teléfono de Metrocuadrado (formato **anterior**, sin encabezado) | `src/config.py` → `METRO_TEL_COL`. El formato actual (`contactos_recibidos`, con encabezado *Telefono*) se detecta solo. |
| Cambiar los estados del atajo "Pre-cita, Redirección e Inactivo" | `static/js/modes.js` → `PRESET_STATES` |
| Cambiar los estados "prioritarios" de las métricas          | `src/config.py` → `PRIORITY_STATES` |
| Agregar un nombre posible para la columna del vendedor      | `src/config.py` → `VENDOR_COLUMN_OPTIONS` |
| Cambiar cómo se limpia un teléfono                          | `src/cleaning/phones.py`       |
| Cambiar el orden o las reglas de BSUID / @usuario           | `src/cleaning/identity.py`     |
| Cambiar los campos de Bitrix de BSUID / @usuario            | `src/config.py` → `LEAD_BSUID_FIELD`, `CONTACT_BSUID_FIELD`, etc. |
| Agregar un portal nuevo                                     | `src/loaders.py` → `load_portals`, el formulario en `static/index.html` y `src/api/dependencies.py` |

---

## Ejecución Local

1. **Crear y activar un entorno virtual** (recomendado)
    ```bash
    python -m venv venv
    venv\Scripts\activate
    ```
2. **Instalar dependencias**
    ```bash
    pip install -r requirements.txt
    ```
3. **Configurar las credenciales:** copiar `.env.example` como `.env` y completar los datos de Bitrix, Metrocuadrado y Microsoft Graph (cada uno es opcional: lo que falte se sube como archivo).
4. **Levantar el servidor** (desde la raíz del proyecto)
    ```bash
    python -m uvicorn main:app --reload
    ```
5. Abrir en el navegador: 👉 `http://127.0.0.1:8000`

---

## API de Bitrix

### Configuración

1. Copia `.env.example` como `.env` en la raíz del proyecto.
2. En `BITRIX_WEBHOOK_URL` pega la URL del webhook entrante de Bitrix24 (`https://<portal>.bitrix24.es/rest/<usuario>/<token>/`).
3. Reinicia el servidor. En la pantalla aparece "API de Bitrix configurada".

El webhook necesita el permiso **CRM**. Para mostrar el **nombre del vendedor**, también necesita el permiso **Usuarios** (`user_brief`). Sin ese permiso, la columna Vendedor muestra `Usuario <ID>`.

> El token del webhook da acceso al CRM. Guárdalo solo en `.env` (ya está en `.gitignore`) y no lo pegues en el código.

### Cómo funciona

* **Archivo primero:** si se sube el archivo de Bitrix Prospectos o Contactos, se usa ese archivo. Si no, se consulta la API.
* **Qué se descarga:** los prospectos (`crm.lead.list`) que tienen teléfono, BSUID o @usuario, y los contactos (`crm.contact.list`) con teléfono. Todos los contactos con BSUID o @usuario también tienen teléfono. De cada prospecto se toma teléfono, BSUID, @usuario, fecha de creación (hora de Colombia) y responsable. De cada contacto se toma el ID, `UF_CRM_TE0`, todos sus teléfonos, BSUID y @usuario. Los IDs de los campos personalizados están en `src/config.py`.
* **Velocidad:** se usan lotes de 2.500 registros por petición. La primera descarga completa tarda unos 2 minutos (≈30.000 prospectos y ≈100.000 contactos con teléfono, octubre de 2026).
* **Caché:** los datos se guardan en memoria durante `BITRIX_CACHE_MINUTES` (30 por defecto). La vista previa y las descargas de Excel reutilizan la caché. Para forzar datos frescos, marca "Volver a consultar Bitrix" antes de "Comparar". Reiniciar el servidor también borra la caché.
* **Estado:** `GET /bitrix/status` indica si la API está configurada y cuántos registros hay en caché. El avance de cada descarga se ve en la consola de uvicorn.

### Validar la integración con datos reales

```bash
python -m scripts.validar_bitrix "C:\ruta\exportacion_palomma.xlsx"
```

El script descarga Bitrix con el mismo código de la app, ejecuta la comparación Palomma vs Bitrix y la contrasta con el `ID CRM` que Palomma guarda de cada registro (el prospecto que Palomma creó en Bitrix). Revisa:

1. Que la descarga esté completa y sin IDs repetidos.
2. Cuántos registros de Bitrix tienen teléfono, BSUID y @usuario.
3. El resultado de la app, incluido con qué dato encontró a cada persona.
4. Para cada `ID CRM`, si el prospecto existe y si coincide con Palomma, con la misma regla de la app: teléfono; si no hay teléfono, @usuario y luego BSUID.

Para validar también el modo de portales, agrega uno o varios archivos con `--portal NOMBRE=ruta` (nombres: `ciencuadras`, `fincaraiz`, `metro`, `web`):

```bash
python -m scripts.validar_bitrix "C:\ruta\palomma.xlsx" --portal metro="C:\ruta\contactos_recibidos.xlsx" --portal fincaraiz="C:\ruta\fincaraiz.xlsx"
```

La sección 6 del reporte muestra cuántos leads de cada portal están en Palomma, en Bitrix o solo en el portal, y cuántos se encontraron en Palomma por el puente de @usuario/BSUID.

El reporte muestra **solo conteos e IDs de registro**, nunca teléfonos, BSUID, usuarios ni nombres, así que se puede compartir.

### BSUID e IDs de WhatsApp

Los clientes que escriben por WhatsApp sin mostrar su número se identifican con un BSUID tipo `CO.1234567890123456`. Bitrix a veces también lo guarda en el teléfono del contacto como `+CO.1234…`. La limpieza de teléfonos lo descarta como teléfono, porque no es un número, y la app lo usa como última opción de cruce para registros sin teléfono.

---

## Metrocuadrado sin subir el archivo (conexión directa)

Metrocuadrado no tiene API. Con `METRO_USUARIO` y `METRO_CLAVE` en el `.env`, la app hace lo mismo que la página, pero con peticiones HTTP directas y sin abrir navegador:

1. Inicia sesión en el CAS de Metrocuadrado (`/cas/login`) y guarda la cookie de sesión en memoria.
2. Pide el Excel como lo hace el botón "Descargar": `reportxls?startDate=dd-mm-aaaa&endDate=dd-mm-aaaa`. Solo acepta el archivo si sus contactos están dentro de las fechas pedidas.

En el modo **Portales**, si no subes el archivo de Metrocuadrado, la casilla dice "Se trae solo de Metrocuadrado" y aparece el periodo a consultar (por defecto, los últimos 30 días). El reporte se guarda en memoria durante `BITRIX_CACHE_MINUTES` para el mismo periodo; "Volver a consultar" lo trae de nuevo. Si subes el archivo, se usa el archivo.

Para probar la conexión sin abrir la app (muestra solo conteos):

```bash
python -m scripts.probar_metrocuadrado --dias 7
```

Si Metrocuadrado cambia la dirección o los parámetros del reporte, el error lo indica; se ajusta en `src/integrations/metrocuadrado_client.py` (`REPORT_PATH`, `REPORT_PARAMS`, `REPORT_DATE_FORMAT`).

**Ciencuadras y FincaRaíz** se siguen subiendo como archivo (Excel o CSV exportado del portal). Ciencuadras protege su API y su página contra accesos automatizados, así que la forma sostenible de traerlo solo es pedirle una integración oficial.

---

## Página web sin subir el archivo (SharePoint por Microsoft Graph)

Los contactos de la página web llegan a la lista **InboxCorreos** de SharePoint. La app la lee con **Microsoft Graph**, la API oficial de Microsoft, usando una aplicación registrada por TI en Entra ID con el permiso **Sites.Selected** y rol de **solo lectura** sobre ese sitio.

1. Pon en el `.env` los datos que entregó TI: `GRAPH_TENANT_ID`, `GRAPH_CLIENT_ID` y `GRAPH_CLIENT_SECRET` (el secreto vence; la fecha la informa TI).
2. En el modo **Portales**, si no subes el archivo de Página web, la casilla dice "Se trae de SharePoint (InboxCorreos)" y se consulta al darle **Comparar**, con el mismo periodo que Metrocuadrado.
3. Se guarda en memoria durante `BITRIX_CACHE_MINUTES` para el mismo periodo; "Volver a consultar" la trae de nuevo.

Para probar la conexión sin abrir la app (muestra los nombres de las columnas y conteos, nunca datos de clientes):

```bash
python -m scripts.probar_sharepoint --dias 7
```

Si la lista o el sitio cambian, se ajustan con `WEB_SITE_URL` y `WEB_LIST_NAME` en el `.env`.

---

## Pruebas

Las pruebas y los scripts de `scripts/` no se ejecutan cuando corre la app ni la hacen más lenta: sirven para verificar que un cambio no rompa nada y para diagnosticar las conexiones. Para producción solo se necesita `requirements.txt` (no `requirements-dev.txt`).

```bash
pip install -r requirements-dev.txt
pytest
```

Para levantar la app después de las pruebas:

```bash
python -m uvicorn main:app --reload
# luego abrir http://127.0.0.1:8000
```

Las pruebas crean archivos de ejemplo (teléfonos vacíos o con espacios, notación científica, prefijo 57, HTML de Bitrix, CSV con `;`, portales con título antes de la tabla, etc.) y verifican la limpieza, cada fuente, el script de validación, los endpoints y las tres integraciones contra servidores simulados (Bitrix24, Metrocuadrado y Microsoft Graph). Nunca llaman a los servicios reales.

---

## Endpoints

| Método y ruta | Uso |
|---|---|
| `GET /` | Página principal |
| `GET /bitrix/status` | Si la API de Bitrix está configurada y qué datos hay en caché |
| `GET /portales/status` | Qué portales se traen solos (Metrocuadrado, Página web) |
| `POST /api/comparar` | Ejecuta la comparación y devuelve el resultado completo (columnas + filas) y las métricas |
| `POST /api/exportar` | Recibe las filas que se ven en pantalla y devuelve el Excel |

La columna **Resultado** clasifica cada registro:

* **Palomma contra Bitrix:** En prospectos y contactos / Solo en contactos / Solo en prospectos / No está en el CRM. La columna **Prioritario** marca a quienes no están en el CRM y están en Pre-cita o Redirección humano.
* **Portales:** En Palomma y Bitrix / Solo en Palomma / Solo en Bitrix / En ningún CRM (no está en ninguno, ni siquiera por el puente de @usuario/BSUID).
