const API = ""; // mismo dominio

const form = document.getElementById("form");
const tabla = document.getElementById("tabla");
const loader = document.getElementById("loader");
const status = document.getElementById("status");

function getFormData() {
    const formData = new FormData();
    const modo = document.querySelector('input[name="modo_comparacion"]:checked').value;
    
    formData.append("modo", modo);

    if (modo === "completo") {
        formData.append("ciencuadras", document.getElementById("ciencuadras").files[0]);
        formData.append("fincaraiz", document.getElementById("fincaraiz").files[0]);
        formData.append("metro", document.getElementById("metro").files[0]);
        formData.append("web", document.getElementById("web").files[0]);
    }

    formData.append("palomma", document.getElementById("palomma").files[0]);
    formData.append("bitrix", document.getElementById("bitrix").files[0]);
    if (document.getElementById("bitrix_contactos").files.length > 0) {
        formData.append("bitrix_contactos", document.getElementById("bitrix_contactos").files[0]);
    }

    return formData;
}

form.addEventListener("submit", async (e) => {
    e.preventDefault();

    loader.style.display = "block";
    tabla.innerHTML = "";
    status.textContent = "";

    try {
        const res = await fetch(API + "/process-preview", {
            method: "POST",
            body: getFormData()
        });

        const data = await res.json();

        if (!res.ok || data.success === false) {
            throw new Error(data.error || "Error procesando datos");
        }

        renderMetrics(data.metrics);
        renderTable(data.data);
        status.textContent = "Preview generado correctamente";
        status.className = "status success";

    } catch (err) {
        status.textContent = err.message;
        status.className = "status error";
    }

    loader.style.display = "none";
});

function renderMetrics(metrics) {
    const div = document.getElementById("metricas");
    div.innerHTML = ""; // Limpia el contenido

    if (metrics.total_palomma !== undefined) {
        // MODO PB
        const tpl = document.getElementById("template-metricas-pb").content.cloneNode(true);
        tpl.querySelector(".val-total-palomma").textContent = metrics.total_palomma;
        tpl.querySelector(".val-en-prospectos").textContent = metrics.en_prospectos;
        tpl.querySelector(".val-en-contactos").textContent = metrics.en_contactos;
        tpl.querySelector(".val-en-ambos").textContent = metrics.en_ambos;
        tpl.querySelector(".val-no-crm").textContent = metrics.no_crm;
        div.appendChild(tpl);
        return;
    }

    // ORIGINAL (MODO COMPLETO)
    const tplGlobal = document.getElementById("template-metricas-global").content.cloneNode(true);
    tplGlobal.querySelector(".val-total").textContent = metrics.total_externos;
    tplGlobal.querySelector(".val-palomma").textContent = metrics.coinciden_palomma;
    tplGlobal.querySelector(".val-bitrix").textContent = metrics.coinciden_bitrix;
    tplGlobal.querySelector(".val-ambos").textContent = metrics.coinciden_ambos;
    tplGlobal.querySelector(".val-solo-ext").textContent = metrics.solo_externos;
    div.appendChild(tplGlobal);

    if (metrics.desglose_origen) {
        const tplDesgloseCont = document.getElementById("template-desglose").content.cloneNode(true);
        const grid = tplDesgloseCont.querySelector(".grid-metricas");
        
        for (const [origen, data] of Object.entries(metrics.desglose_origen)) {
            const card = document.getElementById("template-card-desglose").content.cloneNode(true);
            card.querySelector(".card-title").textContent = origen;
            card.querySelector(".val-totales").textContent = data.total;
            card.querySelector(".val-palomma").textContent = data.coinciden_palomma;
            card.querySelector(".val-bitrix").textContent = data.coinciden_bitrix;
            card.querySelector(".val-solos").textContent = data.solo_externos;
            grid.appendChild(card);
        }
        div.appendChild(tplDesgloseCont);
    }

    if (metrics.estados_palomma && Object.keys(metrics.estados_palomma).length > 0) {
        const tplEstadosCont = document.getElementById("template-estados").content.cloneNode(true);
        const grid = tplEstadosCont.querySelector(".grid-metricas");

        for (const [estado, count] of Object.entries(metrics.estados_palomma)) {
            const card = document.getElementById("template-card-estado").content.cloneNode(true);
            card.querySelector(".estado-nombre").textContent = estado;
            card.querySelector(".estado-count").textContent = count;
            grid.appendChild(card);
        }
        div.appendChild(tplEstadosCont);
    }
}

