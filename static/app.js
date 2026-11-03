// =====================================================
// Radar de Leads: punto de entrada del frontend
//   js/form.js     panel de carga (modo y archivos)
//   js/summary.js  frase de resultado, barra y hallazgos
//   js/table.js    tabla con filtros, orden y paginación
//   js/api.js      llamadas al servidor
//   js/theme.js    tema claro / oscuro
// =====================================================

import { bitrixStatus, compare, exportExcel, portalsStatus } from "./js/api.js";
import { h, num, today } from "./js/dom.js";
import { UploadForm } from "./js/form.js";
import { MODES } from "./js/modes.js";
import { highlightResult, renderSummary } from "./js/summary.js";
import { ResultsTable } from "./js/table.js";
import { initThemeToggle } from "./js/theme.js";

const views = {
    empty: document.getElementById("view-empty"),
    loading: document.getElementById("view-loading"),
    results: document.getElementById("view-results"),
};
const refreshBitrix = document.getElementById("actualizar_bitrix");
const compareButton = document.getElementById("btn-compare");

const form = new UploadForm();
const table = new ResultsTable((filters) => highlightResult(filters.priority ? null : filters.result));
let lastResult = null;
let bitrixCache = null;

// =========================
// VISTAS Y AVISOS
// =========================
function show(view) {
    for (const [name, element] of Object.entries(views)) element.hidden = name !== view;
}

function toast(message, tone = "miss") {
    const close = h("button", { type: "button", "aria-label": "Cerrar aviso" }, "×");
    const item = h("div", { class: "toast", "data-tone": tone }, h("span", {}, message), close);
    close.addEventListener("click", () => item.remove());
    document.getElementById("toasts").append(item);
    setTimeout(() => item.remove(), tone === "miss" ? 12000 : 5000);
}

// =========================
// ESTADO DE BITRIX
// =========================
async function loadBitrixStatus() {
    const pill = document.getElementById("bitrix-pill");
    const pillText = document.getElementById("bitrix-pill-text");
    const box = document.getElementById("bitrix-box");
    const cache = document.getElementById("bitrix-cache");

    try {
        const status = await bitrixStatus();
        form.setApiConfigured(Boolean(status.configurado));
        bitrixCache = status;
        box.hidden = !status.configurado;
        const p = status.prospectos;
        const c = status.contactos;
        pill.dataset.state = status.configurado ? "ok" : "off";
        pillText.textContent = !status.configurado ? "Bitrix sin API: sube los archivos"
            : p || c ? `Bitrix por API, datos de las ${(p || c).actualizado.slice(11)}`
                : "Bitrix por API";

        if (status.configurado) {
            cache.textContent = p || c
                ? `Datos de Bitrix guardados a las ${(p || c).actualizado.slice(11)}: ${num(p?.filas ?? 0)} prospectos y ${num(c?.filas ?? 0)} contactos. Se reutilizan durante ${status.cache_minutos} minutos.`
                : "Bitrix todavía no se ha consultado. La primera comparación lo descarga.";
        }
    } catch {
        form.setApiConfigured(false);
        pill.dataset.state = "off";
        pillText.textContent = "No se pudo comprobar Bitrix";
    }
}

async function loadPortalsStatus() {
    try {
        form.setPortalApis(await portalsStatus());
    } catch {
        form.setPortalApis({});
    }
}

// =========================
// COMPARAR
// =========================
function startLoading() {
    const usesApi = form.usesBitrixApi();
    const cold = usesApi && (refreshBitrix.checked || !bitrixCache?.prospectos);
    const title = document.getElementById("loading-title");
    const text = document.getElementById("loading-text");
    const started = Date.now();

    title.textContent = cold ? "Descargando datos de Bitrix…" : "Comparando…";
    const update = () => {
        const seconds = Math.round((Date.now() - started) / 1000);
        const elapsed = `${Math.floor(seconds / 60)}:${String(seconds % 60).padStart(2, "0")}`;
        text.textContent = cold
            ? `Se traen todos los prospectos y contactos; suele tardar entre 1 y 2 minutos. Tiempo: ${elapsed}`
            : `Tiempo: ${elapsed}`;
    };
    update();
    const timer = setInterval(update, 1000);
    show("loading");
    compareButton.disabled = true;
    return () => {
        clearInterval(timer);
        compareButton.disabled = false;
    };
}

async function handleCompare(event) {
    event.preventDefault();
    const missing = form.missingFiles();
    if (missing.length) {
        toast(`Falta cargar: ${missing.join(", ")}.`);
        return;
    }

    const stop = startLoading();
    try {
        lastResult = await compare(form.formData(refreshBitrix.checked));
        document.getElementById("toasts").replaceChildren();   // los avisos anteriores ya no aplican
        renderSummary(lastResult, { filter: applyFilter });
        table.load(lastResult);
        show("results");
        refreshBitrix.checked = false;
    } catch (error) {
        show(lastResult ? "results" : "empty");
        toast(error.message);
    } finally {
        stop();
        loadBitrixStatus();
    }
}

/** Aplica filtros desde el resumen y lleva la vista a la tabla. */
function applyFilter(patch) {
    table.setFilters({ states: new Set(), selects: {}, ...patch });
    document.querySelector(".table-area").scrollIntoView({ behavior: "smooth", block: "start" });
}

// =========================
// DESCARGAS
// =========================
async function download(rows, label) {
    if (!rows.length) return toast("No hay filas para descargar con estos filtros.", "warn");
    const prefix = MODES[lastResult.modo].exportPrefix;
    try {
        const file = await exportExcel(`${prefix}_${label}_${today()}`, lastResult.columnas, rows);
        toast(`Descargado ${file} (${num(rows.length)} filas).`, "ok");
    } catch (error) {
        toast(error.message);
    }
}

document.getElementById("btn-export-view").addEventListener("click", () => download(table.visibleRows(), table.describeFilters()));
document.getElementById("btn-export-all").addEventListener("click", () => download(lastResult.filas, "Todo"));

// =========================
// INICIO
// =========================
form.form.addEventListener("submit", handleCompare);
form.onModeChange = () => {
    // Un resultado de otro modo ya no corresponde a lo que se va a cargar
    lastResult = null;
    show("empty");
};
initThemeToggle();
loadBitrixStatus();
loadPortalsStatus();
