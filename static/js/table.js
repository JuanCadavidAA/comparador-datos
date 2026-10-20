// Tabla de resultados con filtros, búsqueda, orden y paginación (todo en el navegador).

import { countBy, h, normalize, num } from "./dom.js";
import { EMPTY, MODES, PRESET_STATES, stateTone, toneOf } from "./modes.js";

const PAGE_SIZE = 50;
const STATE_COLUMN = "Estado Palomma";
const NO_STATE = "Sin estado";
const NOT_IN_PALOMMA = "No está en Palomma";
const PALOMMA_MATCH_COLUMN = "Palomma: coincide por";

const emptyFilters = () => ({ result: null, priority: false, states: new Set(), selects: {}, search: "" });

export class ResultsTable {
    constructor(onChange) {
        this.onChange = onChange;   // avisa al resumen qué filtro está activo
        this.el = {
            chips: document.getElementById("chips"),
            search: document.getElementById("search"),
            stateDropdown: document.getElementById("filter-estado"),
            stateOptions: document.getElementById("estado-options"),
            stateCount: document.getElementById("estado-count"),
            presetStates: document.getElementById("preset-estados"),
            selects: document.getElementById("selects"),
            clear: document.getElementById("btn-clear"),
            clearEmpty: document.getElementById("btn-clear-empty"),
            count: document.getElementById("table-count"),
            grid: document.getElementById("grid"),
            empty: document.getElementById("table-empty"),
            pager: document.getElementById("pager"),
        };
        this.bindEvents();
    }

    // =========================
    // DATOS
    // =========================
    load({ modo, columnas, filas }) {
        this.mode = modo;
        this.config = MODES[modo];
        this.columns = columnas;
        this.rows = filas;
        this.col = Object.fromEntries(columnas.map((name, i) => [name, i]));
        this.searchIndex = filas.map((row) => normalize(row.join(" ")));
        // Resultados presentes en los datos (para no mostrar filtros vacíos)
        this.totals = new Set(filas.map((row) => this.value(row, "Resultado")));
        if (filas.some((row) => this.value(row, "Prioritario") === "Sí")) this.totals.add("__priority__");
        this.filters = emptyFilters();
        this.sort = { index: null, dir: 1 };
        this.page = 1;
        this.el.search.value = "";
        this.buildStateOptions();
        this.buildSelects();
        this.render();
    }

    value(row, column) {
        const index = this.col[column];
        return index === undefined ? null : row[index];
    }

    stateOf(row) {
        // Modo portales: si el lead no está en Palomma no tiene estado, y no es lo mismo que "Sin estado"
        if (PALOMMA_MATCH_COLUMN in this.col && !this.value(row, PALOMMA_MATCH_COLUMN)) return NOT_IN_PALOMMA;
        const state = this.value(row, STATE_COLUMN);
        return state === null || String(state).trim() === "" ? NO_STATE : String(state);
    }

    // =========================
    // FILTROS
    // =========================
    setFilters(patch) {
        Object.assign(this.filters, patch);
        this.page = 1;
        this.render();
    }

    clearFilters() {
        this.filters = emptyFilters();
        this.el.search.value = "";
        this.page = 1;
        this.render();
    }

    hasFilters() {
        const f = this.filters;
        return Boolean(f.result || f.priority || f.states.size || f.search || Object.values(f.selects).some(Boolean));
    }

    /** Filas que cumplen todos los filtros; `skip` permite ignorar uno (para contar opciones). */
    matches(index, skip = null) {
        const row = this.rows[index];
        const f = this.filters;

        if (skip !== "result" && f.result && this.value(row, "Resultado") !== f.result) return false;
        if (skip !== "result" && f.priority && this.value(row, "Prioritario") !== "Sí") return false;
        if (skip !== "states" && f.states.size && !f.states.has(normalize(this.stateOf(row)))) return false;
        for (const select of this.config.selects) {
            const wanted = f.selects[select.id];
            if (!wanted || skip === select.id) continue;
            const values = select.columns.map((c) => this.value(row, c));
            const ok = wanted === EMPTY ? values.every((v) => v === null || v === "") : values.includes(wanted);
            if (!ok) return false;
        }

        if (f.search) {
            const query = normalize(f.search);
            const digits = /^[\d\s+()\-.]+$/.test(query) ? query.replace(/\D/g, "") : null;
            const haystack = this.searchIndex[index];
            if (digits ? !haystack.includes(digits) : !haystack.includes(query)) return false;
        }
        return true;
    }

