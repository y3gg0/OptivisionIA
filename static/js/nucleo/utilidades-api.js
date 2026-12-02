/* Utilidades compartidas: fetch JSON, avisos y formato de soles. */

export async function api(ruta, opciones = {}) {
  const config = Object.assign({ headers: {} }, opciones);
  if (config.body && !(config.body instanceof FormData)) {
    config.headers["Content-Type"] = "application/json";
    config.body = JSON.stringify(config.body);
  }
  const respuesta = await fetch(ruta, config);
  let datos = null;
  const tipo = respuesta.headers.get("content-type") || "";
  if (tipo.includes("application/json")) {
    datos = await respuesta.json().catch(() => null);
  }
  if (!respuesta.ok) {
    const error = new Error((datos && datos.error) || `Error ${respuesta.status}`);
    error.status = respuesta.status;
    error.campos = (datos && datos.campos) || null;
    error.datos = datos;
    throw error;
  }
  return datos;
}

export function soles(centimos) {
  if (centimos === null || centimos === undefined) return "sin costo";
  return "S/ " + (Number(centimos) / 100).toFixed(2);
}

export function escapar(texto) {
  return String(texto ?? "")
    .replaceAll("&", "&amp;")
    .replaceAll("<", "&lt;")
    .replaceAll(">", "&gt;")
    .replaceAll('"', "&quot;")
    .replaceAll("'", "&#39;");
}

export function aviso(mensaje, tipo = "ok") {
  const contenedor = document.getElementById("avisos");
  if (!contenedor) return;
  const nodo = document.createElement("div");
  nodo.className = "toast" + (tipo === "error" ? " toast--error" : "");
  nodo.textContent = mensaje;
  contenedor.appendChild(nodo);
  setTimeout(() => nodo.remove(), 5200);
}

export function erroresCampo(error) {
  if (!error.campos) return "";
  return Object.entries(error.campos)
    .map(([campo, valor]) => `${campo}: ${valor}`)
    .join(" · ");
}

export function monedaACentimos(valor) {
  if (valor === "" || valor === null || valor === undefined) return null;
  return Math.round(Number(valor) * 100);
}

export function fechaCorta(iso) {
  if (!iso) return "—";
  const fecha = new Date(iso);
  if (Number.isNaN(fecha.getTime())) return "—";
  return fecha.toLocaleDateString("es-PE", { day: "2-digit", month: "short" });
}

export function descargarBlob(blob, nombre) {
  const url = URL.createObjectURL(blob);
  const enlace = document.createElement("a");
  enlace.href = url;
  enlace.download = nombre;
  document.body.appendChild(enlace);
  enlace.click();
  enlace.remove();
  setTimeout(() => URL.revokeObjectURL(url), 4000);
}
