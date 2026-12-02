/* Panel de óptica: sesión, catálogo, importación, ventas y dashboard. */

import { api, aviso, soles, escapar, erroresCampo, descargarBlob, fechaCorta } from "../nucleo/utilidades-api.js";

const $ = (id) => document.getElementById(id);
const config = JSON.parse($("datos-optica").textContent);
let cuenta = null;
let optica = null;
let monturas = [];
let metricas = null;
let sugerencias = null;
let umbral = 90;
let tipoRanking = "venta";

/* ------------------------------------------------------------------ */
/* Sesión                                                              */
/* ------------------------------------------------------------------ */

document.addEventListener("DOMContentLoaded", async () => {
  try {
    const sesion = await api("/api/sesion");
    if (sesion.cuenta && sesion.cuenta.rol === "optica") {
      cuenta = sesion.cuenta;
      await abrirPanel();
      return;
    }
  } catch (error) {
    /* sin sesión */
  }
  const parametros = new URLSearchParams(window.location.search);
  if (parametros.get("recuperar")) {
    mostrarRecuperacion(parametros.get("recuperar"));
  }
});

$("form-login").addEventListener("submit", async (evento) => {
  evento.preventDefault();
  const formulario = new FormData(evento.target);
  try {
    const respuesta = await api("/api/login-optica", {
      method: "POST",
      body: {
        correo: formulario.get("correo"),
        clave: formulario.get("clave"),
        correo_trabajador: formulario.get("correo_trabajador"),
        clave_trabajador: formulario.get("clave_trabajador"),
      },
    });
    if (respuesta.cuenta.rol !== "optica") {
      aviso("Esta cuenta es de administración; usa /admin.", "error");
      await api("/api/logout", { method: "POST" });
      return;
    }
    cuenta = respuesta.cuenta;
    await abrirPanel();
  } catch (error) {
    $("aviso-login").hidden = false;
    $("aviso-login").textContent = error.message;
  }
});

const ACCESOS_DEMO = {
  gno: {
    correo: "gno@demo.local", clave: "Demo1234",
    correo_trabajador: "trabajador.gno@demo.local", clave_trabajador: "Trabajo1234",
  },
  ecolen: {
    correo: "ecolen@demo.local", clave: "Demo1234",
    correo_trabajador: "trabajador.ecolen@demo.local", clave_trabajador: "Trabajo1234",
  },
};

document.querySelectorAll("[data-demo]").forEach((boton) => {
  boton.addEventListener("click", () => {
    const acceso = ACCESOS_DEMO[boton.dataset.demo];
    if (!acceso) return;
    const formulario = $("form-login");
    Object.entries(acceso).forEach(([campo, valor]) => {
      if (formulario.elements[campo]) formulario.elements[campo].value = valor;
    });
    $("aviso-login").hidden = true;
    aviso(`Credenciales de ${boton.textContent.trim()} cargadas.`);
  });
});

async function abrirPanel() {
  $("vista-acceso").hidden = true;
  $("vista-panel").hidden = false;
  const info = await api("/api/optica/monturas");
  optica = info.optica;
  umbral = info.umbral_dias;
  $("optica-nombre").textContent = optica.nombre_comercial;
  $("optica-etiqueta").textContent = `RUC ${optica.ruc} · estado ${optica.estado}`;
  $("enlace-cliente").href = `/cliente/${optica.id}`;
  $("filtro-umbral").value = umbral;
  await Promise.all([cargarCatalogo(), cargarDashboard(), cargarEnlace()]);
}

$("btn-logout").addEventListener("click", async () => {
  await api("/api/logout", { method: "POST" }).catch(() => {});
  window.location.reload();
});

$("btn-recuperar").addEventListener("click", async () => {
  const correo = $("form-login").correo.value.trim();
  if (!correo) {
    aviso("Escribe tu correo en el formulario y vuelve a pulsar.", "error");
    return;
  }
  try {
    const respuesta = await api("/api/recuperacion", {
      method: "POST", body: { correo },
    });
    aviso(respuesta.mensaje);
    const buzon = await api("/api/buzon");
    const caja = $("buzon-simulado");
    caja.hidden = false;
    $("buzon-lista").innerHTML = buzon.mensajes.slice().reverse()
      .map((mensaje) => `
        <div class="mensaje-buzon">
          <strong>${escapar(mensaje.asunto)}</strong>
          <span>${escapar(mensaje.cuerpo)}</span>
          ${mensaje.enlace ? `<code>${escapar(window.location.origin + mensaje.enlace)}</code>` : ""}
        </div>`)
      .join("");
  } catch (error) {
    aviso(error.message, "error");
  }
});