    filteredIndexes() {
        const indexes = [];
        for (let i = 0; i < this.rows.length; i++) if (this.matches(i)) indexes.push(i);

        if (this.sort.index !== null) {
            const { index, dir } = this.sort;
            const collator = new Intl.Collator("es", { numeric: true, sensitivity: "base" });
            indexes.sort((a, b) => {
                const x = this.rows[a][index];
                const y = this.rows[b][index];
                if (x === null || x === "") return 1;       // vacíos siempre al final
                if (y === null || y === "") return -1;
                if (typeof x === "number" && typeof y === "number") return (x - y) * dir;
                return collator.compare(String(x), String(y)) * dir;
            });
        }
        return indexes;
    }

    /** Filas visibles con los filtros actuales (para exportar). */
    visibleRows() {
        return this.filteredIndexes().map((i) => this.rows[i]);
    }

    describeFilters() {
        const f = this.filters;
        const parts = [];
        if (f.priority) parts.push("Prioritarios");
        else if (f.result) parts.push(f.result);
        for (const value of Object.values(f.selects)) if (value) parts.push(value === EMPTY ? "sin_dato" : value);
        if (f.states.size) parts.push(`${f.states.size}_estados`);
        if (f.search) parts.push("busqueda");
        return parts.join("_") || "Todo";
    }

    // =========================
    // OPCIONES DE FILTRO
    // =========================
    buildStateOptions() {
        const hasStates = STATE_COLUMN in this.col;
        this.el.stateDropdown.hidden = !hasStates;
        this.el.stateDropdown.open = false;
        this.el.stateOptions.replaceChildren();
        if (!hasStates) return;

        // El orden es fijo (por total); los números se recalculan con los demás filtros en updateFacets()
        const counts = countBy(this.rows, (row) => this.stateOf(row));
        const states = [...counts.entries()].sort((a, b) => b[1] - a[1]);
        this.stateCounters = new Map();
        for (const [state] of states) {
            const key = normalize(state);
            const counter = h("span", { class: "n" });
            this.stateCounters.set(key, counter);
            this.el.stateOptions.append(h("label", {},
                h("input", {
                    type: "checkbox", value: key,
                    onchange: (event) => {
                        const next = new Set(this.filters.states);
                        event.target.checked ? next.add(key) : next.delete(key);
                        this.setFilters({ states: next });
                    },
                }),
                h("span", { class: "state-name" }, h("span", { class: "swatch", "data-tone": stateTone(key) }), state),
                counter,
            ));
        }
    }

    /** Crea los filtros de lista del modo (solo los que tienen datos en este resultado). */
    buildSelects() {
        this.activeSelects = [];
        const controls = [];

        for (const select of this.config.selects) {
            if (!select.columns.some((c) => c in this.col)) continue;
            const counts = new Map();
            let empty = 0;
            for (const row of this.rows) {
                const values = select.columns.map((c) => this.value(row, c)).filter((v) => v !== null && v !== "");
                if (!values.length) empty++;
                for (const v of new Set(values)) counts.set(v, (counts.get(v) || 0) + 1);
            }
            if (!counts.size) continue;

            const options = (select.options || [...counts.keys()].sort((a, b) => counts.get(b) - counts.get(a)))
                .filter((v) => counts.has(v));
            if (select.emptyLabel && empty) options.push(EMPTY);
            const label = (v) => (v === EMPTY ? select.emptyLabel : select.optionLabel(v));
            const element = h("select", {
                "aria-label": select.label,
                onchange: (event) => this.setFilters({ selects: { ...this.filters.selects, [select.id]: event.target.value } }),
            },
                h("option", { value: "" }, select.all),
                ...options.map((v) => h("option", { value: v }, label(v))));

            this.activeSelects.push({ id: select.id, config: select, element, label });
            controls.push(h("label", { class: "select" }, h("span", { class: "sr-only" }, select.label), element));
        }
        this.el.selects.replaceChildren(...controls);
    }

