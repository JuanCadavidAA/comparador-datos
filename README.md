# Comparador de Datos - Alberto Álvarez S.A. 

Este proyecto es una aplicación web empresarial diseñada internamente para Alberto Álvarez S.A. Su propósito es **cruzar, normalizar y comparar masivamente** bases de datos telefónicas de prospectos obtenidos desde múltiples portales inmobiliarios externos frente a los registros internos alojados en los CRMs de la compañía (Palomma y Bitrix24).

---

## Stack Tecnológico

El proyecto utiliza una arquitectura de tres capas construida para ser rápida y procesar grandes volúmenes de datos en memoria:

*   **Backend (API & Orquestador):** FastAPI (Python 3)
*   **Procesamiento de Datos:** Pandas, Openpyxl (Generación de Excel)
*   **Frontend (Interfaz UI):** Vanilla JavaScript, HTML5, CSS3 Nativo

---

## Características Principales

1.  **Motor de Limpieza Telefónica Colmbiana:** Limpia y formatea automáticamente la notación científica y caracteres no deseados extraídos de los Excel originales, estandarizando todo a la marcación `57...` de Colombia para asegurar un bajo margen de error en el cruce.
2.  **Detección "Melt" Dinámica para Contactos (Bitrix):** Incorpora un rastreador integral que encuentra todas las celdas disponibles para teléfonos en un mismo contacto de Bitrix (Móvil, Teléfono del trabajo, etc.), "apilándolos" dinámicamente para garantizar que no se pierda el `ID CRM`.
3.  **Filtros Inteligentes de Exportación:** Función dedicada en las descargas que depura un archivo gigante dejando específicamente contactos de interés como *"pre-cita", "redirección humano"* e *"inactivo"*.
4.  **Escudo Anti-Caché:** Middleware instalado en FastAPI que ordena a todos los navegadores la prohibición del almacenamiento caché temporal, permitiendo actualizaciones en tiempo real y código limpio en todos los equipos de la compañía.

---

## Modos de Comparación

El comparador cuenta con dos flujos críticos independientes:

### 1. Comparación Completa (Portales + Internos)
Su objetivo es validar si los *"leads"* y clientes obtenidos comercialmente a través de Ciencuadras, FincaRaíz, Metrocuadrado y la Página Web ya existían registrados dentro de los CRMs de la empresa. Permite identificar clientes totalmente nuevos, y genera métricas de desglose exactas por portal.

### 2. Solo Palomma vs Bitrix
Un cruce estricto entre el CRM de Palomma y los módulos de Bitrix Prospectos / Bitrix Contactos. Succiona identificadores (`ID CRM`, vendedores asignados) y estatus precisos para emitir cruces y métricas de solapamiento interno.

---

## Estructura del Proyecto

```text
comparador_datos/
│
├── main.py                    # Servidor web principal (Endpoints FastAPI)
├── requirements.txt           # Lista de dependencias en Python
├── README.md                  # Documentación oficial del proyecto
│
├── src/                       # Lógica de Negocio (Backend)
│   ├── orchestrator.py        # Orquestador: Gestiona los archivos y llama funciones
│   ├── pipeline.py            # El motor principal de Pandas para uniones, cruces y limpieza
│   └── cleaners.py            # Utilidades de limpieza de texto/números Regex
│
└── static/                    # Archivos Públicos (Frontend)
    ├── index.html             # Interfaz visual
    ├── app.js                 # Lógica interactiva y peticiones fetch
    ├── styles.css             # Estilos de interfaz gráfica
    └── logo.png               # Logotipo de la compañía
```

---

## Instrucciones de Ejecución (Desarrollo y Local)

Si un analista de soporte técnico, sistemas o desarrollador necesita levantar el servidor, estos son los pasos a seguir:

1.  **Instalar un Entorno Virtual (Opcional pero recomendado)**
    ```bash
    python -m venv venv
    venv\Scripts\activate
    ```
2.  **Instalar Dependencias**
    Asegúrate de instalar los requerimientos como `fastapi`, `uvicorn`, `pandas`, `openpyxl` y `python-multipart`.
    ```bash
    pip install -r requirements.txt
    ```
3.  **Ejecutar el Servidor Localmente**
    ```bash
    uvicorn main:app --reload
    ```
4.  El proyecto será visible inmediatamente abriendo un navegador web en:
    👉 `http://127.0.0.1:8000`