$("btn-registro").addEventListener("click", () => {
  if ($("form-registro")) return;
  const caja = document.querySelector(".acceso__caja");
  const formulario = document.createElement("form");
  formulario.id = "form-registro";
  formulario.className = "formulario";
  formulario.innerHTML = `
    <h2>Registrar óptica</h2>
    <label class="campo"><span>Nombre comercial</span><input name="nombre" required maxlength="120"></label>
    <label class="campo"><span>RUC (11 dígitos)</span><input name="ruc" required pattern="\\d{11}"></label>
    <label class="campo"><span>Correo</span><input name="correo" type="email" required></label>
    <label class="campo"><span>Contraseña (mínimo 8)</span><input name="clave" type="password" required minlength="8"></label>
    <div class="acciones">
      <button class="boton boton--primario" type="submit">Crear cuenta</button>
      <button class="boton boton--fantasma" type="button" id="btn-cancelar-registro">Cancelar</button>
    </div>
    <p class="aviso" id="aviso-registro" hidden></p>
    <p class="nota">La confirmación se envía al buzón simulado local; no se manda correo real.</p>
  `;
  caja.appendChild(formulario);
  $("btn-cancelar-registro").addEventListener("click", () => formulario.remove());
  formulario.addEventListener("submit", async (evento) => {
    evento.preventDefault();
    const datos = new FormData(evento.target);
    try {
      await api("/api/registro", {
        method: "POST",
        body: {
          nombre: datos.get("nombre"), ruc: datos.get("ruc"),
          correo: datos.get("correo"), clave: datos.get("clave"),
        },
      });
      aviso("Óptica registrada. Iniciando sesión…");
      const respuesta = await api("/api/login", {
        method: "POST",
        body: { correo: datos.get("correo"), clave: datos.get("clave") },
      });
      cuenta = respuesta.cuenta;
      await abrirPanel();
    } catch (error) {
      const detalle = erroresCampo(error);
      $("aviso-registro").hidden = false;
      $("aviso-registro").textContent = detalle ? `${error.message}: ${detalle}` : error.message;
    }
  });
});

function mostrarRecuperacion(token) {
  const caja = document.querySelector(".acceso__caja");
  const formulario = document.createElement("form");
  formulario.className = "formulario";
  formulario.innerHTML = `
    <h2>Nueva contraseña</h2>
    <label class="campo"><span>Contraseña (mínimo 8)</span><input name="clave" type="password" required minlength="8"></label>
    <button class="boton boton--primario" type="submit">Actualizar contraseña</button>
    <p class="aviso" id="aviso-recuperacion" hidden></p>
  `;
  caja.appendChild(formulario);
  formulario.addEventListener("submit", async (evento) => {
    evento.preventDefault();
    try {
      await api("/api/confirmacion", {
        method: "POST",
        body: { token, clave: new FormData(evento.target).get("clave") },
      });
      aviso("Contraseña actualizada. Ya puedes iniciar sesión.");
      window.history.replaceState({}, "", "/optica");
      setTimeout(() => window.location.reload(), 900);
    } catch (error) {
      $("aviso-recuperacion").hidden = false;
      $("aviso-recuperacion").textContent = error.message;
    }
  });
}

/* ------------------------------------------------------------------ */
/* Pestañas                                                            */
/* ------------------------------------------------------------------ */

$("pestanas").addEventListener("click", (evento) => {
  const boton = evento.target.closest("[data-vista]");
  if (!boton) return;
  document.querySelectorAll("#pestanas .pestana").forEach((p) => {
    p.classList.toggle("activa", p === boton);
  });
  document.querySelectorAll(".vista").forEach((vista) => {
    vista.classList.toggle("activa", vista.dataset.vista === boton.dataset.vista);
  });
  if (boton.dataset.vista === "qr") cargarEnlace();
  if (boton.dataset.vista === "inventario") renderInventario();
  if (boton.dataset.vista === "reportes") cargarReporte();
});

$("pestanas-ranking").addEventListener("click", (evento) => {
  const boton = evento.target.closest("[data-ranking]");
  if (!boton) return;
  tipoRanking = boton.dataset.ranking;
  document.querySelectorAll("#pestanas-ranking .pestana").forEach((p) => {
    p.classList.toggle("activa", p === boton);
  });
  renderRanking();
});

/* ------------------------------------------------------------------ */
/* Dashboard                                                           */
/* ------------------------------------------------------------------ */

$("btn-actualizar").addEventListener("click", cargarDashboard);

async function cargarDashboard() {
  const dias = $("filtro-periodo").value;
  umbral = Number($("filtro-umbral").value) || 90;
  const parametros = new URLSearchParams({ dias, umbral: String(umbral) });
  const desde = $("filtro-desde").value;
  const hasta = $("filtro-hasta").value;
  if (desde) parametros.set("desde", desde);
  if (hasta) parametros.set("hasta", hasta);
  try {
    const respuesta = await api(
      `/api/optica/dashboard?${parametros.toString()}`
    );
    metricas = respuesta.metricas;
    sugerencias = respuesta.sugerencias;
    renderTarjetas();
    renderBajaRotacion();
    renderRotacion();
    renderInventario();
    renderRanking();
    renderCapital();
    renderSugerencias();
    dibujarGrafico();
    actualizarEnlacesReporte();
  } catch (error) {
    aviso("No se pudo cargar el panel: " + error.message, "error");
  }
}

function actualizarEnlacesReporte() {
  const parametros = new URLSearchParams({
    dias: $("filtro-periodo").value,
    umbral: String(umbral),
  });
  const desde = $("filtro-desde").value;
  const hasta = $("filtro-hasta").value;
  if (desde) parametros.set("desde", desde);
  if (hasta) parametros.set("hasta", hasta);
  const consulta = parametros.toString();
  $("btn-pdf").href = `/api/optica/reporte.pdf?${consulta}`;
  $("btn-csv").href = `/api/optica/reporte.csv?${consulta}`;
}