    // =========================
    // EVENTOS
    // =========================
    bindEvents() {
        let timer;
        this.el.search.addEventListener("input", () => {
            clearTimeout(timer);
            timer = setTimeout(() => this.setFilters({ search: this.el.search.value.trim() }), 150);
        });
        this.el.clear.addEventListener("click", () => this.clearFilters());
        this.el.clearEmpty.addEventListener("click", () => this.clearFilters());

        this.el.presetStates.addEventListener("click", () => {
            const available = new Set(this.rows.map((row) => normalize(this.stateOf(row))));
            const preset = new Set(PRESET_STATES.filter((s) => available.has(s)));
            this.setFilters({ states: preset });
        });

        // Cerrar el desplegable de estados al hacer clic fuera
        document.addEventListener("click", (event) => {
            if (!this.el.stateDropdown.contains(event.target)) this.el.stateDropdown.open = false;
        });
    }

    // =========================
    // RENDER
    // =========================
    render() {
        const indexes = this.filteredIndexes();
        this.renderChips();
        this.updateFacets();
        this.syncFilterControls();
        this.renderCount(indexes.length);
        this.renderTable(indexes);
        this.renderPager(indexes.length);
        this.el.clear.hidden = !this.hasFilters();
        this.onChange?.(this.filters);
    }

    renderChips() {
        // Los conteos respetan los demás filtros (búsqueda, estado, etc.)
        const base = [];
        for (let i = 0; i < this.rows.length; i++) if (this.matches(i, "result")) base.push(this.rows[i]);
        const counts = countBy(base, (row) => this.value(row, "Resultado"));
        const priorityCount = base.filter((row) => this.value(row, "Prioritario") === "Sí").length;
        const f = this.filters;

        const chip = (label, count, active, onclick, extra = {}) => h("button", {
            type: "button", class: `chip ${extra.class || ""}`, "aria-pressed": String(active), onclick,
        }, extra.tone ? h("span", { class: "swatch", "data-tone": extra.tone }) : null, label,
            h("span", { class: "chip-count" }, num(count)));

        const chips = [chip("Todos", base.length, !f.result && !f.priority,
            () => this.setFilters({ result: null, priority: false }))];

        for (const { value, label, tone } of this.config.results) {
            const active = f.result === value && !f.priority;
            const count = counts.get(value) || 0;
            if (!count && !active && !this.totals.has(value)) continue;   // resultados que no existen en estos datos
            chips.push(chip(label, count, active,
                () => this.setFilters({ result: value, priority: false }), { tone }));
        }
        if (this.config.hasPriority && this.totals.has("__priority__")) {
            chips.push(chip("Prioritarios sin CRM", priorityCount, f.priority,
                () => this.setFilters({ priority: !f.priority, result: null }), { class: "priority" }));
        }
        this.el.chips.replaceChildren(...chips);
    }

    /**
     * Cada filtro muestra cuántas filas quedarían al elegir esa opción, respetando los DEMÁS
     * filtros activos (resultado, portal, búsqueda…). Así "Nuevo 8" con FincaRaíz da 8 filas.
     */
    updateFacets() {
        if (this.stateCounters?.size) {
            const counts = new Map();
            for (let i = 0; i < this.rows.length; i++) {
                if (!this.matches(i, "states")) continue;
                const key = normalize(this.stateOf(this.rows[i]));
                counts.set(key, (counts.get(key) || 0) + 1);
            }
            for (const [key, counter] of this.stateCounters) {
                const count = counts.get(key) || 0;
                counter.textContent = num(count);
                counter.parentElement.classList.toggle("is-zero", count === 0 && !this.filters.states.has(key));
            }
        }

        for (const { id, config, element, label } of this.activeSelects) {
            const counts = new Map();
            for (let i = 0; i < this.rows.length; i++) {
                if (!this.matches(i, id)) continue;
                const values = config.columns.map((c) => this.value(this.rows[i], c)).filter((v) => v !== null && v !== "");
                if (!values.length) counts.set(EMPTY, (counts.get(EMPTY) || 0) + 1);
                for (const v of new Set(values)) counts.set(v, (counts.get(v) || 0) + 1);
            }
            for (const option of element.options) {
                if (!option.value) continue;
                const count = counts.get(option.value) || 0;
                option.textContent = `${label(option.value)} (${num(count)})`;
                option.classList.toggle("is-zero", count === 0);
            }
        }
    }

