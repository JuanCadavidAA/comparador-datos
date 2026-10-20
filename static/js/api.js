// Llamadas al servidor

async function request(url, options = {}) {
    let response;
    try {
        response = await fetch(url, options);
    } catch {
        throw new Error("No hay conexión con el servidor. Revisa que la aplicación siga abierta.");
    }

    if (!response.ok) {
        let message = `El servidor respondió con un error (${response.status}).`;
        try {
            const body = await response.json();
            const detail = Array.isArray(body.detail) ? body.detail.map((d) => d.msg).join("; ") : body.detail;
            message = body.error || detail || message;
        } catch { /* respuesta sin JSON */ }
        throw new Error(message);
    }
    return response;
}

/** Ejecuta la comparación y devuelve { modo, metrics, columnas, filas }. */
export async function compare(formData) {
    const response = await request("/api/comparar", { method: "POST", body: formData });
    return response.json();
}

/** Estado de la API de Bitrix: { configurado, cache_minutos, prospectos, contactos }. */
export async function bitrixStatus() {
    const response = await request("/bitrix/status");
    return response.json();
}

/** Portales que se traen solos: { metro: true/false }. */
export async function portalsStatus() {
    const response = await request("/portales/status");
    return response.json();
}

/** Descarga en Excel las filas indicadas (las que se ven en pantalla). */
export async function exportExcel(nombre, columnas, filas) {
    const response = await request("/api/exportar", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ nombre, columnas, filas }),
    });

    const disposition = response.headers.get("Content-Disposition") || "";
    const filename = /filename=([^;]+)/.exec(disposition)?.[1] || `${nombre}.xlsx`;
    const url = URL.createObjectURL(await response.blob());
    const link = Object.assign(document.createElement("a"), { href: url, download: filename });
    document.body.append(link);
    link.click();
    link.remove();
    setTimeout(() => URL.revokeObjectURL(url), 2000);
    return filename;
}