function renderTarjetas() {
  const t = metricas.tarjetas;
  const tarjetas = [
    ["Recomendaciones", t.recomendaciones, ""],
    ["Pruebas", t.pruebas, ""],
    ["Ventas", t.ventas, ""],
    ["Unidades en stock", t.unidades_stock, ""],
    ["Capital inmovilizado", soles(t.capital_inmovilizado), "acento"],
    ["Ingresos del periodo", soles(t.ingresos), ""],
    ["Baja rotación", metricas.baja_rotacion.length, "alerta"],
  ];
  $("tarjetas-metricas").innerHTML = tarjetas.map(([etiqueta, valor, clase]) => `
    <div class="tarjeta-metrica ${clase ? `tarjeta-metrica--${clase}` : ""}">
      <span>${escapar(etiqueta)}</span><strong>${escapar(valor)}</strong>
    </div>`).join("");
}

function renderBajaRotacion() {
  const filas = metricas.baja_rotacion;
  $("contador-baja").textContent = String(filas.length);
  const cuerpo = $("tabla-baja").querySelector("tbody");
  if (!filas.length) {
    cuerpo.innerHTML = `<tr><td colspan="4" class="nota">Ninguna montura supera ${metricas.umbral_dias} días con stock.</td></tr>`;
  } else {
    cuerpo.innerHTML = filas.map((fila) => `
      <tr>
        <td>${escapar(fila.marca)} ${escapar(fila.modelo)}</td>
        <td>${fila.dias}</td>
        <td>${fila.stock}</td>
        <td>${escapar(fila.forma)}</td>
      </tr>`).join("");
  }
  $("nota-baja").textContent =
    `Criterio estricto: más de ${metricas.umbral_dias} días desde la última venta o el alta.`;
}

function renderRotacion() {
  const canvas = $("grafico-rotacion");
  if (!canvas || !metricas) return;
  const conStock = monturas.filter((m) => Number(m.stock) > 0);
  const vendidas = new Set((metricas.ranking.venta || []).map((f) => f.montura_id));
  const bajas = new Set((metricas.baja_rotacion || []).map((f) => f.montura_id));
  const alta = conStock.filter((m) => vendidas.has(m.id)).length;
  const baja = conStock.filter((m) => bajas.has(m.id) && !vendidas.has(m.id)).length;
  const media = Math.max(0, conStock.length - alta - baja);
  const total = conStock.length;
  const datos = [
    { clave: "alta", etiqueta: "Alta", valor: alta, color: "#3F6B4E" },
    { clave: "media", etiqueta: "Media", valor: media, color: "#6B6358" },
    { clave: "baja", etiqueta: "Baja", valor: baja, color: "#9C8443" },
  ];

  const dpr = window.devicePixelRatio || 1;
  const tam = 180;
  canvas.width = Math.round(tam * dpr);
  canvas.height = Math.round(tam * dpr);
  const ctx = canvas.getContext("2d");
  ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
  ctx.clearRect(0, 0, tam, tam);
  const centro = tam / 2;
  const radio = 62;
  ctx.lineWidth = 18;
  if (!total) {
    ctx.strokeStyle = "#CFCABC";
    ctx.beginPath();
    ctx.arc(centro, centro, radio, 0, Math.PI * 2);
    ctx.stroke();
  } else {
    let inicio = -Math.PI / 2;
    datos.forEach((dato) => {
      if (!dato.valor) return;
      const arco = (dato.valor / total) * Math.PI * 2;
      ctx.strokeStyle = dato.color;
      ctx.beginPath();
      ctx.arc(centro, centro, radio, inicio + 0.02, inicio + arco - 0.02);
      ctx.stroke();
      inicio += arco;
    });
  }
  ctx.textAlign = "center";
  ctx.fillStyle = "#25241E";
  ctx.font = "600 22px Inter, system-ui, sans-serif";
  ctx.fillText(String(total), centro, centro + 2);
  ctx.fillStyle = "#5B5A52";
  ctx.font = "10px Inter, system-ui, sans-serif";
  ctx.fillText(total === 1 ? "montura" : "monturas", centro, centro + 18);
  canvas.setAttribute("aria-label",
    `Rotación de inventario: ${alta} alta, ${media} media y ${baja} baja de ${total} monturas con stock.`);

  $("rotacion-umbral").textContent = String(metricas.umbral_dias);
  $("leyenda-rotacion").innerHTML = datos.map((dato) => {
    const porcentaje = total ? Math.round((dato.valor / total) * 100) : 0;
    return `<li><i style="background:${dato.color}"></i><span>${dato.etiqueta}</span>
      <strong>${dato.valor} · ${porcentaje} %</strong></li>`;
  }).join("");
}

