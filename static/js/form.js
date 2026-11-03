// Panel de carga: modo de comparación, archivos (con arrastrar y soltar) y datos del formulario.

import { h } from "./dom.js";

const SOURCES = {
    ciencuadras: { name: "Ciencuadras", hint: "Excel del portal" },
    fincaraiz: { name: "FincaRaíz", hint: "Excel del portal" },
    metro: { name: "Metrocuadrado", hint: "Excel del portal" },
    web: { name: "Página web", hint: "CSV o Excel", apiText: "Se trae de SharePoint (InboxCorreos)" },
    palomma: { name: "Palomma", hint: "Excel exportado de Palomma" },
    bitrix: { name: "Bitrix prospectos", hint: "Excel exportado de Bitrix" },
    bitrix_contactos: { name: "Bitrix contactos", hint: "Excel de Bitrix (opcional)" },
};

const ICON_FILE = "M6 2h6l5 5v11a2 2 0 0 1-2 2H6a2 2 0 0 1-2-2V4a2 2 0 0 1 2-2Zm5 1.5V8h4.5L11 3.5Z";
const ICON_CHECK = "M8.2 14.6 4.1 10.5l1.4-1.4 2.7 2.7 6.3-6.3 1.4 1.4-7.7 7.7Z";
const ICON_CLOUD = "M6 16a4 4 0 0 1-.6-7.96A5.5 5.5 0 0 1 16 8.5a3.75 3.75 0 0 1-.25 7.5H6Z";

const icon = (path) => {
    const svg = document.createElementNS("http://www.w3.org/2000/svg", "svg");
    svg.setAttribute("viewBox", "0 0 20 20");
    svg.setAttribute("aria-hidden", "true");
    const p = document.createElementNS("http://www.w3.org/2000/svg", "path");
    p.setAttribute("d", path);
    svg.append(p);
    return svg;
};

export class UploadForm {
    constructor() {
        this.form = document.getElementById("form");
        this.slots = [...document.querySelectorAll(".slot")];
        this.apiConfigured = false;     // API de Bitrix
        this.portalApis = {};           // portales que se traen solos, p. ej. { metro: true }
        this.metroBox = document.getElementById("metro-box");
        this.initMetroDates();
        this.slots.forEach((slot) => this.buildSlot(slot));
        this.form.querySelectorAll('input[name="modo"]').forEach((radio) =>
            radio.addEventListener("change", () => {
                this.applyMode();
                this.onModeChange?.(this.mode);
            }));
        this.applyMode();
    }

    get mode() {
        return this.form.querySelector('input[name="modo"]:checked').value;
    }

    setApiConfigured(configured) {
        this.apiConfigured = configured;
        this.slots.forEach((slot) => this.updateSlot(slot));
    }

    setPortalApis(apis) {
        this.portalApis = apis || {};
        this.slots.forEach((slot) => this.updateSlot(slot));
    }

    /** Fechas por defecto del reporte de Metrocuadrado: últimos 30 días. */
    initMetroDates() {
        const iso = (d) => new Date(d.getTime() - d.getTimezoneOffset() * 60000).toISOString().slice(0, 10);
        const end = new Date();
        const start = new Date(end);
        start.setDate(end.getDate() - 29);
        const from = document.getElementById("metro_desde");
        const to = document.getElementById("metro_hasta");
        from.value = iso(start);
        to.value = iso(end);
        from.max = to.max = iso(end);
    }

    /** ¿La casilla se llena sola (API de Bitrix o conexión directa con el portal)? */
    usesApi(slot) {
        const input = slot.querySelector("input");   // puede no existir mientras se arman las casillas
        if (!slot.hasAttribute("data-api") || !input || input.files.length) return false;
        const source = slot.dataset.api || "bitrix";
        return source === "bitrix" ? this.apiConfigured : Boolean(this.portalApis[source]);
    }