function renderTable(data) {
    if (!data || data.length === 0) return;

    const headers = Object.keys(data[0]);

    const thead = document.createElement("thead");
    const trHead = document.createElement("tr");
    headers.forEach(h => {
        const th = document.createElement("th");
        th.textContent = h === "Prospecto" ? "Vendedor" : h;
        trHead.appendChild(th);
    });
    thead.appendChild(trHead);

    const tbody = document.createElement("tbody");
    data.forEach(row => {
        const tr = document.createElement("tr");
        headers.forEach(h => {
            const td = document.createElement("td");
            td.textContent = row[h] ?? "";
            tr.appendChild(td);
        });
        tbody.appendChild(tr);
    });

    tabla.innerHTML = "";
    tabla.appendChild(thead);
    tabla.appendChild(tbody);
}

async function downloadExcel() {
    cerrarModalDescargas();
    loader.style.display = "block";

    try {
        const res = await fetch(API + "/process-excel", {
            method: "POST",
            body: getFormData()
        });

        if (!res.ok) throw new Error("Error descargando archivo");

        const blob = await res.blob();
        const url = window.URL.createObjectURL(blob);

        const a = document.createElement("a");
        a.href = url;
        a.download = "resultado.xlsx";
        a.click();

    } catch (err) {
        status.textContent = err.message;
        status.className = "status error";
    }

    loader.style.display = "none";
}

async function downloadFilteredExcel() {
    cerrarModalDescargas();
    loader.style.display = "block";

    try {
        const res = await fetch(API + "/process-excel-filtered", {
            method: "POST",
            body: getFormData()
        });

        if (!res.ok) {
            const text = await res.text();
            console.error(text);
            throw new Error("Error descargando archivo");
        }

        const blob = await res.blob();
        const url = window.URL.createObjectURL(blob);

        const a = document.createElement("a");
        a.href = url;
        a.download = "resultado_filtrado.xlsx";
        a.click();

    } catch (err) {
        status.textContent = err.message;
        status.className = "status error";
    }

    loader.style.display = "none";
}

// CONTROL DE MODAL
function abrirModalDescargas() {
    document.getElementById("modalDescargas").classList.add("active");
}

function cerrarModalDescargas() {
    document.getElementById("modalDescargas").classList.remove("active");
}

// Cerrar modal al darle clic afuera
window.addEventListener("click", function(event) {
    const modal = document.getElementById("modalDescargas");
    if (event.target === modal) {
        cerrarModalDescargas();
    }
});

// CAMBIO DE MODO
function toggleModo() {
    const modo = document.querySelector('input[name="modo_comparacion"]:checked').value;
    const portalesFields = document.querySelectorAll('.portal-field');
    const contactosField = document.querySelector('.bitrix-contactos-field');
    
    portalesFields.forEach(field => {
        field.style.display = modo === "palomma_bitrix" ? "none" : "flex";
        const input = field.querySelector('input');
        if (modo === "palomma_bitrix") {
            input.removeAttribute("required");
        } else {
            input.setAttribute("required", "required");
        }
    });

    if (modo === "palomma_bitrix") {
        if(contactosField) contactosField.style.display = "flex";
    } else {
        if(contactosField) {
            contactosField.style.display = "none";
            document.getElementById("bitrix_contactos").value = "";
        }
    }

    // Limpiar resultados anteriores para evitar confusión
    document.getElementById("tabla").innerHTML = "";
    document.getElementById("metricas").innerHTML = "";
    document.getElementById("status").textContent = "";
    document.getElementById("status").className = "status";
}