function renderRanking() {
  const filas = metricas.ranking[tipoRanking] || [];
  const cuerpo = $("tabla-ranking").querySelector("tbody");
  if (!filas.length) {
    cuerpo.innerHTML = `<tr><td colspan="4" class="nota">Sin eventos de este tipo en el periodo.</td></tr>`;
    return;
  }
  cuerpo.innerHTML = filas.map((fila, indice) => {
    const montura = monturas.find((m) => m.id === fila.montura_id);
    return `
    <tr>
      <td>${indice + 1}</td>
      <td><div class="celda-montura">
        ${montura ? `<img src="${escapar(montura.imagen)}" alt="">` : ""}
        <span>${escapar(fila.marca)} ${escapar(fila.modelo)}
          ${fila.impulsar ? '<span class="pildora">impulso</span>' : ""}</span>
      </div></td>
      <td>${fila.total}</td>
      <td>${fila.stock}</td>
    </tr>`;
  }).join("");
}

function renderCapital() {
  const capital = metricas.capital;
  $("capital-total").textContent = soles(capital.total);
  $("capital-umbral").textContent = String(metricas.umbral_dias);
  const cuerpo = $("tabla-capital").querySelector("tbody");
  if (!capital.desglose.length) {
    cuerpo.innerHTML = `<tr><td colspan="4" class="nota">Sin monturas de baja rotación con costo registrado.</td></tr>`;
  } else {
    cuerpo.innerHTML = capital.desglose.map((fila) => `
      <tr>
        <td>${escapar(fila.marca)} ${escapar(fila.modelo)}</td>
        <td>${fila.stock}</td>
        <td>${soles(fila.precio_compra)}</td>
        <td>${soles(fila.subtotal)}</td>
      </tr>`).join("");
  }
  const avisoCostos = $("aviso-costos");
  avisoCostos.hidden = !capital.faltan_costos.length;
  avisoCostos.textContent = capital.aviso;
}

function renderSugerencias() {
  const reponer = $("lista-reponer");
  const evitar = $("lista-evitar");
  if (sugerencias.nota) {
    reponer.innerHTML = `<li class="nota">${escapar(sugerencias.nota)}</li>`;
    evitar.innerHTML = `<li class="nota">Sin datos suficientes.</li>`;
    return;
  }
  reponer.innerHTML = sugerencias.reponer.map((item) => `
    <li>
      <span><strong>${escapar(item.dimension)}</strong> ${escapar(item.valor)}
        <br><small class="nota">${escapar(item.regla)}</small></span>
      <span>${item.demanda}</span>
    </li>`).join("") || '<li class="nota">Sin necesidad de reposición.</li>';
  evitar.innerHTML = sugerencias.evitar.map((item) => `
    <li><span><strong>${escapar(item.marca)} ${escapar(item.modelo)}</strong>
      <br><small class="nota">${item.dias} días · stock ${item.stock}</small></span>
      <span>${escapar(item.forma)}</span></li>`).join("")
    || '<li class="nota">Ninguna montura marcada.</li>';
}

function dibujarGrafico() {
  const canvas = $("grafico-actividad");
  const anchoCss = canvas.clientWidth || 600;
  const altoCss = 220;
  const dpr = window.devicePixelRatio || 1;
  canvas.width = Math.round(anchoCss * dpr);
  canvas.height = Math.round(altoCss * dpr);
  const ctx = canvas.getContext("2d");
  ctx.scale(dpr, dpr);
  ctx.clearRect(0, 0, anchoCss, altoCss);

  const serie = metricas.serie || [];
  if (!serie.length) {
    ctx.fillStyle = "#6B6358";
    ctx.font = "13px system-ui, sans-serif";
    ctx.fillText("Sin eventos en el periodo seleccionado.", 16, 40);
    return;
  }
  const margen = { izq: 34, der: 12, arriba: 16, abajo: 28 };
  const anchoUtil = anchoCss - margen.izq - margen.der;
  const altoUtil = altoCss - margen.arriba - margen.abajo;
  const maximo = Math.max(1, ...serie.flatMap((d) => [d.recomendacion, d.prueba, d.venta]));
  const paso = anchoUtil / serie.length;
  const anchoBarra = Math.max(2, (paso * 0.7) / 3);
  const colores = ["#25241E", "#8C7A5B", "#3F6B4E"];

  ctx.strokeStyle = "rgba(37,36,30,0.10)";
  ctx.lineWidth = 1;
  for (let i = 0; i <= 4; i += 1) {
    const y = margen.arriba + (altoUtil * i) / 4;
    ctx.beginPath();
    ctx.moveTo(margen.izq, y);
    ctx.lineTo(anchoCss - margen.der, y);
    ctx.stroke();
    ctx.fillStyle = "#6B6358";
    ctx.font = "10px system-ui, sans-serif";
    ctx.fillText(String(Math.round(maximo * (1 - i / 4))), 6, y + 3);
  }

  serie.forEach((dia, indice) => {
    const baseX = margen.izq + indice * paso + paso * 0.15;
    ["recomendacion", "prueba", "venta"].forEach((clave, orden) => {
      const valor = dia[clave] || 0;
      const alto = (valor / maximo) * altoUtil;
      ctx.fillStyle = colores[orden];
      ctx.fillRect(
        baseX + orden * anchoBarra, margen.arriba + altoUtil - alto,
        anchoBarra - 1, alto
      );
    });
    if (serie.length <= 14 || indice % Math.ceil(serie.length / 8) === 0) {
      ctx.save();
      ctx.fillStyle = "#6B6358";
      ctx.font = "9px system-ui, sans-serif";
      ctx.translate(margen.izq + indice * paso + paso / 2, altoCss - 10);
      ctx.rotate(-Math.PI / 6);
      ctx.fillText(dia.fecha.slice(5), 0, 0);
      ctx.restore();
    }
  });

  const leyenda = [["Recomendaciones", colores[0]], ["Pruebas", colores[1]], ["Ventas", colores[2]]];
  leyenda.forEach(([texto, color], indice) => {
    const x = margen.izq + indice * 120;
    ctx.fillStyle = color;
    ctx.fillRect(x, 6, 8, 8);
    ctx.fillStyle = "#6B6358";
    ctx.font = "10px system-ui, sans-serif";
    ctx.fillText(texto, x + 13, 14);
  });
}

