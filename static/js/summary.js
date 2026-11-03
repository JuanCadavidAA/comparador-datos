// Resumen del resultado: una frase con la respuesta, la barra de composición y los hallazgos.
// Todo se calcula desde las filas, así los números coinciden siempre con la tabla.

import { clock, countBy, h, normalize, num, pct } from "./dom.js";
import { EMPTY, MODES, MODE_PALOMMA_BITRIX, stateTone } from "./modes.js";

/**
 * data: { modo, metrics, columnas, filas }
 * actions.filter(patch): aplica filtros en la tabla y la muestra.
 */
export function renderSummary(data, actions) {
    const summary = document.getElementById("summary");
    const insights = document.getElementById("insights");
    const ctx = context(data);

    summary.replaceChildren(
        ...headline(ctx, actions),
        meta(ctx),
        composition(ctx, actions),
    );
    insights.replaceChildren(...(ctx.mode === MODE_PALOMMA_BITRIX ? palommaInsights(ctx, actions) : fullInsights(ctx, actions)));
}

/** Marca en la barra y la leyenda el resultado que está filtrado. */
export function highlightResult(value) {
    for (const element of document.querySelectorAll("[data-result]")) {
        element.classList.toggle("active", element.dataset.result === value);
    }
}

// =========================
// CONTEXTO
// =========================
function context({ modo, metrics, columnas, filas }) {
    const col = Object.fromEntries(columnas.map((name, i) => [name, i]));
    const get = (row, name) => (col[name] === undefined ? null : row[col[name]]);
    const byResult = countBy(filas, (row) => get(row, "Resultado"));
    return {
        mode: modo,
        config: MODES[modo],
        metrics,
        rows: filas,
        get,
        total: filas.length,
        count: (value) => byResult.get(value) || 0,
        priority: filas.filter((row) => get(row, "Prioritario") === "Sí").length,
    };
}

// =========================
// FRASE PRINCIPAL
// =========================
function headline(ctx, actions) {
    const { config, total } = ctx;
    const missing = ctx.count(config.missing);
    const isPB = ctx.mode === MODE_PALOMMA_BITRIX;
    const [one, many] = config.unit;

    if (missing === 0) {
        return [
            h("h1", { class: "headline all-good" },
                isPB ? `Las ${num(total)} personas de Palomma están en el CRM.`
                    : `Los ${num(total)} leads de los portales ya están en Palomma o en Bitrix.`),
        ];
    }

    const title = h("h1", { class: "headline" },
        h("span", { class: "num" }, num(missing)),
        ` de ${num(total)} ${total === 1 ? one : many} `,
        isPB ? "de Palomma no están en el CRM." : "de los portales no están en Palomma ni en Bitrix.");

    let sub;
    if (isPB) {
        sub = ctx.priority
            ? h("p", { class: "subline" },
                `${num(ctx.priority)} ${ctx.priority === 1 ? "está" : "están"} en Pre-cita o Redirección humano y ${ctx.priority === 1 ? "espera" : "esperan"} respuesta de un asesor. `,
                h("button", { type: "button", class: "link", onclick: () => actions.filter({ priority: true, result: null }) },
                    ctx.priority === 1 ? "Ver el prioritario" : `Ver los ${num(ctx.priority)} prioritarios`))
            : h("p", { class: "subline" }, "Ninguno de los faltantes está en Pre-cita ni en Redirección humano. ",
                h("button", { type: "button", class: "link", onclick: () => actions.filter({ result: config.missing }) },
                    "Ver los faltantes"));
    } else {
        sub = h("p", { class: "subline" },
            `${num(ctx.count("En Palomma y Bitrix"))} ya están en ambos sistemas, ${num(ctx.count("Solo en Palomma"))} solo en Palomma y ${num(ctx.count("Solo en Bitrix"))} solo en Bitrix. `,
            h("button", { type: "button", class: "link", onclick: () => actions.filter({ result: config.missing }) },
                missing === 1 ? "Ver el que no está en ningún CRM" : `Ver los ${num(missing)} que no están en ningún CRM`));
    }
    return [title, sub];
}

function meta(ctx) {
    const items = [`Comparado a las ${clock()}`];
    const source = ctx.metrics.fuente_bitrix;
    // "Prospectos: API (10:30)" -> "Bitrix Prospectos por API (10:30)"; los portales se muestran tal cual
    const label = (s) => (/^(Prospectos|Contactos):/.test(s) ? `Bitrix ${s.replace(":", " por")}` : s);
    if (source) items.push(...source.split(" · ").map(label));
    const onlyWhatsapp = ctx.metrics.palomma_por_clave?.solo_whatsapp;
    if (onlyWhatsapp) items.push(`${num(onlyWhatsapp)} personas sin teléfono se validaron por @usuario o BSUID`);
    return h("ul", { class: "meta" }, items.map((text) => h("li", {}, text)));
}

