// Configuración de cada modo de comparación: resultados posibles, colores y filtros.
// Los valores de "value" deben coincidir con la columna "Resultado" que arma el servidor.

export const MODE_PALOMMA_BITRIX = "palomma_bitrix";
export const MODE_FULL = "completo";

// Estados de Palomma del antiguo "Reporte Estados Palomma"
export const PRESET_STATES = ["pre-cita", "redireccion humano", "inactivo"];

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
        secondary: {
            label: "Encontrado por",
            all: "Encontrado por: cualquier dato",
            options: ["Teléfono", "Usuario", "BSUID"],
            optionLabel: (value) => ({ Teléfono: "Encontrado por teléfono", Usuario: "Encontrado por @usuario", BSUID: "Encontrado por BSUID" })[value] || value,
            // Coincide si el prospecto o el contacto se encontró con ese dato
            columns: ["Prospecto: coincide por", "Contacto: coincide por"],
        },
    },

    [MODE_FULL]: {
        title: "Portales contra Palomma y Bitrix",
        unit: ["lead", "leads"],
        exportPrefix: "Portales_vs_CRM",
        results: [
            { value: "En Palomma y Bitrix", tone: "ok", label: "En Palomma y Bitrix" },
            { value: "Solo en Palomma", tone: "ok-soft", label: "Solo en Palomma" },
            { value: "Solo en Bitrix", tone: "info", label: "Solo en Bitrix" },
            { value: "Nuevo", tone: "miss", label: "Nuevos (en ningún CRM)" },
        ],
        missing: "Nuevo",
        hasPriority: false,
        secondary: {
            label: "Portal",
            all: "Todos los portales",
            options: null,           // se llenan con los portales del resultado
            optionLabel: (value) => value,
            columns: ["Portal"],
        },
    },
};

export const toneOf = (mode, value) => MODES[mode].results.find((r) => r.value === value)?.tone || "info";