/* ------------------------------------------------------------------ */
/* Catálogo                                                            */
/* ------------------------------------------------------------------ */

async function cargarCatalogo() {
  const respuesta = await api("/api/optica/monturas");
  monturas = respuesta.monturas;
  renderCatalogo();
  renderVentas();
  renderInventario();
  if (metricas) renderRotacion();
}

/* ------------------------------------------------------------------ */
/* Inventario                                                          */
/* ------------------------------------------------------------------ */

let ordenInventario = { clave: "dias", dir: -1 };

function capitalEnStock(m) {
  if (!m.baja_rotacion || Number(m.stock) <= 0) return 0;
  return (Number(m.precio_compra) || 0) * Number(m.stock);
}

function renderInventario() {
  const tabla = $("tabla-inventario");
  if (!tabla) return;
  const clave = ordenInventario.clave;
  const orden = ordenInventario.dir;
  const valor = (m) => {
    if (clave === "montura") return `${m.marca} ${m.modelo}`;
    if (clave === "material") return `${m.material} ${m.color_nombre}`;
    if (clave === "capital") return capitalEnStock(m);
    if (clave === "dias") return Number(m.dias_sin_venta) || 0;
    if (clave === "stock") return Number(m.stock) || 0;
    return String(m[clave] || "");
  };
  const lista = [...monturas].sort((a, b) => {
    const va = valor(a);
    const vb = valor(b);
    if (typeof va === "number" && typeof vb === "number") return (va - vb) * orden;
    return String(va).localeCompare(String(vb), "es") * orden;
  });
  const cuerpo = tabla.querySelector("tbody");
  const unidades = monturas.reduce((total, m) => total + Number(m.stock || 0), 0);
  const bajas = monturas.filter((m) => m.baja_rotacion && m.stock > 0).length;
  const capital = monturas.reduce((total, m) => total + capitalEnStock(m), 0);
  $("resumen-inventario").textContent =
    `${monturas.length} monturas · ${unidades} unidades · ${bajas} con baja rotación · ${soles(capital)} de capital inmovilizado.`;
  if (!lista.length) {
    cuerpo.innerHTML = '<tr><td colspan="7" class="nota">Sin monturas en el inventario.</td></tr>';
    return;
  }
  cuerpo.innerHTML = lista.map((m) => {
    let estado = '<span class="pildora pildora--ok">Disponible</span>';
    if (Number(m.stock) <= 0) estado = '<span class="pildora pildora--alerta">Agotada</span>';
    else if (!m.activa) estado = '<span class="pildora pildora--alerta">Inactiva</span>';
    else if (m.baja_rotacion) estado = '<span class="pildora pildora--alerta">Baja rotación</span>';
    return `
      <tr>
        <td><strong>${escapar(m.marca)} ${escapar(m.modelo)}</strong>
          <br><small class="nota">${escapar(m.id)}</small></td>
        <td>${escapar(m.forma)}</td>
        <td>${escapar(m.material)}<br><small class="nota">${escapar(m.color_nombre)}</small></td>
        <td class="${Number(m.stock) === 0 ? "stock-cero" : ""}">${m.stock}</td>
        <td>${m.dias_sin_venta} días</td>
        <td>${capitalEnStock(m) ? soles(capitalEnStock(m)) : "—"}</td>
        <td>${estado}</td>
      </tr>`;
  }).join("");
  tabla.querySelectorAll("th[data-orden]").forEach((th) => {
    th.setAttribute("aria-sort", th.dataset.orden === clave
      ? (orden === 1 ? "ascending" : "descending") : "none");
  });
}

$("tabla-inventario").addEventListener("click", (evento) => {
  const th = evento.target.closest("th[data-orden]");
  if (!th) return;
  const clave = th.dataset.orden;
  const texto = ["montura", "material", "forma"].includes(clave);
  ordenInventario = {
    clave,
    dir: ordenInventario.clave === clave ? -ordenInventario.dir : (texto ? 1 : -1),
  };
  renderInventario();
});

$("btn-actualizar-inventario").addEventListener("click", async () => {
  await cargarCatalogo();
  await cargarDashboard();
  aviso("Inventario actualizado.");
});