    // =========================
    // CASILLAS DE ARCHIVO
    // =========================
    buildSlot(slot) {
        const id = slot.dataset.input;
        const { name } = SOURCES[id];
        const input = h("input", { type: "file", id, accept: ".xlsx,.xls,.csv,.txt" });
        const label = h("label", { for: id },
            h("span", { class: "slot-icon" }),
            h("span", { class: "slot-name" }, name),
            h("span", { class: "slot-state" }));
        const clear = h("button", {
            type: "button", class: "slot-clear", hidden: true, title: "Quitar archivo", "aria-label": `Quitar archivo de ${name}`,
        }, "×");

        input.addEventListener("change", () => this.updateSlot(slot));
        clear.addEventListener("click", () => {
            input.value = "";
            this.updateSlot(slot);
        });

        // Arrastrar y soltar
        label.addEventListener("dragover", (event) => {
            event.preventDefault();
            slot.classList.add("dragover");
        });
        label.addEventListener("dragleave", () => slot.classList.remove("dragover"));
        label.addEventListener("drop", (event) => {
            event.preventDefault();
            slot.classList.remove("dragover");
            if (event.dataTransfer.files.length) {
                input.files = event.dataTransfer.files;
                this.updateSlot(slot);
            }
        });

        slot.append(input, label, clear);
        this.updateSlot(slot);
    }

    updateSlot(slot) {
        const input = slot.querySelector("input");
        const file = input.files[0];
        const usesApi = this.usesApi(slot);
        const source = SOURCES[slot.dataset.input];
        const { hint, name } = source;
        const apiText = source.apiText
            || (slot.dataset.api && slot.dataset.api !== "bitrix" ? `Se trae solo de ${name}` : "Se trae de Bitrix por API");

        slot.classList.toggle("has-file", Boolean(file));
        slot.classList.toggle("uses-api", usesApi);
        slot.classList.remove("invalid");
        if (file && slot.dataset.group) {
            // Con un archivo del grupo (portales) basta: se quita la marca roja de los demás
            for (const other of this.slots) if (other.dataset.group === slot.dataset.group) other.classList.remove("invalid");
        }
        slot.querySelector(".slot-icon").replaceChildren(icon(file ? ICON_CHECK : usesApi ? ICON_CLOUD : ICON_FILE));
        slot.querySelector(".slot-state").textContent = file
            ? file.name
            : usesApi ? apiText : hint;
        slot.querySelector(".slot-clear").hidden = !file;
        this.updateMetroBox();
    }

    /** El periodo de consulta se muestra si algún portal se va a traer solo (Metrocuadrado o Página web). */
    updateMetroBox() {
        const auto = this.slots.filter((slot) => ["metro", "web"].includes(slot.dataset.input)
            && !slot.hidden && this.usesApi(slot));
        if (this.metroBox) this.metroBox.hidden = auto.length === 0;
        const webOption = document.getElementById("web-dates-option");
        if (webOption) webOption.hidden = !auto.some((slot) => slot.dataset.input === "web");
    }

    isRequired(slot) {
        return slot.hasAttribute("data-required") || (slot.dataset.input === "bitrix" && !this.apiConfigured);
    }

    applyMode() {
        for (const slot of this.slots) {
            slot.hidden = !slot.dataset.modes.split(" ").includes(this.mode);
        }
        this.updateMetroBox();
    }

    // =========================
    // VALIDAR Y ENVIAR
    // =========================
    /**
     * Devuelve los nombres de los archivos que faltan (y los marca en rojo).
     * De los portales no hace falta subirlos todos: basta con uno.
     */
    missingFiles() {
        const missing = [];
        const hasFile = (slot) => slot.querySelector("input").files.length > 0;
        const visible = this.slots.filter((slot) => !slot.hidden);

        for (const slot of visible) {
            if (this.isRequired(slot) && !hasFile(slot)) {
                slot.classList.add("invalid");
                missing.push(SOURCES[slot.dataset.input].name);
            }
        }

        const portals = visible.filter((slot) => slot.dataset.group === "portales");
        if (portals.length && !portals.some((slot) => hasFile(slot) || this.usesApi(slot))) {
            portals.forEach((slot) => slot.classList.add("invalid"));
            missing.unshift("al menos un portal");
        }
        return missing;
    }

    usesBitrixApi() {
        return this.apiConfigured && !document.getElementById("bitrix").files.length;
    }

    formData(refreshBitrix) {
        const data = new FormData();
        data.append("modo", this.mode);
        for (const slot of this.slots) {
            if (slot.hidden) continue;
            const file = slot.querySelector("input").files[0];
            if (file) data.append(slot.dataset.input, file);
        }
        if (refreshBitrix) data.append("actualizar_bitrix", "true");
        if (this.metroBox && !this.metroBox.hidden) {
            data.append("metro_desde", document.getElementById("metro_desde").value);
            data.append("metro_hasta", document.getElementById("metro_hasta").value);
            if (document.getElementById("web_por_fechas").checked) data.append("web_por_fechas", "true");
        }
        return data;
    }
}