// =========================
// BARRA DE COMPOSICIÓN
// =========================
function composition(ctx, actions) {
    const segments = ctx.config.results.map((r) => ({ ...r, count: ctx.count(r.value) })).filter((r) => r.count > 0);
    const select = (value) => () => actions.filter({ result: value, priority: false });

    return h("div", { class: "composition" },
        h("div", { class: "bar", role: "img", "aria-label": segments.map((s) => `${s.label}: ${num(s.count)}`).join(", ") },
            segments.map((s) => h("button", {
                type: "button", class: "bar-seg", "data-tone": s.tone, "data-result": s.value,
                style: { flexGrow: String(s.count) }, title: `${s.label}: ${num(s.count)} (${pct(s.count, ctx.total)})`,
                "aria-label": `Filtrar: ${s.label}`, onclick: select(s.value), tabindex: "-1",
            }))),
        h("ul", { class: "legend" }, segments.map((s) => h("li", {},
            h("button", { type: "button", "data-result": s.value, onclick: select(s.value) },
                h("span", { class: "swatch", "data-tone": s.tone }),
                h("span", { class: "legend-label" }, s.label),
                h("span", { class: "legend-value" }, num(s.count)),
                h("span", {}, pct(s.count, ctx.total)))))));
}

// =========================
// HALLAZGOS: PALOMMA VS BITRIX
// =========================
function palommaInsights(ctx, actions) {
    const found = ctx.total - ctx.count(ctx.config.missing);
    const byKey = ctx.metrics.coincidencias_por || {};
    const keyLabel = { Teléfono: "Teléfono", Usuario: "@usuario", BSUID: "BSUID" };

    const keys = h("section", {},
        h("h2", { class: "insight-title" }, "Cómo se encontró a cada persona"),
        h("p", { class: "insight-note" }, "Teléfono primero; sin teléfono, @usuario y luego BSUID."),
        hbars(Object.entries(byKey).map(([key, count]) => ({
            label: keyLabel[key] || key, count, total: found, tone: "ok",
            onclick: () => actions.filter({ selects: { found: key }, result: null, priority: false }),
        }))));

    const missingRows = ctx.rows.filter((row) => ctx.get(row, "Resultado") === ctx.config.missing);
    const states = [...countBy(missingRows, (row) => ctx.get(row, "Estado Palomma") || "Sin estado").entries()]
        .sort((a, b) => b[1] - a[1]).slice(0, 6);

    const byState = h("section", {},
        h("h2", { class: "insight-title" }, "Faltantes según su estado en Palomma"),
        h("p", { class: "insight-note" }, missingRows.length
            ? `Los ${num(missingRows.length)} que no están en el CRM.` : "No hay faltantes."),
        hbars(states.map(([state, count]) => ({
            label: state, count, total: missingRows.length, tone: stateTone(normalize(state)),
            onclick: () => actions.filter({ result: ctx.config.missing, priority: false, states: new Set([normalize(state)]) }),
        }))));

    const attribution = portalAttribution(ctx, actions);
    return attribution ? [keys, byState, attribution] : [keys, byState];
}

/**
 * ¿El portal llegó bien a Bitrix? Por cada origen de Palomma: cuántos están en el CRM y si su
 * prospecto en Bitrix quedó con el mismo "Portal / Medio" (o, por ejemplo, como WhatsApp).
 */
function portalAttribution(ctx, actions) {
    const items = ctx.metrics.atribucion_portal || [];
    if (!items.length) return null;

    const rows = items.map((item) => h("tr", {},
        h("td", {}, h("button", {
            type: "button", class: "link",
            onclick: () => actions.filter({ selects: { origin: item.origen }, result: null, priority: false }),
        }, item.origen)),
        h("td", {}, num(item.personas)),
        h("td", {}, `${num(item.en_crm)} (${pct(item.en_crm, item.personas)})`),
        h("td", {}, item.con_prospecto
            ? h("span", { class: "same-portal", "data-tone": item.mismo_portal / item.con_prospecto >= 0.8 ? "ok" : "warn" },
                `${num(item.mismo_portal)} de ${num(item.con_prospecto)} (${pct(item.mismo_portal, item.con_prospecto)})`)
            : h("span", { class: "muted" }, "Sin prospecto")),
        h("td", { class: "portal-list" }, item.en_bitrix.map(([value, count], i) => [
            i ? ", " : "",
            h("button", {
                type: "button", class: "link-quiet",
                onclick: () => actions.filter({
                    selects: { origin: item.origen, portal: value === "Sin dato" ? EMPTY : value }, result: null, priority: false,
                }),
            }, `${value} ${num(count)}`),
        ]))));

    return h("section", { class: "wide" },
        h("h2", { class: "insight-title" }, "¿El portal llegó bien a Bitrix?"),
        h("p", { class: "insight-note" },
            "Origen según Palomma comparado con el \u201cPortal / Medio\u201d del prospecto en Bitrix. Haz clic en un valor para ver esas personas."),
        h("div", { class: "mini-scroll" },
            h("table", { class: "mini-table" },
                h("thead", {}, h("tr", {},
                    h("th", {}, "Origen en Palomma"), h("th", {}, "Personas"), h("th", {}, "En el CRM"),
                    h("th", {}, "Mismo portal en Bitrix"), h("th", {}, "Cómo quedó en Bitrix"))),
                h("tbody", {}, rows))));
}