function renderCatalogo() {
  const filtro = ($("buscador-catalogo").value || "").toLowerCase();
  const cuerpo = $("tabla-catalogo").querySelector("tbody");
  const lista = monturas.filter((m) => {
    if (!filtro) return true;
    return `${m.marca} ${m.modelo} ${m.color_nombre} ${m.forma}`
      .toLowerCase().includes(filtro);
  });
  if (!lista.length) {
    cuerpo.innerHTML = '<tr><td colspan="10" class="nota">Sin monturas que coincidan.</td></tr>';
    return;
  }
  cuerpo.innerHTML = lista.map((m) => `
    <tr>
      <td><div class="celda-montura">
        <img src="${escapar(m.imagen)}" alt="">
        <span><strong>${escapar(m.marca)} ${escapar(m.modelo)}</strong>
          <br><small class="nota">${escapar(m.id)}</small></span>
      </div></td>
      <td>${escapar(m.forma)}</td>
      <td>${escapar(m.material)}<br><small class="nota">${escapar(m.color_nombre)}</small></td>
      <td>${m.ancho_tot_mm} mm<br><small class="nota">lente ${m.ancho_lente_mm}×${m.alto_lente_mm}</small></td>
      <td>${soles(m.precio)}</td>
      <td>${m.precio_compra === null ? '<span class="nota">falta</span>' : soles(m.precio_compra)}</td>
      <td>${m.stock === 0 ? `<span class="stock-cero">0</span>` : m.stock}
        ${m.baja_rotacion ? '<br><small class="nota">baja rotación</small>' : ""}</td>
      <td>${m.activa ? '<span class="pildora pildora--ok">activa</span>'
        : '<span class="pildora pildora--alerta">inactiva</span>'}</td>
      <td><button class="boton boton--mini" data-impulsar="${escapar(m.id)}">
        ${m.impulsar ? "Sí" : "No"}</button></td>
      <td><div class="acciones-tabla">
        <button class="boton boton--mini" data-editar="${escapar(m.id)}">Editar</button>
        <button class="boton boton--mini" data-estado="${escapar(m.id)}">
          ${m.activa ? "Desactivar" : "Activar"}</button>
      </div></td>
    </tr>`).join("");
}

$("buscador-catalogo").addEventListener("input", renderCatalogo);

$("tabla-catalogo").addEventListener("click", async (evento) => {
  const editar = evento.target.closest("[data-editar]");
  const estado = evento.target.closest("[data-estado]");
  const impulsar = evento.target.closest("[data-impulsar]");
  try {
    if (editar) {
      abrirModalMontura(monturas.find((m) => m.id === editar.dataset.editar));
    } else if (estado) {
      const montura = monturas.find((m) => m.id === estado.dataset.estado);
      await api(`/api/optica/monturas/${montura.id}`, {
        method: "PATCH",
        body: { activa: !montura.activa },
      });
      aviso(`Montura ${!montura.activa ? "activada" : "desactivada"}.`);
      await cargarCatalogo();
    } else if (impulsar) {
      const montura = monturas.find((m) => m.id === impulsar.dataset.impulsar);
      await api(`/api/optica/monturas/${montura.id}`, {
        method: "PATCH", body: { impulsar: !montura.impulsar },
      });
      aviso("Impulso actualizado (solo desempata entre elegibles).");
      await cargarCatalogo();
    }
  } catch (error) {
    aviso(error.message, "error");
  }
});

const IMAGENES = [
  "a101", "b202", "c303", "d404", "e505", "f606",
  "g707", "h808", "j901", "k102", "l203", "m304", "generica",
];

function abrirModalMontura(montura) {
  const formulario = $("form-montura");
  formulario.reset();
  $("aviso-montura").hidden = true;
  $("titulo-modal-montura").textContent = montura ? "Editar montura" : "Nueva montura";
  $("select-imagen").innerHTML = IMAGENES.map((nombre) =>
    `<option value="/static/monturas/${nombre}.png">${nombre}.png</option>`).join("");
  if (montura) {
    formulario.id.value = montura.id;
    formulario.marca.value = montura.marca;
    formulario.modelo.value = montura.modelo;
    formulario.forma.value = montura.forma;
    formulario.estilo.value = montura.estilo;
    formulario.material.value = montura.material;
    formulario.color.value = montura.color_nombre;
    formulario.familia_color.value = montura.familia_color;
    formulario.formas_comp.value = (montura.formas_comp || []).join(", ");
    formulario.ancho_tot_mm.value = montura.ancho_tot_mm;
    formulario.ancho_lente_mm.value = montura.ancho_lente_mm;
    formulario.alto_lente_mm.value = montura.alto_lente_mm;
    formulario.puente_mm.value = montura.puente_mm;
    formulario.precio.value = (montura.precio / 100).toFixed(2);
    formulario.precio_compra.value = montura.precio_compra === null
      ? "" : (montura.precio_compra / 100).toFixed(2);
    formulario.stock.value = montura.stock;
    formulario.activa.checked = montura.activa;
    formulario.impulsar.checked = Boolean(montura.impulsar);
    $("select-imagen").value = montura.imagen;
  } else {
    formulario.id.value = "";
    formulario.stock.value = 1;
    formulario.activa.checked = true;
  }
      abrirModalOptica($("modal-montura"));
    formulario.marca.focus();
}

$("btn-nueva-montura").addEventListener("click", () => abrirModalMontura(null));
document.querySelectorAll("[data-cerrar-modal]").forEach((boton) => {
  boton.addEventListener("click", () => cerrarModalOptica($("modal-montura")));
});

