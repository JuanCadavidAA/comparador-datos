// Tema claro / oscuro. Por defecto sigue al sistema; si la persona elige uno con el botón, se recuerda.

const STORAGE_KEY = "tema";
const systemDark = window.matchMedia("(prefers-color-scheme: dark)");

const current = () => document.documentElement.dataset.theme || (systemDark.matches ? "dark" : "light");

function updateButton(button) {
    const next = current() === "dark" ? "claro" : "oscuro";
    button.setAttribute("aria-label", `Cambiar a modo ${next}`);
    button.title = `Cambiar a modo ${next}`;
}

export function initThemeToggle() {
    const button = document.getElementById("theme-toggle");
    if (!button) return;

    button.addEventListener("click", () => {
        const theme = current() === "dark" ? "light" : "dark";
        document.documentElement.dataset.theme = theme;
        try {
            localStorage.setItem(STORAGE_KEY, theme);
        } catch { /* sin almacenamiento: el cambio dura hasta recargar */ }
        updateButton(button);
    });

    // Si la persona no ha elegido, el tema cambia con el del sistema
    systemDark.addEventListener("change", () => updateButton(button));
    updateButton(button);
}