    syncFilterControls() {
        const { states } = this.filters;
        for (const input of this.el.stateOptions.querySelectorAll("input")) input.checked = states.has(input.value);
        this.el.stateCount.hidden = states.size === 0;
        this.el.stateCount.textContent = states.size;
        for (const { id, element } of this.activeSelects) element.value = this.filters.selects[id] || "";
    }

    renderCount(total) {
        const [one, many] = this.config.unit;
        const from = total ? (this.page - 1) * PAGE_SIZE + 1 : 0;
        const to = Math.min(this.page * PAGE_SIZE, total);
        const range = total > PAGE_SIZE ? `Mostrando ${num(from)}–${num(to)} de ` : "";
        const scope = this.hasFilters() ? ` con estos filtros, de ${num(this.rows.length)} en total` : "";
        this.el.count.textContent = total ? `${range}${num(total)} ${total === 1 ? one : many}${scope}` : "";
    }

    renderTable(indexes) {
        const visible = indexes.slice((this.page - 1) * PAGE_SIZE, this.page * PAGE_SIZE);
        this.el.empty.hidden = indexes.length > 0;
        this.el.grid.hidden = indexes.length === 0;

        const head = h("thead", {}, h("tr", {}, this.columns.map((name, index) => {
            const sorted = this.sort.index === index;
            return h("th", {
                scope: "col",
                "aria-sort": sorted ? (this.sort.dir === 1 ? "ascending" : "descending") : "none",
            }, h("button", {
                type: "button",
                onclick: () => {
                    this.sort = sorted && this.sort.dir === 1 ? { index, dir: -1 }
                        : sorted ? { index: null, dir: 1 } : { index, dir: 1 };
                    this.render();
                },
            }, name, h("span", { class: "sort-icon", "aria-hidden": "true" })));
        })));

        const body = h("tbody", {}, visible.map((i) => {
            const row = this.rows[i];
            const priority = this.value(row, "Prioritario") === "Sí";
            return h("tr", { class: priority ? "is-priority" : null },
                row.map((value, c) => h("td", { title: value ?? "" }, this.cell(this.columns[c], value))));
        }));

        this.el.grid.replaceChildren(head, body);
    }

    cell(column, value) {
        if (value === null || value === undefined || value === "") return h("span", { class: "muted" }, "—");
        if (column === "Resultado") {
            const tone = toneOf(this.mode, value);
            return h("span", { class: "tag", "data-tone": tone }, h("span", { class: "swatch", "data-tone": tone }), value);
        }
        if (column === STATE_COLUMN) {
            const tone = stateTone(normalize(String(value)));
            return h("span", { class: "tag tag-state", "data-tone": tone }, h("span", { class: "swatch", "data-tone": tone }), String(value));
        }
        if (column === "Prioritario") return value === "Sí" ? h("span", { class: "tag tag-priority" }, "Prioritario") : "";
        if (column.endsWith("coincide por")) return h("span", { class: "tag tag-key" }, value === "Usuario" ? "@usuario" : value);
        if (typeof value === "number") return column.startsWith("ID") ? String(Math.trunc(value)) : num(value);
        return String(value);
    }

    renderPager(total) {
        const pages = Math.ceil(total / PAGE_SIZE);
        this.el.pager.hidden = pages <= 1;
        if (pages <= 1) return this.el.pager.replaceChildren();

        const go = (page) => () => {
            this.page = page;
            this.render();
            this.el.grid.closest(".table-scroll").scrollTop = 0;
        };
        const button = (label, page, props = {}) => h("button", { type: "button", onclick: go(page), ...props }, label);

        // Páginas visibles: primera, última y las cercanas a la actual
        const near = new Set([1, pages, this.page - 1, this.page, this.page + 1].filter((p) => p >= 1 && p <= pages));
        const items = [button("Anterior", this.page - 1, { disabled: this.page === 1 })];
        let last = 0;
        for (const page of [...near].sort((a, b) => a - b)) {
            if (page - last > 1) items.push(h("span", { class: "gap" }, "…"));
            items.push(button(num(page), page, page === this.page ? { "aria-current": "page" } : {}));
            last = page;
        }
        items.push(button("Siguiente", this.page + 1, { disabled: this.page === pages }));
        this.el.pager.replaceChildren(...items);
    }
}
