// Configuración de cada modo de comparación: resultados posibles, colores y filtros.
// Los valores de "value" deben coincidir con la columna "Resultado" que arma el servidor.

export const MODE_PALOMMA_BITRIX = "palomma_bitrix";
export const MODE_FULL = "completo";

// Estados de Palomma del antiguo "Reporte Estados Palomma"
export const PRESET_STATES = ["pre-cita", "redireccion humano", "inactivo"];

// Valor especial de los filtros de lista para "registros sin dato"
export const EMPTY = "__vacio__";

const KEY_LABELS = { Teléfono: "Encontrado por teléfono", Usuario: "Encontrado por @usuario", BSUID: "Encontrado por BSUID" };

export const MODES = {
    [MODE_PALOMMA_BITRIX]: {
        title: "Palomma contra Bitrix",
        unit: ["persona", "personas"],
        exportPrefix: "Palomma_vs_Bitrix",
        // Orden: de mejor a peor (así se dibuja la barra)
        results: [
            { value: "En prospectos y contactos", tone: "ok", label: "En prospectos y contactos" },
            { value: "Solo en contactos", tone: "ok-soft", label: "Solo en contactos" },
            { value: "Solo en prospectos", tone: "warn", label: "Solo en prospectos" },
            { value: "No está en el CRM", tone: "miss", label: "No están en el CRM" },
        ],
        missing: "No está en el CRM",
        hasPriority: true,
        // Filtros de lista (solo se muestran si la columna existe y tiene datos)
        selects: [
            {
                id: "found", label: "Encontrado por", all: "Encontrado por: cualquier dato",
                options: ["Teléfono", "Usuario", "BSUID"], optionLabel: (v) => KEY_LABELS[v] || v,
                // Coincide si el prospecto o el contacto se encontró con ese dato
                columns: ["Prospecto: coincide por", "Contacto: coincide por"],
            },
            {
                id: "origin", label: "Origen en Palomma", all: "Origen en Palomma: todos",
                columns: ["Origen Palomma"], optionLabel: (v) => `Origen: ${v}`,
            },
            {
                id: "portal", label: "Portal / Medio en Bitrix", all: "Portal en Bitrix: todos",
                columns: ["Portal / Medio en Bitrix"], optionLabel: (v) => `En Bitrix: ${v}`,
                emptyLabel: "En Bitrix: sin dato",
            },
        ],
    },

    [MODE_FULL]: {
        title: "Portales contra Palomma y Bitrix",
        unit: ["lead", "leads"],
        exportPrefix: "Portales_vs_CRM",
        results: [
            { value: "En Palomma y Bitrix", tone: "ok", label: "En Palomma y Bitrix" },
            { value: "Solo en Palomma", tone: "ok-soft", label: "Solo en Palomma" },
            { value: "Solo en Bitrix", tone: "info", label: "Solo en Bitrix" },
            { value: "En ningún CRM", tone: "miss", label: "En ningún CRM" },
        ],
        missing: "En ningún CRM",
        hasPriority: false,
        selects: [
            { id: "portal", label: "Portal", all: "Todos los portales", columns: ["Portal"], optionLabel: (v) => v },
            {
                id: "found", label: "Encontrado en Palomma por", all: "En Palomma: cualquier forma",
                columns: ["Palomma: coincide por"], optionLabel: (v) => `En Palomma por ${v.toLowerCase().replace("usuario", "@usuario").replace("bsuid", "BSUID")}`,
            },
            {
                id: "where", label: "Dónde está en Bitrix", all: "En Bitrix: cualquier lugar",
                columns: ["Bitrix: dónde está"], optionLabel: (v) => `Bitrix: ${v.toLowerCase()}`,
            },
        ],
    },
};

// Color de cada estado de Palomma (claves normalizadas: minúsculas y sin tildes).
// Verde: el cliente avanza (pre-cita, redirección a un asesor, cita). Verde claro: respondió.
// Azul: recién llegó. Ámbar: se enfrió. Gris: cerrado, sin estado o no está en Palomma.
const STATE_TONES = {
    "cita confirmada": "ok",
    "pre-cita": "ok",
    "redireccion humano": "ok",
    "respondido": "ok-soft",
    "nuevo": "info",
    "inactivo": "warn",
};
export const stateTone = (normalizedState) => STATE_TONES[normalizedState] || "neutral";

export const toneOf = (mode, value) => MODES[mode].results.find((r) => r.value === value)?.tone || "info";