$("form-montura").addEventListener("submit", async (evento) => {
  evento.preventDefault();
  const formulario = evento.target;
  const datos = new FormData(formulario);
  const cuerpo = {};
  for (const [clave, valor] of datos.entries()) {
    if (clave === "activa" || clave === "impulsar") continue;
    cuerpo[clave] = valor;
  }
  cuerpo.activa = formulario.activa.checked;
  cuerpo.impulsar = formulario.impulsar.checked;
  cuerpo.formas_comp = String(cuerpo.formas_comp || "")
    .split(",").map((s) => s.trim()).filter(Boolean);
  const id = formulario.id.value;
  const avisoFormulario = $("aviso-montura");
  try {
    if (id) {
      await api(`/api/optica/monturas/${id}`, { method: "PATCH", body: cuerpo });
      aviso("Montura actualizada.");
    } else {
      await api("/api/optica/monturas", { method: "POST", body: cuerpo });
      aviso("Montura creada y activa.");
    }
    cerrarModalOptica($("modal-montura"));
    await cargarCatalogo();
    await cargarDashboard();
  } catch (error) {
    avisoFormulario.hidden = false;
    const detalle = erroresCampo(error);
    avisoFormulario.textContent = detalle ? `${error.message}: ${detalle}` : error.message;
  }
});

$("input-importar").addEventListener("change", async (evento) => {
  const archivo = evento.target.files[0];
  evento.target.value = "";
  if (!archivo) return;
  const datos = new FormData();
  datos.append("archivo", archivo);
  const caja = $("reporte-importacion");
  caja.hidden = false;
  caja.innerHTML = "Importando…";
  try {
    const respuesta = await api("/api/optica/importar", { method: "POST", body: datos });
    caja.innerHTML = `
      <h4>Importación completada</h4>
      <p>${respuesta.importadas} de ${respuesta.total_filas} filas importadas.</p>
      ${respuesta.errores.length ? `<ul>${respuesta.errores.map((error) =>
        `<li>Fila ${error.fila}: ${escapar(Object.entries(error.errores)
          .map(([campo, valor]) => `${campo}: ${valor}`).join(", "))}</li>`).join("")}</ul>`
        : '<p class="nota">Sin filas rechazadas.</p>'}
    `;
    await cargarCatalogo();
    await cargarDashboard();
  } catch (error) {
    caja.innerHTML = `<p class="aviso">${escapar(error.message)}</p>`;
  }
});

/* ------------------------------------------------------------------ */
/* Ventas                                                              */
/* ------------------------------------------------------------------ */

function renderVentas() {
  const selector = $("venta-montura");
  const disponibles = monturas.filter((m) => m.stock > 0 && m.activa);
  selector.innerHTML = disponibles.length
    ? disponibles.map((m) =>
      `<option value="${escapar(m.id)}">${escapar(m.marca)} ${escapar(m.modelo)} · ${soles(m.precio)} · stock ${m.stock}</option>`).join("")
    : '<option value="">Sin monturas con stock</option>';

  const ventas = metricas?.ventas_recientes || [];
  const cuerpo = $("tabla-ventas").querySelector("tbody");
  if (!ventas.length) {
    cuerpo.innerHTML = '<tr><td colspan="3" class="nota">Sin ventas en el periodo.</td></tr>';
    return;
  }
  cuerpo.innerHTML = ventas.map((fila) => `
    <tr>
      <td>${fechaCorta(fila.fecha)}</td>
      <td>${escapar(fila.marca)} ${escapar(fila.modelo)}</td>
      <td>${soles(fila.precio_venta)}</td>
    </tr>`).join("");
}

$("form-venta").addEventListener("submit", async (evento) => {
  evento.preventDefault();
  const formulario = evento.target;
  const avisoVenta = $("aviso-venta");
  avisoVenta.hidden = true;
  try {
    const respuesta = await api("/api/optica/ventas", {
      method: "POST",
      body: {
        montura_id: formulario.montura_id.value,
        recomendacion_id: formulario.recomendacion_id.value || null,
        id: `venta-${Date.now()}-${Math.random().toString(36).slice(2, 7)}`,
      },
    });
    aviso(`Venta registrada · stock restante ${respuesta.stock_restante}.`);
    formulario.recomendacion_id.value = "";
    await cargarCatalogo();
    await cargarDashboard();
  } catch (error) {
    avisoVenta.hidden = false;
    avisoVenta.textContent = error.message;
  }
});

/* ------------------------------------------------------------------ */
/* Reportes                                                            */
/* ------------------------------------------------------------------ */

async function cargarReporte() {
  const dias = $("reporte-dias").value;
  const umbralActual = Number($("filtro-umbral").value) || umbral || 90;
  $("reporte-preview").innerHTML = '<p class="nota">Generando vista previa…</p>';
  try {
    const respuesta = await api(
      `/api/optica/dashboard?dias=${dias}&umbral=${umbralActual}`
    );
    renderReporte(respuesta.metricas);
    $("btn-reporte-pdf").href =
      `/api/optica/reporte.pdf?dias=${dias}&umbral=${umbralActual}`;
    $("btn-reporte-csv").href =
      `/api/optica/reporte.csv?dias=${dias}&umbral=${umbralActual}`;
  } catch (error) {
    $("reporte-preview").innerHTML =
      `<p class="aviso">No se pudo generar el reporte: ${escapar(error.message)}</p>`;
  }
}

