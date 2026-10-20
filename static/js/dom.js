// Utilidades de DOM y formato (sin innerHTML: todo el texto entra como textContent)

const numberFormat = new Intl.NumberFormat("es-CO");

/** 12345 -> "12.345" */
export const num = (value) => numberFormat.format(value ?? 0);

/** (25, 200) -> "12,5 %" */
export function pct(part, total) {
    if (!total) return "0 %";
    const value = (part / total) * 100;
    return `${value.toLocaleString("es-CO", { maximumFractionDigits: value < 10 ? 1 : 0 })} %`;
}

/** Texto en minúsculas y sin tildes, para buscar y comparar. */
export const normalize = (value) =>
    String(value ?? "").normalize("NFD").replace(/[̀-ͯ]/g, "").toLowerCase().trim();

/**
 * Crea un elemento: h("button", { class: "btn", onclick: fn }, "Texto", otroNodo)
 * Las props que empiezan por "on" se registran como eventos; "dataset" y "style" aceptan objetos.
 */
export function h(tag, props = {}, ...children) {
    const element = document.createElement(tag);
    for (const [key, value] of Object.entries(props)) {
        if (value === undefined || value === null || value === false) continue;
        if (key.startsWith("on")) element.addEventListener(key.slice(2), value);
        else if (key === "dataset") Object.assign(element.dataset, value);
        else if (key === "style") Object.assign(element.style, value);
        else if (key === "class") element.className = value;
        else element.setAttribute(key, value === true ? "" : value);
    }
    for (const child of children.flat(Infinity)) {
        if (child === null || child === undefined || child === false) continue;
        element.append(child instanceof Node ? child : document.createTextNode(String(child)));
    }
    return element;
}

/** Cuenta cuántas veces aparece cada valor. */
export function countBy(items, getKey) {
    const counts = new Map();
    for (const item of items) {
        const key = getKey(item);
        counts.set(key, (counts.get(key) || 0) + 1);
    }
    return counts;
}

/** Fecha corta para nombres de archivo: 2026-10-20 */
export const today = () => new Date().toLocaleDateString("sv-SE");

/** Hora local: 14:05 */
export const clock = () => new Date().toLocaleTimeString("es-CO", { hour: "2-digit", minute: "2-digit" });