// =========================
// HALLAZGOS: PORTALES
// =========================
function fullInsights(ctx, actions) {
    const results = ctx.config.results;
    const portals = [...countBy(ctx.rows, (row) => ctx.get(row, "Portal")).keys()].filter(Boolean).sort();

    const rows = portals.map((portal) => {
        const portalRows = ctx.rows.filter((row) => ctx.get(row, "Portal") === portal);
        const counts = countBy(portalRows, (row) => ctx.get(row, "Resultado"));
        const nuevos = counts.get(ctx.config.missing) || 0;
        return h("tr", {},
            h("td", {}, h("button", { type: "button", class: "link", onclick: () => actions.filter({ selects: { portal }, result: null }) }, portal)),
            h("td", {}, num(portalRows.length)),
            h("td", {}, h("div", { class: "stack", role: "img",
                "aria-label": results.map((r) => `${r.label}: ${counts.get(r.value) || 0}`).join(", ") },
                results.map((r) => h("span", { "data-tone": r.tone, style: { flexGrow: String(counts.get(r.value) || 0) } })))),
            h("td", {}, `${num(nuevos)} (${pct(nuevos, portalRows.length)})`));
    });

    const byPortal = h("section", {},
        h("h2", { class: "insight-title" }, "Por portal"),
        h("p", { class: "insight-note" }, "Leads únicos de cada portal y cuántos no están en ningún CRM."),
        h("table", { class: "mini-table" },
            h("thead", {}, h("tr", {}, h("th", {}, "Portal"), h("th", {}, "Leads"), h("th", {}, "Composición"), h("th", {}, "En ningún CRM"))),
            h("tbody", {}, rows)));

    const states = Object.entries(ctx.metrics.estados_palomma || {}).sort((a, b) => b[1] - a[1]).slice(0, 6);
    const inPalomma = states.reduce((sum, [, n]) => sum + n, 0);
    const byState = h("section", {},
        h("h2", { class: "insight-title" }, "Estado en Palomma de los que ya están"),
        h("p", { class: "insight-note" }, `${num(inPalomma)} leads de los portales ya existen en Palomma.`),
        hbars(states.map(([state, count]) => ({
            label: state, count, total: inPalomma, tone: stateTone(normalize(state)),
            onclick: () => actions.filter({ states: new Set([normalize(state)]), result: null }),
        }))));

    const found = ctx.metrics.palomma_encontrado_por || {};
    const foundTotal = Object.values(found).reduce((sum, n) => sum + n, 0);
    const bridged = (found["Usuario (vía Bitrix)"] || 0) + (found["BSUID (vía Bitrix)"] || 0);
    const byKey = h("section", {},
        h("h2", { class: "insight-title" }, "Cómo se encontró en Palomma"),
        h("p", { class: "insight-note" }, bridged
            ? `${num(bridged)} sin teléfono en Palomma se encontraron con el @usuario o BSUID de su contacto en Bitrix.`
            : "Por teléfono; si en Palomma no hay teléfono, por el @usuario o BSUID de su contacto en Bitrix."),
        hbars(Object.entries(found).filter(([, n]) => n > 0).map(([key, count]) => ({
            label: key, count, total: foundTotal, tone: "ok",
            onclick: () => actions.filter({ selects: { found: key }, result: null }),
        }))));

    return [byPortal, byState, byKey];
}

// =========================
// BARRAS HORIZONTALES
// =========================
function hbars(items) {
    const max = Math.max(1, ...items.map((i) => i.count));
    return h("ul", { class: "hbars" }, items.map((item) => h("li", {},
        h(item.onclick ? "button" : "div", { type: item.onclick ? "button" : null, class: "hbar", onclick: item.onclick, "data-tone": item.tone },
            h("span", { class: "hbar-label", title: item.label }, item.label),
            h("span", { class: "hbar-track" }, h("span", { class: "hbar-fill", style: { width: `${(item.count / max) * 100}%`, display: "block" } })),
            h("span", { class: "hbar-value" }, `${num(item.count)}`)))));
}