function renderReporte(m) {
  const t = m.tarjetas;
  const top = (m.ranking.venta || []).slice(0, 3);
  const bajas = (m.baja_rotacion || []).slice(0, 4);
  const fecha = (iso) => (iso ? iso.slice(0, 10) : "—");
  const kpis = [
    ["Recomendaciones", t.recomendaciones],
    ["Pruebas virtuales", t.pruebas],
    ["Ventas", t.ventas],
    ["Ingresos", soles(t.ingresos)],
    ["Unidades en stock", t.unidades_stock],
    ["Capital inmovilizado", soles(t.capital_inmovilizado)],
  ];
  $("reporte-preview").innerHTML = `
    <div class="reporte-cabecera">
      <div>
        <p class="etiqueta">Vista previa</p>
        <h3>${escapar(optica?.nombre_comercial || "Óptica")}</h3>
        <p class="nota">Del ${fecha(m.periodo.desde)} al ${fecha(m.periodo.hasta)} · umbral de baja rotación ${m.umbral_dias} días.</p>
      </div>
      <span class="pildora">${m.periodo.dias} días</span>
    </div>
    <div class="reporte-kpis">
      ${kpis.map(([etiqueta, valor]) => `<div><span>${escapar(etiqueta)}</span><strong>${escapar(String(valor))}</strong></div>`).join("")}
    </div>
    <div class="rejilla rejilla--dos">
      <div>
        <h4>Más vendidas del periodo</h4>
        <ol class="reporte-lista">
          ${top.length ? top.map((fila) => `<li><span>${escapar(fila.marca)} ${escapar(fila.modelo)}</span><strong>${fila.total}</strong></li>`).join("")
            : '<li class="nota">Sin ventas registradas en el periodo.</li>'}
        </ol>
      </div>
      <div>
        <h4>Baja rotación</h4>
        <ul class="reporte-lista">
          ${bajas.length ? bajas.map((fila) => `<li><span>${escapar(fila.marca)} ${escapar(fila.modelo)}</span><strong>${fila.dias} días</strong></li>`).join("")
            : '<li class="nota">Ninguna montura supera el umbral.</li>'}
        </ul>
      </div>
    </div>
    <p class="aviso aviso--suave">Vista previa calculada con los eventos locales del periodo. El PDF y el CSV se descargan desde este equipo; no se envían datos a la nube.</p>`;
}

$("btn-reporte").addEventListener("click", cargarReporte);
$("reporte-dias").addEventListener("change", cargarReporte);

/* ------------------------------------------------------------------ */
/* QR                                                                  */
/* ------------------------------------------------------------------ */

async function cargarEnlace() {
  try {
    const respuesta = await api("/api/optica/enlace");
    $("caja-enlace").textContent = respuesta.enlace;
    $("imagen-qr").src = "/api/optica/qr?t=" + Date.now();
    $("btn-descargar-qr").href = "/api/optica/qr?descargar=1";
  } catch (error) {
    $("caja-enlace").textContent = error.message;
  }
}

$("btn-copiar-enlace").addEventListener("click", async () => {
  const texto = $("caja-enlace").textContent;
  try {
    await navigator.clipboard.writeText(texto);
    aviso("Enlace copiado. Recuerda que solo abre en este equipo.");
  } catch (error) {
    aviso("No se pudo copiar; selecciona el texto manualmente.", "error");
  }
});

let focoPrevioModal = null;

function abrirModalOptica(modal) {
  focoPrevioModal = document.activeElement;
  modal.hidden = false;
}

function cerrarModalOptica(modal) {
  if (!modal) return;
  modal.hidden = true;
  if (focoPrevioModal && document.contains(focoPrevioModal)) focoPrevioModal.focus();
  focoPrevioModal = null;
}

document.querySelectorAll(".modal").forEach((modal) => {
  modal.addEventListener("click", (evento) => {
    if (evento.target === modal) cerrarModalOptica(modal);
  });
});

document.addEventListener("keydown", (evento) => {
  const modal = [...document.querySelectorAll(".modal")].find((m) => !m.hidden);
  if (!modal) return;
  if (evento.key === "Escape") {
    evento.preventDefault();
    cerrarModalOptica(modal);
    return;
  }
  if (evento.key !== "Tab") return;
  const focos = [...modal.querySelectorAll(
    'a[href], button:not([disabled]), input:not([disabled]), select:not([disabled]), textarea:not([disabled]), [tabindex]:not([tabindex="-1"])'
  )].filter((elemento) => elemento.offsetParent !== null);
  if (!focos.length) return;
  const primero = focos[0];
  const ultimo = focos[focos.length - 1];
  if (evento.shiftKey && document.activeElement === primero) {
    evento.preventDefault();
    ultimo.focus();
  } else if (!evento.shiftKey && document.activeElement === ultimo) {
    evento.preventDefault();
    primero.focus();
  }
});

$("filtro-periodo").addEventListener("change", cargarDashboard);
$("filtro-umbral").addEventListener("change", cargarDashboard);
$("filtro-desde").addEventListener("change", cargarDashboard);
$("filtro-hasta").addEventListener("change", cargarDashboard);
