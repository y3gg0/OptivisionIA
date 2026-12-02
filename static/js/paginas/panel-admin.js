/* Administración: ópticas, suspensión y monitoreo de análisis. */

import { api, aviso, escapar, fechaCorta, erroresCampo } from "../nucleo/utilidades-api.js";

const $ = (id) => document.getElementById(id);
let opticas = [];

document.addEventListener("DOMContentLoaded", async () => {
  try {
    const sesion = await api("/api/sesion");
    if (sesion.cuenta && sesion.cuenta.rol === "admin") {
      await abrirPanel();
    }
  } catch (error) {
    /* sin sesión */
  }
});

$("form-login").addEventListener("submit", async (evento) => {
  evento.preventDefault();
  const datos = new FormData(evento.target);
  try {
    const respuesta = await api("/api/login", {
      method: "POST",
      body: { correo: datos.get("correo"), clave: datos.get("clave") },
    });
    if (respuesta.cuenta.rol !== "admin") {
      aviso("Esta cuenta no es de administración.", "error");
      await api("/api/logout", { method: "POST" });
      return;
    }
    await abrirPanel();
  } catch (error) {
    $("aviso-login").hidden = false;
    $("aviso-login").textContent = error.message;
  }
});

async function abrirPanel() {
  $("vista-acceso").hidden = true;
  $("vista-panel").hidden = false;
  await Promise.all([cargarOpticas(), cargarMonitoreo()]);
}

$("btn-logout").addEventListener("click", async () => {
  await api("/api/logout", { method: "POST" }).catch(() => {});
  window.location.reload();
});

async function cargarOpticas() {
  try {
    const respuesta = await api("/api/admin/opticas");
    opticas = respuesta.opticas;
    renderOpticas();
  } catch (error) {
    aviso("No se pudieron cargar las ópticas: " + error.message, "error");
  }
}

function renderOpticas() {
  const cuerpo = $("tabla-opticas").querySelector("tbody");
  if (!opticas.length) {
    cuerpo.innerHTML = '<tr><td colspan="7" class="nota">Sin ópticas registradas.</td></tr>';
    return;
  }
  cuerpo.innerHTML = opticas.map((optica) => `
    <tr>
      <td><strong>${escapar(optica.nombre_comercial)}</strong>
        <br><small class="nota">${escapar(optica.id)} · ${escapar(optica.correo)}</small></td>
      <td>${escapar(optica.ruc)}</td>
      <td>${fechaCorta(optica.fecha_alta)}</td>
      <td>${optica.monturas}</td>
      <td>${optica.ventas}</td>
      <td><span class="estado-badge estado-badge--${optica.estado}">
        ${escapar(optica.estado)}</span></td>
      <td><button class="boton boton--mini" data-optica="${escapar(optica.id)}">
        ${optica.estado === "activa" ? "Suspender" : "Reactivar"}</button></td>
    </tr>`).join("");
}

$("tabla-opticas").addEventListener("click", async (evento) => {
  const boton = evento.target.closest("[data-optica]");
  if (!boton) return;
  const optica = opticas.find((o) => o.id === boton.dataset.optica);
  const nuevoEstado = optica.estado === "activa" ? "suspendida" : "activa";
  try {
    await api(`/api/admin/opticas/${optica.id}`, {
      method: "PATCH", body: { estado: nuevoEstado },
    });
    aviso(`Óptica ${optica.nombre_comercial} ${nuevoEstado === "activa"
      ? "reactivada (catálogo intacto)" : "suspendida (catálogo conservado)"}.`);
    await Promise.all([cargarOpticas(), cargarMonitoreo()]);
  } catch (error) {
    aviso(error.message, "error");
  }
});

$("btn-monitoreo").addEventListener("click", cargarMonitoreo);
$("filtro-monitoreo").addEventListener("change", cargarMonitoreo);

async function cargarMonitoreo() {
  const dias = $("filtro-monitoreo").value;
  try {
    const respuesta = await api(`/api/admin/monitoreo?dias=${dias}`);
    renderMonitoreo(respuesta.monitoreo);
  } catch (error) {
    aviso("No se pudo cargar el monitoreo: " + error.message, "error");
  }
}

function renderMonitoreo(filas) {
  const totalAnalisis = filas.reduce((suma, f) => suma + f.analisis_totales, 0);
  const totalFallos = filas.reduce((suma, f) => suma + f.fallidos, 0);
  const porcentaje = totalAnalisis
    ? Math.round((totalFallos * 1000) / totalAnalisis) / 10 : 0;
  $("tarjetas-monitoreo").innerHTML = `
    <div class="tarjeta-metrica"><span>Análisis del periodo</span><strong>${totalAnalisis}</strong></div>
    <div class="tarjeta-metrica"><span>Fallidos</span><strong>${totalFallos}</strong></div>
    <div class="tarjeta-metrica ${porcentaje > 15 ? "tarjeta-metrica--acento" : ""}">
      <span>% fallido</span><strong>${porcentaje} %</strong></div>
    <div class="tarjeta-metrica"><span>Alerta &gt; 15 %</span>
      <strong>${porcentaje > 15 ? "activa" : "sin alerta"}</strong></div>`;

  const cuerpo = $("tabla-monitoreo").querySelector("tbody");
  if (!filas.length) {
    cuerpo.innerHTML = '<tr><td colspan="6" class="nota">Sin datos de monitoreo.</td></tr>';
  } else {
    cuerpo.innerHTML = filas.map((fila) => `
      <tr>
        <td>${escapar(fila.nombre)}</td>
        <td>${fila.analisis_totales}</td>
        <td>${fila.fallidos}</td>
        <td>${fila.porcentaje_fallido} %</td>
        <td>${fila.motivo_frecuente ? escapar(fila.motivo_frecuente) : '<span class="nota">—</span>'}</td>
        <td>${fila.alerta
          ? '<span class="pildora pildora--error">revisar</span>'
          : '<span class="pildora pildora--ok">normal</span>'}</td>
      </tr>`).join("");
  }

  const motivos = {};
  filas.forEach((fila) => {
    Object.entries(fila.motivos || {}).forEach(([motivo, cantidad]) => {
      motivos[motivo] = (motivos[motivo] || 0) + cantidad;
    });
  });
  const lista = $("lista-incidencias");
  const entradas = Object.entries(motivos).sort((a, b) => b[1] - a[1]);
  lista.innerHTML = entradas.length
    ? entradas.map(([motivo, cantidad]) =>
      `<li><span>${escapar(motivo)}</span><span>${cantidad}</span></li>`).join("")
    : '<li class="nota">Sin fallos registrados en el periodo.</li>';
}

$("btn-reset").addEventListener("click", async () => {
  const confirmado = window.confirm(
    "Esto restaura data/estado.json desde la semilla y borra los cambios locales. ¿Continuar?"
  );
  if (!confirmado) return;
  try {
    await api("/api/admin/reset", { method: "POST", body: { confirmar: true } });
    aviso("Datos de demo restaurados.");
    await Promise.all([cargarOpticas(), cargarMonitoreo()]);
  } catch (error) {
    aviso(erroresCampo(error) || error.message, "error");
  }
});
