/* Flujo del cliente: consentimiento → captura → análisis → monturas → prueba. */

import { api, aviso, soles, escapar } from "../nucleo/utilidades-api.js";
import { clasificarForma, describirProporciones, distancia, anclaRostro } from "../vision/geometria-rostro.js";
import { analizarColor, luminanciaRostro, PALETAS } from "../vision/colorimetria-piel.js";
import {
  cargarModeloVideo, detectarEnVideo, detectarEnImagen, estadoModelo,
} from "../vision/modelo-rostro.js";
import {
  iniciarCamara, detenerCamara, resolucion, cargarFoto, nitidez, calidadNitidez,
  areaRostro,
} from "../vision/camara.js";
import { Probador, dibujarLandmarksEnCanvas, dibujarMalla } from "../vision/probador-virtual.js";

const $ = (id) => document.getElementById(id);
const datos = JSON.parse($("datos-iniciales").textContent);
const OPTICA_ID = datos.optica.id;
const NOMBRE_OPTICA = datos.optica.nombre_comercial;
const MIN_COMPARAR = 2;
const MAX_COMPARAR = 3;

const S = {
  sesionId: (crypto.randomUUID ? crypto.randomUUID() : String(Date.now())),
  consentido: false,
  camaraActiva: false,
  flujo: null,
  detectando: false,
  ultimoRostro: null,
  numRostros: 0,
  fotoCanvas: null,
  fotoBitmap: null,
  rostroFoto: null,
  forma: null,
  familiaColor: null,
  colorInfo: null,
  anchoOjosPx: null,
  mmPorPx: null,
  monturas: [],
  recomendaciones: [],
  favoritos: new Set(),
  comparando: new Set(),
  probando: null,
  paso: "consentimiento",
  fps: 0,
  contadorFps: 0,
  inicioFps: performance.now(),
  ultimoFrame: 0,
  loop: null,
  modoPrueba: "video",
  probador: null,
  imagenes: new Map(),
  catalogoTodas: [],
  calibrando: false,
  puntosCalibracion: [],
  eventoRecomendacion: null,
  lienzoVivo: null,
  votosForma: [],
  fallosVivo: 0,
  vivoConRostro: false,
  ultimoVivo: 0,
};

/* ------------------------------------------------------------------ */
/* Navegación de pasos                                                 */
/* ------------------------------------------------------------------ */

const ORDEN = ["consentimiento", "captura", "resultado", "monturas", "prueba"];

function irA(paso) {
  S.paso = paso;
  document.querySelectorAll(".panel-paso").forEach((panel) => {
    panel.classList.toggle("activo", panel.id === `panel-${paso}`);
  });
  document.querySelectorAll("#pasos li").forEach((item) => {
    const indice = ORDEN.indexOf(item.dataset.paso);
    const actual = ORDEN.indexOf(paso);
    item.classList.toggle("activo", item.dataset.paso === paso);
    item.classList.toggle("hecho", indice < actual);
  });
  if (paso !== "captura" && paso !== "prueba") {
    apagarCamara();
  }
  document.querySelectorAll("[data-ir]").forEach((boton) => {
    boton.classList.toggle("activo", boton.dataset.ir === paso);
  });
  document.querySelectorAll("[data-ver-catalogo]").forEach((boton) => {
    boton.classList.remove("activo");
  });
  document.querySelector(".app-barra h1").textContent = "Análisis y prueba virtual";
  document.querySelector(".app-barra__miga").textContent =
    `Sesión con ${NOMBRE_OPTICA} · catálogo multióptica`;
  $("pasos").hidden = false;
  window.scrollTo({ top: 0, behavior: "smooth" });
}

/* Atajos de la barra lateral */
document.querySelectorAll("[data-ir]").forEach((boton) => {
  boton.addEventListener("click", () => {
    const paso = boton.dataset.ir;
    if (!S.consentido && paso !== "consentimiento") {
      aviso("Acepta el consentimiento para empezar el análisis.", "error");
      irA("consentimiento");
      return;
    }
    if ((paso === "monturas" || paso === "prueba" || paso === "resultado") && !S.forma) {
      aviso("Primero analiza una foto para ver tus resultados.", "error");
      irA("captura");
      return;
    }
    irA(paso);
    if (paso === "monturas") cargarRecomendaciones(filtrosActuales());
  });
});

document.querySelectorAll("[data-ver-catalogo]").forEach((boton) => {
  boton.addEventListener("click", abrirCatalogo);
});

document.querySelectorAll("[data-abrir-comparar]").forEach((boton) => {
  boton.addEventListener("click", () => {
    if (!S.consentido) {
      aviso("Acepta el consentimiento para empezar el análisis.", "error");
      irA("consentimiento");
      return;
    }
    if (!S.forma) {
      aviso("Primero analiza una foto para comparar monturas.", "error");
      irA("captura");
      return;
    }
    irA("monturas");
    cargarRecomendaciones(filtrosActuales());
    setTimeout(() => $("barra-comparar").scrollIntoView({ behavior: "smooth", block: "center" }), 200);
  });
});

document.querySelectorAll("[data-abrir-favoritos]").forEach((boton) => {
  boton.addEventListener("click", () => $("btn-ver-favoritos").click());
});

function estadoBarra(texto, tipo = "ok", extra = "") {
  const barra = $("barra-estado");
  barra.hidden = false;
  $("texto-estado").textContent = texto;
  $("punto-estado").dataset.estado = tipo;
  $("estado-extra").textContent = extra;
}

/* ------------------------------------------------------------------ */
/* Consentimiento                                                      */
/* ------------------------------------------------------------------ */

$("check-consentimiento").addEventListener("change", (evento) => {
  $("btn-consentir").disabled = !evento.target.checked;
  $("aviso-consentimiento").hidden = true;
});

$("btn-consentir").addEventListener("click", async () => {
  if (!$("check-consentimiento").checked) {
    $("aviso-consentimiento").hidden = false;
    return;
  }
  try {
    await api("/api/consentimiento", {
      method: "POST",
      body: {
        aceptado: true,
        sesion_id: S.sesionId,
        version_aviso: datos.configuracion.version_aviso_consentimiento,
      },
    });
    S.consentido = true;
    estadoBarra("Consentimiento registrado · la cámara está disponible", "ok",
                NOMBRE_OPTICA);
    irA("captura");
    prepararModelo();
  } catch (error) {
    aviso("No se pudo registrar el consentimiento: " + error.message, "error");
  }
});

async function prepararModelo() {
  $("hud-modelo").textContent = "Modelo: cargando…";
  try {
    await cargarModeloVideo();
    $("hud-modelo").textContent = "Modelo: listo (" + estadoModelo.delegado + ")";
    $("hud-rostro").textContent = "Modelo listo · enciende la cámara";
  } catch (error) {
    $("hud-modelo").textContent = "Modelo: error";
    aviso(error.message, "error");
  }
}

/* ------------------------------------------------------------------ */
/* Cámara                                                              */
/* ------------------------------------------------------------------ */

$("btn-encender").addEventListener("click", encenderCamara);
$("btn-apagar").addEventListener("click", apagarCamara);

async function encenderCamara() {
  if (S.camaraActiva) return;
  const video = $("video");
  try {
    $("velo-texto").textContent = "Pidiendo permiso de cámara…";
    $("btn-encender").disabled = true;
    S.flujo = await iniciarCamara(video);
    S.camaraActiva = true;
    $("velo-camara").hidden = true;
    $("btn-capturar").disabled = false;
    $("btn-apagar").disabled = false;
    $("btn-encender").disabled = false;
    actualizarHudResolucion();
    await cargarModeloVideo();
    $("hud-modelo").textContent = "Modelo: listo (" + estadoModelo.delegado + ")";
    estadoBarra("Cámara encendida · buscando rostro", "trabajando");
    iniciarBucleCaptura();
  } catch (error) {
    $("btn-encender").disabled = false;
    $("velo-texto").textContent = error.message;
    $("hud-rostro").textContent = "Cámara no disponible";
    aviso(error.message, "error");
  }
}

function apagarCamara() {
  S.camaraActiva = false;
  if (S.loop) {
    cancelAnimationFrame(S.loop);
    S.loop = null;
  }
  detenerCamara(S.flujo, $("video"));
  S.flujo = null;
  S.ultimoRostro = null;
  S.numRostros = 0;
  S.detectando = false;
  $("velo-camara").hidden = false;
  $("velo-texto").textContent = "Cámara en pausa. Pulsa «Encender cámara» cuando quieras.";
  $("btn-capturar").disabled = true;
  $("btn-apagar").disabled = true;
  $("hud-rostro").textContent = "Esperando permiso de cámara";
  limpiarCanvas($("canvas-malla"));
}

function actualizarHudResolucion() {
  const r = resolucion($("video"));
  $("hud-resolucion").textContent = `${r.ancho} × ${r.alto} px`;
  $("hud-ppp").textContent = `≈ ${r.ppp} ppp pantalla`;
}

function limpiarCanvas(canvas) {
  if (!canvas) return;
  canvas.getContext("2d").clearRect(0, 0, canvas.width, canvas.height);
}

function iniciarBucleCaptura() {
  if (S.loop) cancelAnimationFrame(S.loop);
  const iterar = (ts) => {
    if (!S.camaraActiva) return;
    S.loop = requestAnimationFrame(iterar);
    if (ts - S.ultimoFrame < 66) return; // ~15 FPS de inferencia
    S.ultimoFrame = ts;
    procesarFrame();
  };
  S.loop = requestAnimationFrame(iterar);
}

async function procesarFrame() {
  if (S.detectando) return;
  const video = $("video");
  if (!video.videoWidth) return;
  S.detectando = true;
  try {
    const rostros = await detectarEnVideo(video);
    S.numRostros = rostros.length;
    S.ultimoRostro = rostros.length === 1 ? rostros[0] : null;
    S.contadorFps += 1;
    const ahora = performance.now();
    if (ahora - S.inicioFps >= 1000) {
      S.fps = Math.round((S.contadorFps * 1000) / (ahora - S.inicioFps));
      S.contadorFps = 0;
      S.inicioFps = ahora;
      $("hud-fps").textContent = `${S.fps} FPS`;
    }
    const canvas = $("canvas-malla");
    if (S.ultimoRostro) {
      dibujarLandmarksEnCanvas(canvas, video, S.ultimoRostro);
      $("hud-landmarks").textContent = `${S.ultimoRostro.length} landmarks`;
      $("hud-rostro").textContent = "Rostro reconocido · ojos detectados";
      $("hud-rostro").dataset.estado = "ok";
      estadoBarra("Rostro reconocido con landmarks", "ok",
                  `${S.fps} FPS · ${video.videoWidth}×${video.videoHeight}`);
    } else if (rostros.length > 1) {
      limpiarCanvas(canvas);
      $("hud-rostro").textContent = "Varios rostros: deja solo uno en cuadro";
      $("hud-rostro").dataset.estado = "error";
      estadoBarra("Hay más de un rostro en la imagen", "error");
    } else {
      limpiarCanvas(canvas);
      $("hud-landmarks").textContent = "0 landmarks";
      $("hud-rostro").textContent = "Sin rostro · mira de frente";
      $("hud-rostro").dataset.estado = "error";
      estadoBarra("Buscando rostro…", "trabajando");
    }
  } catch (error) {
    console.error(error);
    aviso("Error de detección: " + error.message, "error");
  } finally {
    S.detectando = false;
  }
}

$("btn-malla").addEventListener("click", () => {
  const canvas = $("canvas-malla");
  const oculto = canvas.hidden;
  canvas.hidden = !oculto;
  $("btn-malla").textContent = oculto ? "Ocultar malla" : "Mostrar malla";
});

/* ------------------------------------------------------------------ */
/* Captura y validación                                                */
/* ------------------------------------------------------------------ */

$("btn-capturar").addEventListener("click", capturarFoto);

async function capturarFoto() {
  const video = $("video");
  if (!video.videoWidth) return;
  const lienzo = document.createElement("canvas");
  lienzo.width = video.videoWidth;
  lienzo.height = video.videoHeight;
  lienzo.getContext("2d").drawImage(video, 0, 0);
  await usarFoto(lienzo, { origen: "camara" });
}

$("input-foto").addEventListener("change", async (evento) => {
  const archivo = evento.target.files[0];
  evento.target.value = "";
  if (!archivo) return;
  try {
    const foto = await cargarFoto(archivo);
    await usarFoto(foto.canvas, { origen: "archivo", nombre: foto.nombre });
  } catch (error) {
    aviso(error.message, "error");
  }
});

async function usarFoto(lienzo, meta) {
  S.fotoCanvas = lienzo;
  S.fotoBitmap = await createImageBitmap(lienzo);
  S.rostroFoto = null;
  S.clasificacion = null;
  S.forma = null;
  S.mmPorPx = null;
  S.anchoOjosPx = null;
  $("btn-analizar").disabled = false;
  $("btn-repetir").disabled = false;
  // Muestra la foto congelada (el CSS espeja, igual que el vídeo).
  const canvas = $("canvas-malla");
  canvas.hidden = false;
  dibujarLandmarksEnCanvas(canvas, lienzo, null);
  const ctx = canvas.getContext("2d");
  ctx.clearRect(0, 0, canvas.width, canvas.height);
  ctx.drawImage(lienzo, 0, 0);
  $("btn-malla").textContent = "Mostrar malla";
  canvas.hidden = false;
  apagarCamara();
  $("velo-camara").hidden = true;
  $("hud-rostro").textContent = meta.origen === "archivo"
    ? "Foto cargada · pulsa Analizar foto" : "Foto capturada · pulsa Analizar foto";
  $("hud-rostro").dataset.estado = "ok";
  estadoBarra("Foto lista para analizar", "ok",
              `${lienzo.width}×${lienzo.height} px`);
  marcarCheck("rostro", null);
  marcarCheck("luz", null);
  marcarCheck("nitidez", null);
  marcarCheck("tamano", null);
}

$("btn-repetir").addEventListener("click", async () => {
  S.fotoCanvas = null;
  S.fotoBitmap = null;
  $("btn-analizar").disabled = true;
  $("btn-repetir").disabled = true;
  $("btn-malla").textContent = "Ocultar malla";
  limpiarCanvas($("canvas-malla"));
  irA("captura");
  await encenderCamara();
});

$("btn-analizar").addEventListener("click", analizarFoto);

function marcarCheck(clave, estado, detalle) {
  const item = document.querySelector(`#lista-validaciones li[data-check="${clave}"]`);
  if (!item) return;
  if (estado) item.dataset.estado = estado;
  else delete item.dataset.estado;
  item.title = detalle || "";
}

function actualizarMedidor(valor) {
  $("medidor-relleno").style.width = Math.min(100, Math.max(0, valor)) + "%";
  $("medidor-texto").textContent = valor ? Math.round(valor) + " / 100" : "sin evaluar";
}

async function analizarFoto() {
  if (!S.fotoCanvas) return;
  const boton = $("btn-analizar");
  boton.disabled = true;
  boton.textContent = "Analizando…";
  estadoBarra("Analizando imagen en el navegador", "trabajando");
  const inicio = performance.now();
  try {
    const rostros = await detectarEnImagen(S.fotoBitmap);
    if (rostros.length === 0) {
      marcarCheck("rostro", "error", "Sin rostro");
      return fallar("No se detectó ningún rostro. Mira de frente y con el rostro despejado.");
    }
    if (rostros.length > 1) {
      marcarCheck("rostro", "error", "Varios rostros");
      return fallar("Hay más de un rostro en la foto. Usa una foto individual.");
    }
    marcarCheck("rostro", "ok");

    const rostro = rostros[0];
    const ancho = S.fotoCanvas.width;
    const alto = S.fotoCanvas.height;
    const area = areaRostro(rostro, ancho, alto);
    if (area.relativa < 0.08) {
      marcarCheck("tamano", "error");
      return fallar("El rostro ocupa muy poco espacio. Acércate o recorta la foto.");
    }
    marcarCheck("tamano", "ok");

    const luz = luminanciaRostro(S.fotoCanvas, rostro) || 0;
    if (luz < 55) {
      marcarCheck("luz", "error");
      return fallar("Iluminación insuficiente sobre el rostro. Busca luz frontal pareja.");
    }
    marcarCheck("luz", luz < 80 ? "aceptable" : "ok");

    const nit = nitidez(S.fotoCanvas);
    const calidad = calidadNitidez(nit);
    if (calidad.nivel === "insuficiente") {
      marcarCheck("nitidez", "error");
      return fallar("La imagen se ve borrosa o muy oscura. Sujeta el dispositivo y repite.");
    }
    marcarCheck("nitidez", "ok", calidad.texto);

    S.rostroFoto = rostro;
    const clasificacion = clasificarForma(rostro, ancho, alto);
    S.clasificacion = clasificacion;
    S.forma = clasificacion.forma;
    S.anchoOjosPx = distancia(rostro[33], rostro[263], ancho, alto);

    const color = analizarColor(S.fotoCanvas, rostro);
    S.colorInfo = color;
    S.familiaColor = color.suficiente ? color.subtono : "neutra";

    const calidadPuntaje = Math.min(
      100,
      Math.max(20, Math.round((luz / 200) * 45 + Math.min(1, nit / 40) * 35 +
        Math.min(1, area.relativa / 0.25) * 20))
    );
    actualizarMedidor(calidadPuntaje);

    pintarResultado(clasificacion, color);
    dibujarFotoResultado();

    const duracion = Math.round(performance.now() - inicio);
    estadoBarra("Análisis completado", "ok", `${duracion} ms`);
    registrarAnalisis(true, duracion);
    if (duracion > 3000) aviso("El análisis tardó más de 3 s; el indicador de espera se mostró.");
    irA("resultado");
  } catch (error) {
    console.error(error);
    return fallar("No se pudo analizar la foto: " + error.message);
  } finally {
    boton.disabled = false;
    boton.textContent = "Analizar foto";
  }
}

function fallar(mensaje) {
  aviso(mensaje, "error");
  estadoBarra(mensaje, "error");
  registrarAnalisis(false, 0, mensaje);
  return null;
}

function registrarAnalisis(exito, duracion, motivo) {
  api("/api/analisis", {
    method: "POST",
    body: {
      optica_id: OPTICA_ID, sesion_id: S.sesionId, exito,
      duracion_ms: duracion, motivo,
    },
  }).catch(() => {});
}

/* ------------------------------------------------------------------ */
/* Resultado                                                           */
/* ------------------------------------------------------------------ */

function pintarResultado(clasificacion, color) {
  $("forma-rostro").textContent = clasificacion.etiqueta;
  $("confianza-forma").textContent =
    `estabilidad ${clasificacion.confianza} · regla: ${clasificacion.regla}`;
  $("nota-forma").textContent = clasificacion.aviso;

  $("tabla-proporciones").innerHTML = describirProporciones(clasificacion.proporciones)
    .map(([etiqueta, valor]) => `<div><span>${escapar(etiqueta)}</span><strong>${escapar(valor)}</strong></div>`)
    .join("");

  const paleta = PALETAS[S.familiaColor] || PALETAS.neutra;
  $("paleta-piel").innerHTML = paleta
    .map((c) => `<div class="paleta__muestra" style="background:${c.hex}" title="${escapar(c.nombre)}"></div>`)
    .join("");

  if (!color.suficiente) {
    $("datos-color").innerHTML =
      `<dt>Color</dt><dd>no concluyente</dd><dt>Motivo</dt><dd>${escapar(color.mensaje)}</dd>`;
    return;
  }
  $("datos-color").innerHTML = `
    <dt>Piel muestreada</dt><dd>${color.hex} (${color.rgb.r}, ${color.rgb.g}, ${color.rgb.b})</dd>
    <dt>Tono</dt><dd>${escapar(color.tono)}</dd>
    <dt>Subtono</dt><dd>${escapar(color.subtonoEtiqueta)} · regla ${escapar(color.reglaSubtono)}</dd>
    <dt>Luminancia</dt><dd>${color.luminancia} / 255</dd>
    <dt>Paleta sugerida</dt><dd>${paleta.map((c) => escapar(c.nombre)).join(", ")}</dd>
  `;
  $("aviso-color").textContent = color.luzSuficiente
    ? color.aviso
    : "Iluminación baja: el color puede no ser fiable. Repite con mejor luz o ajusta el subtono.";
}

function dibujarFotoResultado() {
  const canvas = $("canvas-foto");
  const foto = S.fotoCanvas;
  const escala = Math.min(480 / foto.height, 360 / foto.width);
  canvas.width = Math.round(foto.width * escala);
  canvas.height = Math.round(foto.height * escala);
  const ctx = canvas.getContext("2d");
  ctx.drawImage(foto, 0, 0, canvas.width, canvas.height);
  if (S.rostroFoto) {
    dibujarMalla(ctx, S.rostroFoto, canvas.width, canvas.height);
    const ojoD = S.rostroFoto[468] || S.rostroFoto[159];
    const ojoI = S.rostroFoto[473] || S.rostroFoto[386];
    ctx.fillStyle = "#F3F2EE";
    for (const punto of [ojoD, ojoI]) {
      ctx.beginPath();
      ctx.arc(punto.x * canvas.width, punto.y * canvas.height, 4, 0, Math.PI * 2);
      ctx.fill();
    }
  }
  asegurarBotonCalibracion();
}

function asegurarBotonCalibracion() {
  if ($("btn-calibrar")) return;
  const contenedor = document.querySelector("#panel-resultado .acciones--columna");
  if (!contenedor) return;
  const boton = document.createElement("button");
  boton.className = "boton boton--fantasma";
  boton.id = "btn-calibrar";
  boton.type = "button";
  boton.textContent = "Calibrar con tarjeta (85.6 mm)";
  const nota = document.createElement("p");
  nota.className = "nota";
  nota.id = "nota-calibracion";
  nota.textContent = "Opcional: marca los dos extremos del lado largo de una tarjeta sobre la foto.";
  contenedor.prepend(nota);
  contenedor.prepend(boton);
  boton.addEventListener("click", () => {
    S.calibrando = true;
    S.puntosCalibracion = [];
    nota.textContent = "Haz clic en un extremo y luego en el otro extremo de la tarjeta (85.6 mm).";
    aviso("Modo calibración activo sobre la foto del resultado.");
  });
  $("canvas-foto").addEventListener("click", (evento) => {
    if (!S.calibrando) return;
    const rect = evento.target.getBoundingClientRect();
    const x = (evento.clientX - rect.left) * (evento.target.width / rect.width);
    const y = (evento.clientY - rect.top) * (evento.target.height / rect.height);
    S.puntosCalibracion.push({ x, y });
    const ctx = evento.target.getContext("2d");
    ctx.fillStyle = "#7A5C00";
    ctx.beginPath();
    ctx.arc(x, y, 5, 0, Math.PI * 2);
    ctx.fill();
    if (S.puntosCalibracion.length === 2) {
      const [a, b] = S.puntosCalibracion;
      const distanciaCanvas = Math.hypot(a.x - b.x, a.y - b.y);
      const factor = S.fotoCanvas.width / evento.target.width;
      const distanciaFoto = distanciaCanvas * factor;
      if (distanciaFoto < 10) {
        aviso("Los puntos están demasiado juntos; repite la calibración.", "error");
        S.puntosCalibracion = [];
        return;
      }
      S.mmPorPx = 85.6 / distanciaFoto;
      S.calibrando = false;
      const mmOjos = S.anchoOjosPx * S.mmPorPx;
      document.getElementById("nota-calibracion").textContent =
        `Calibrado: ${S.mmPorPx.toFixed(3)} mm/px · separación ocular ≈ ${mmOjos.toFixed(0)} mm. ` +
        "Medida aproximada de demo; la definitiva se toma en la óptica.";
      aviso("Calibración aplicada. Las recomendaciones usarán el tamaño.");
      if (S.forma) cargarRecomendaciones(filtrosActuales());
    }
  });
}

$("ajuste-subtono").addEventListener("change", (evento) => {
  if (!S.colorInfo || !S.colorInfo.suficiente) return;
  S.familiaColor = evento.target.value || S.colorInfo.subtono;
  if (S.clasificacion) pintarResultado(S.clasificacion, S.colorInfo);
  if (S.recomendaciones.length) cargarRecomendaciones(filtrosActuales());
});

$("btn-ver-monturas").addEventListener("click", async () => {
  irA("monturas");
  await cargarRecomendaciones({});
});

$("btn-volver-captura").addEventListener("click", () => {
  irA("captura");
  encenderCamara();
});

/* ------------------------------------------------------------------ */
/* Recomendaciones                                                     */
/* ------------------------------------------------------------------ */

function filtrosActuales() {
  const formulario = $("form-filtros");
  const datosFiltro = new FormData(formulario);
  const filtros = {};
  for (const [clave, valor] of datosFiltro.entries()) {
    if (String(valor).trim()) filtros[clave] = valor;
  }
  return filtros;
}

$("form-filtros").addEventListener("submit", async (evento) => {
  evento.preventDefault();
  await cargarRecomendaciones(filtrosActuales());
});

$("form-filtros").addEventListener("reset", () => {
  setTimeout(() => cargarRecomendaciones({}), 0);
});

async function cargarRecomendaciones(filtros) {
  if (!S.forma) {
    aviso("Primero analiza una foto para conocer la forma del rostro.", "error");
    return;
  }
  estadoBarra("Consultando monturas elegibles", "trabajando");
  try {
    const respuesta = await api("/api/recomendar", {
      method: "POST",
      body: {
        optica_id: OPTICA_ID,
        todas: true,
        forma: S.forma,
        familia_color_piel: S.familiaColor || "neutra",
        ancho_ojos_px: S.anchoOjosPx,
        mm_por_px: S.mmPorPx,
        filtros,
      },
    });
    S.recomendaciones = respuesta.recomendaciones;
    renderizarMonturas(respuesta);
    $("resumen-recomendaciones").textContent =
      `${respuesta.total_mostradas} de ${respuesta.total_elegibles} elegibles · ` +
      `umbral de compatibilidad ${respuesta.umbral} % · ` +
      (respuesta.descartes.sin_stock ? `${respuesta.descartes.sin_stock} sin stock, ` : "") +
      (respuesta.descartes.inactiva ? `${respuesta.descartes.inactiva} inactivas, ` : "") +
      "puntaje heurístico.";
    estadoBarra("Recomendaciones listas", "ok",
                `${respuesta.total_mostradas} monturas`);
    registrarRecomendacion(respuesta);
  } catch (error) {
    aviso("No se pudieron cargar las recomendaciones: " + error.message, "error");
    estadoBarra("Error al consultar recomendaciones", "error");
  }
}

function registrarRecomendacion(respuesta) {
  const id = `rec-${S.sesionId}-${S.forma}-${S.familiaColor}`;
  if (S.eventoRecomendacion === id) return;
  S.eventoRecomendacion = id;
  api("/api/eventos", {
    method: "POST",
    body: {
      id, optica_id: OPTICA_ID, tipo: "recomendacion", sesion_id: S.sesionId,
      montura_ids: respuesta.recomendaciones.slice(0, 3)
        .map((r) => r.montura.id),
    },
  }).catch(() => {});
}

function renderizarMonturas(respuesta) {
  const contenedor = $("lista-monturas");
  const vacio = $("vacio-monturas");
  contenedor.innerHTML = "";
  if (!respuesta.recomendaciones.length) {
    vacio.hidden = false;
    vacio.textContent = respuesta.mensaje ||
      "No hay monturas compatibles con estos filtros. Limpia los filtros para ver todas.";
    return;
  }
  vacio.hidden = true;
  respuesta.recomendaciones.forEach((fila, indice) => {
    const m = fila.montura;
    const articulo = document.createElement("article");
    articulo.className = "tarjeta-montura";
    articulo.dataset.id = m.id;
    articulo.innerHTML = `
      ${fila.impulsada ? '<span class="pildora etiqueta-impulso">Impulsada por la óptica</span>' : ""}
      <div class="tarjeta-montura__imagen"><img src="${escapar(m.imagen)}" alt="${escapar(m.marca)} ${escapar(m.modelo)}"></div>
      <div class="tarjeta-montura__sellos">
        <p class="tarjeta-montura__optica">Óptica <strong>${escapar(fila.optica_nombre || NOMBRE_OPTICA)}</strong></p>
        ${indice === 0 ? '<span class="pildora pildora--alerta">Más recomendada</span>' : ""}
      </div>
      <h3>${escapar(m.marca)} ${escapar(m.modelo)}</h3>
      <p class="tarjeta-montura__meta">${escapar(m.forma)} · ${escapar(m.color_nombre)} · ${escapar(m.material)}</p>
      <p class="precio">${soles(m.precio)}</p>
      <div class="puntaje">
        <span class="puntaje__puesto">${indice + 1}</span>
        <div class="puntaje__barra"><i style="width:${Math.min(100, fila.puntaje)}%"></i></div>
        <strong>${fila.puntaje} %</strong>
      </div>
      <p class="motivo">${escapar(fila.motivo)}</p>
      <p class="dato">${m.stock <= 2 ? `Quedan ${m.stock} unidades · ` : ""}${m.ancho_tot_mm} mm</p>
      <div class="acciones">
        <button class="boton boton--mini boton--primario" data-probar="${escapar(m.id)}">
          <svg viewBox="0 0 20 20" width="14" height="14" fill="none" stroke="currentColor" stroke-width="1.7" aria-hidden="true"><path d="M3 7h3l1.2-2h5.6L14 7h3v9H3z"/><circle cx="10" cy="11.2" r="2.5"/></svg>
          Probar
        </button>
        <button class="boton boton--mini" data-detalle="${escapar(m.id)}">Detalle</button>
        <button class="boton boton--mini" data-favorito="${escapar(m.id)}" aria-pressed="false">☆ Favorito</button>
        <label class="casilla casilla--mini"><input type="checkbox" data-comparar="${escapar(m.id)}"> Comparar</label>
      </div>
    `;
    contenedor.appendChild(articulo);
  });
  contenedor.querySelectorAll("[data-probar]").forEach((boton) => {
    boton.addEventListener("click", () => abrirPrueba(boton.dataset.probar));
  });
  contenedor.querySelectorAll("[data-detalle]").forEach((boton) => {
    boton.addEventListener("click", () => abrirDetalle(boton.dataset.detalle));
  });
  contenedor.querySelectorAll("[data-favorito]").forEach((boton) => {
    boton.addEventListener("click", () => alternarFavorito(boton.dataset.favorito, boton));
  });
  contenedor.querySelectorAll("[data-comparar]").forEach((casilla) => {
    casilla.addEventListener("change", () => alternarComparacion(casilla));
  });
  actualizarBarraComparar();
  actualizarContadorFavoritos();
}

function monturaPorId(id) {
  const fila = S.recomendaciones.find((r) => r.montura.id === id);
  if (fila) return fila.montura;
  return S.catalogoTodas.find((m) => m.id === id)
    || S.monturas.find((m) => m.id === id) || null;
}

function alternarFavorito(id, boton) {
  if (S.favoritos.has(id)) {
    S.favoritos.delete(id);
    if (boton) {
      boton.textContent = "☆ Favorito";
      boton.setAttribute("aria-pressed", "false");
    }
  } else {
    if (S.favoritos.size >= 6) {
      aviso("Puedes guardar hasta 6 favoritos en esta sesión.", "error");
      return;
    }
    S.favoritos.add(id);
    if (boton) {
      boton.textContent = "★ Guardado";
      boton.setAttribute("aria-pressed", "true");
    }
  }
  actualizarContadorFavoritos();
  renderizarFavoritos();
}

function actualizarContadorFavoritos() {
  $("contador-favoritos").textContent = String(S.favoritos.size);
}

function alternarComparacion(casilla) {
  const id = casilla.dataset.comparar;
  if (casilla.checked) {
    if (S.comparando.size >= MAX_COMPARAR) {
      casilla.checked = false;
      aviso("Máximo 3 monturas para comparar. Quita una antes de añadir otra.", "error");
      return;
    }
    S.comparando.add(id);
  } else {
    S.comparando.delete(id);
  }
  actualizarBarraComparar();
}

function actualizarBarraComparar() {
  const barra = $("barra-comparar");
  barra.hidden = S.comparando.size === 0;
  $("texto-comparar").textContent =
    `Comparando ${S.comparando.size} de ${MAX_COMPARAR}`;
  $("btn-comparar").disabled = S.comparando.size < MIN_COMPARAR;
  $("btn-generar-enlace").disabled = S.comparando.size < MIN_COMPARAR;
}

$("btn-comparar").addEventListener("click", abrirComparacion);
$("btn-comparar-vista").addEventListener("click", abrirComparacion);

async function abrirComparacion() {
  const ids = [...S.comparando];
  if (ids.length < MIN_COMPARAR) {
    aviso(`Selecciona al menos ${MIN_COMPARAR} monturas para comparar.`, "error");
    return;
  }
  if (!S.fotoBitmap) {
    aviso("Necesitas una foto analizada para comparar monturas.", "error");
    return;
  }
  const contenedor = $("comparar-lienzos");
  contenedor.innerHTML = "";
  for (const id of ids.slice(0, MAX_COMPARAR)) {
    const montura = monturaPorId(id) || await monturaDesdeCatalogo(id);
    if (!montura) continue;
    const imagen = await cargarImagenMontura(montura.imagen);
    const item = document.createElement("div");
    item.className = "comparar-item";
    const canvas = document.createElement("canvas");
    item.appendChild(canvas);
    const titulo = document.createElement("h4");
    titulo.textContent = `${montura.marca} ${montura.modelo}`;
    const precio = document.createElement("p");
    precio.textContent = `${soles(montura.precio)} · ${montura.ancho_tot_mm} mm`;
    const motivo = document.createElement("p");
    const fila = S.recomendaciones.find((r) => r.montura.id === id);
    motivo.textContent = fila ? `${fila.puntaje} % · ${fila.motivo}` : montura.color_nombre;
    item.append(titulo, precio, motivo);
    contenedor.appendChild(item);
    const probador = new Probador(canvas);
    probador.componer({
      fuente: S.fotoBitmap, landmarks: S.rostroFoto, imagen, espejo: false,
      mostrarMalla: false,
    });
    item.dataset.estado = "";
  }
  abrirModal($("modal-comparar"));
}

async function monturaDesdeCatalogo(id) {
  try {
    const respuesta = await api(`/api/catalogo/${OPTICA_ID}`);
    const encontrada = respuesta.monturas.find((m) => m.id === id);
    if (encontrada) S.monturas.push(encontrada);
    return encontrada || null;
  } catch (error) {
    return null;
  }
}

function cargarImagenMontura(ruta) {
  if (S.imagenes.has(ruta)) return Promise.resolve(S.imagenes.get(ruta));
  return new Promise((resolver, rechazar) => {
    const img = new Image();
    img.onload = () => {
      S.imagenes.set(ruta, img);
      resolver(img);
    };
    img.onerror = () => rechazar(new Error("No se pudo cargar la imagen " + ruta));
    img.src = ruta;
  });
}

$("btn-generar-enlace").addEventListener("click", async () => {
  const ids = [...S.comparando];
  if (ids.length < MIN_COMPARAR) {
    aviso("Selecciona 2 o 3 monturas para generar el enlace.", "error");
    return;
  }
  try {
    const respuesta = await api("/api/selecciones", {
      method: "POST",
      body: { optica_id: OPTICA_ID, montura_ids: ids, sesion_id: S.sesionId },
    });
    const url = new URL(respuesta.url, window.location.origin).href;
    $("aviso-comparar").hidden = false;
    $("aviso-comparar").innerHTML =
      `Enlace de selección (sin foto ni datos personales, vence en 7 días):<br>` +
      `<a href="${escapar(url)}" target="_blank" rel="noopener">${escapar(url)}</a>`;
    await navigator.clipboard?.writeText(url).catch(() => {});
    aviso("Enlace generado y copiado al portapapeles.");
  } catch (error) {
    aviso("No se pudo generar el enlace: " + error.message, "error");
  }
});

$("btn-cerrar-comparar").addEventListener("click", () => {
  cerrarModal($("modal-comparar"));
});

$("btn-ver-favoritos").addEventListener("click", () => {
  renderizarFavoritos();
  abrirModal($("modal-favoritos"));
});

$("btn-cerrar-favoritos").addEventListener("click", () => {
  cerrarModal($("modal-favoritos"));
});

$("btn-cerrar-detalle").addEventListener("click", () => {
  cerrarModal($("modal-detalle"));
});

$("btn-favorito-prueba").addEventListener("click", () => {
  if (!S.probando) return;
  alternarFavorito(S.probando);
  aviso(S.favoritos.has(S.probando)
    ? "Montura añadida a favoritos." : "Montura quitada de favoritos.");
});

function renderizarFavoritos() {
  const contenedor = $("lista-favoritos");
  const ids = [...S.favoritos];
  if (!ids.length) {
    contenedor.innerHTML = '<p class="nota">Todavía no guardaste favoritos en esta sesión.</p>';
    return;
  }
  contenedor.innerHTML = ids.map((id) => {
    const m = monturaPorId(id);
    if (!m) return "";
    return `
      <div class="favorito">
        <img src="${escapar(m.imagen)}" alt="">
        <div>
          <strong>${escapar(m.marca)} ${escapar(m.modelo)}</strong>
          <span>${escapar(m.forma)} · ${soles(m.precio)}</span>
        </div>
        <div class="acciones">
          <button class="boton boton--mini" data-probar-fav="${escapar(id)}">Probar</button>
          <button class="boton boton--mini" data-detalle-fav="${escapar(id)}">Detalle</button>
          <button class="boton boton--mini" data-quitar-fav="${escapar(id)}">Quitar</button>
        </div>
      </div>`;
  }).join("");
  contenedor.querySelectorAll("[data-probar-fav]").forEach((boton) => {
    boton.addEventListener("click", () => {
      cerrarModal($("modal-favoritos"));
      abrirPrueba(boton.dataset.probarFav);
    });
  });
  contenedor.querySelectorAll("[data-detalle-fav]").forEach((boton) => {
    boton.addEventListener("click", () => {
      cerrarModal($("modal-favoritos"));
      abrirDetalle(boton.dataset.detalleFav);
    });
  });
  contenedor.querySelectorAll("[data-quitar-fav]").forEach((boton) => {
    boton.addEventListener("click", () => {
      S.favoritos.delete(boton.dataset.quitarFav);
      renderizarFavoritos();
      actualizarContadorFavoritos();
      document.querySelectorAll("[data-favorito]").forEach((b) => {
        if (b.dataset.favorito === boton.dataset.quitarFav) {
          b.textContent = "☆ Favorito";
          b.setAttribute("aria-pressed", "false");
        }
      });
    });
  });
}

/* ------------------------------------------------------------------ */
/* Prueba virtual                                                      */
/* ------------------------------------------------------------------ */

$("btn-ir-prueba").addEventListener("click", () => abrirPrueba(null));
$("btn-ver-todas").addEventListener("click", abrirCatalogo);
$("btn-volver-monturas").addEventListener("click", () => {
  apagarPrueba();
  irA("monturas");
});
$("btn-volver-resultado").addEventListener("click", () => {
  apagarPrueba();
  irA("resultado");
});

/* Catálogo navegable: todas las monturas de todas las ópticas, con filtros. */
async function abrirCatalogo() {
  if (S.paso === "prueba") apagarPrueba();
  S.paso = "catalogo";
  document.querySelector(".app-barra h1").textContent = "Ver monturas";
  document.querySelector(".app-barra__miga").textContent = "Catálogo completo · GNO y EcoLen";
  $("pasos").hidden = true;
  document.querySelectorAll(".panel-paso").forEach((panel) => {
    panel.classList.toggle("activo", panel.id === "panel-catalogo");
  });
  document.querySelectorAll("[data-ir]").forEach((boton) => {
    boton.classList.remove("activo");
  });
  const boton = document.querySelector("[data-ver-catalogo]");
  if (boton) boton.classList.add("activo");
  apagarCamara();
  try {
    await cargarCatalogoTodas();
    prepararFiltrosCatalogo();
    renderCatalogo();
    estadoBarra("Catálogo completo · filtra por empresa, color, precio o rostro",
                "ok", `${S.catalogoTodas.length} monturas`);
  } catch (error) {
    aviso("No se pudo cargar el catálogo: " + error.message, "error");
  }
  window.scrollTo({ top: 0, behavior: "smooth" });
}

function prepararFiltrosCatalogo() {
  const formulario = $("form-filtros-catalogo");
  if (formulario.dataset.listo) return;
  const empresas = [...new Set(S.catalogoTodas.map((m) => m.optica_nombre).filter(Boolean))];
  const colores = [...new Set(S.catalogoTodas.map((m) => m.color_nombre).filter(Boolean))].sort();
  formulario.optica.innerHTML = '<option value="">Todas</option>' + empresas
    .map((nombre) => `<option value="${escapar(nombre)}">${escapar(nombre)}</option>`)
    .join("");
  formulario.color.innerHTML = '<option value="">Todos</option>' + colores
    .map((nombre) => `<option value="${escapar(nombre)}">${escapar(nombre)}</option>`)
    .join("");
  formulario.dataset.listo = "1";
}

function renderCatalogo() {
  if (!S.catalogoTodas.length) return;
  const formulario = $("form-filtros-catalogo");
  const empresa = formulario.optica.value;
  const color = formulario.color.value.toLowerCase();
  const rostro = formulario.rostro.value;
  const precioMax = Number(formulario.precio_max.value);
  const lista = S.catalogoTodas.filter((m) => {
    if (empresa && m.optica_nombre !== empresa) return false;
    if (color && (m.color_nombre || "").toLowerCase() !== color) return false;
    if (rostro && !(m.formas_comp || []).includes(rostro)) return false;
    if (precioMax && m.precio / 100 > precioMax) return false;
    return true;
  });
  $("resumen-catalogo").textContent =
    `${lista.length} de ${S.catalogoTodas.length} monturas · GNO y EcoLen`;
  const contenedor = $("lista-catalogo");
  const vacio = $("vacio-catalogo");
  vacio.hidden = lista.length > 0;
  if (!lista.length) {
    contenedor.innerHTML = "";
    vacio.textContent = "Ninguna montura coincide con esos filtros. Prueba a limpiarlos.";
    return;
  }
  contenedor.innerHTML = lista.map((m) => {
    const guardada = S.favoritos.has(m.id);
    return `
      <article class="tarjeta-montura">
        <div class="tarjeta-montura__imagen"><img src="${escapar(m.imagen)}" alt="${escapar(m.marca)} ${escapar(m.modelo)}"></div>
        <p class="tarjeta-montura__optica">Óptica <strong>${escapar(m.optica_nombre || NOMBRE_OPTICA)}</strong></p>
        <h3>${escapar(m.marca)} ${escapar(m.modelo)}</h3>
        <p class="tarjeta-montura__meta">${escapar(m.forma)} · ${escapar(m.material)} · ${escapar(m.color_nombre)}</p>
        <p class="precio">${soles(m.precio)}</p>
        <p class="dato">Para rostro: ${escapar((m.formas_comp || []).join(", ") || "sin dato")}</p>
        <div class="acciones">
          <button class="boton boton--mini boton--primario" data-probar-catalogo="${escapar(m.id)}">Probar</button>
          <button class="boton boton--mini" data-detalle-catalogo="${escapar(m.id)}">Detalle</button>
          <button class="boton boton--mini" data-favorito-catalogo="${escapar(m.id)}" aria-pressed="${guardada}">${guardada ? "★ Guardado" : "☆ Favorito"}</button>
        </div>
      </article>`;
  }).join("");
  contenedor.querySelectorAll("[data-probar-catalogo]").forEach((boton) => {
    boton.addEventListener("click", () => {
      if (!S.consentido) {
        aviso("Acepta el consentimiento antes de probar una montura con la cámara.", "error");
        irA("consentimiento");
        return;
      }
      abrirPrueba(boton.dataset.probarCatalogo);
    });
  });
  contenedor.querySelectorAll("[data-favorito-catalogo]").forEach((boton) => {
    boton.addEventListener("click", () =>
      alternarFavorito(boton.dataset.favoritoCatalogo, boton));
  });
  contenedor.querySelectorAll("[data-detalle-catalogo]").forEach((boton) => {
    boton.addEventListener("click", () =>
      abrirDetalle(boton.dataset.detalleCatalogo));
  });
}

$("form-filtros-catalogo").addEventListener("submit", (evento) => evento.preventDefault());
$("form-filtros-catalogo").addEventListener("change", renderCatalogo);
$("form-filtros-catalogo").addEventListener("input", renderCatalogo);
$("form-filtros-catalogo").addEventListener("reset", () => setTimeout(renderCatalogo, 0));
$("btn-volver-catalogo").addEventListener("click", () => {
  irA(S.forma ? "monturas" : (S.consentido ? "captura" : "consentimiento"));
});

let promesaCatalogoTodas = null;

/* Catálogo completo de todas las ópticas activas: el usuario puede probarse
 * cualquier montura disponible, no solo las que superaron el umbral. */
async function cargarCatalogoTodas() {
  if (S.catalogoTodas.length) return S.catalogoTodas;
  if (!promesaCatalogoTodas) {
    promesaCatalogoTodas = api("/api/monturas-disponibles")
      .then((respuesta) => {
        S.catalogoTodas = respuesta.monturas || [];
        return S.catalogoTodas;
      })
      .finally(() => { promesaCatalogoTodas = null; });
  }
  return promesaCatalogoTodas;
}

function monturasParaPrueba() {
  const lista = S.recomendaciones.map((r) => Object.assign({}, r.montura, {
    optica_nombre: r.optica_nombre || NOMBRE_OPTICA,
  }));
  for (const grupo of [S.catalogoTodas, S.monturas]) {
    for (const m of grupo) {
      if (m && m.disponible !== false && !lista.some((x) => x.id === m.id)) lista.push(m);
    }
  }
  for (const id of S.favoritos) {
    const m = monturaPorId(id);
    if (m && !lista.some((x) => x.id === m.id)) lista.push(m);
  }
  return lista;
}

function renderGaleriaPrueba(activo) {
  const contenedor = $("galeria-prueba");
  const lista = monturasParaPrueba();
  $("contador-probar").textContent = String(lista.length);
  if (!lista.length) {
    contenedor.innerHTML = '<p class="nota">Sin monturas disponibles.</p>';
    return;
  }
  contenedor.innerHTML = lista.map((m) => `
    <button type="button" class="galeria-prueba__item ${m.id === activo ? "activa" : ""}"
            data-elegir="${escapar(m.id)}">
      <span class="galeria-prueba__miniatura"><img src="${escapar(m.imagen)}" alt=""></span>
      <span class="galeria-prueba__texto">
        <strong>${escapar(m.marca)} ${escapar(m.modelo)}</strong>
        <small>${escapar(m.optica_nombre || NOMBRE_OPTICA)} · ${soles(m.precio)}</small>
      </span>
    </button>`).join("");
}

/* Acceso directo del prototipo (SPACE): probar sin pasar por el análisis. */
$("btn-probar-directo").addEventListener("click", async () => {
  if (!S.consentido) {
    aviso("Acepta primero el consentimiento para encender la cámara.", "error");
    return;
  }
  if (!S.monturas.length) {
    try {
      const catalogo = await api(`/api/catalogo/${OPTICA_ID}`);
      S.monturas = catalogo.monturas.filter((m) => m.disponible);
    } catch (error) {
      aviso("No se pudo cargar el catálogo: " + error.message, "error");
      return;
    }
  }
  if (!S.monturas.length) {
    aviso("Esta óptica no tiene monturas con stock para probar.", "error");
    return;
  }
  await abrirPrueba(S.monturas[0].id);
});

async function abrirPrueba(idMontura) {
  irA("prueba");
  reiniciarPanelVivo();
  await cargarCatalogoTodas().catch(() => {});
  const selector = $("selector-montura");
  const lista = monturasParaPrueba();
  renderGaleriaPrueba(idMontura);
  selector.innerHTML = lista
    .map((m) => `<option value="${escapar(m.id)}">${escapar(m.marca)} ${escapar(m.modelo)} · ${soles(m.precio)}</option>`)
    .join("");
  if (!lista.length) {
    selector.innerHTML = '<option value="">Sin monturas disponibles</option>';
  }
  const elegida = idMontura || (lista[0] && lista[0].id);
  if (elegida) selector.value = elegida;
  S.probador = new Probador($("canvas-prueba"));
  await seleccionarMonturaPrueba(elegida);
  await activarPrueba();
}

async function seleccionarMonturaPrueba(id) {
  if (!id) return;
  S.probando = id;
  const montura = monturaPorId(id) || await monturaDesdeCatalogo(id);
  if (!montura) return;
  S.monturaActual = montura;
  try {
    await cargarImagenMontura(montura.imagen);
  } catch (error) {
    aviso(error.message, "error");
  }
  $("hud-prueba-modelo").textContent = `${montura.marca} ${montura.modelo}`;
  pintarDetalleMontura(montura);
  document.querySelectorAll("#galeria-prueba .galeria-prueba__item").forEach((item) => {
    item.classList.toggle("activa", item.dataset.elegir === id);
  });
  const fila = S.recomendaciones.find((r) => r.montura.id === id);
  api("/api/eventos", {
    method: "POST",
    body: {
      id: `prueba-${S.sesionId}-${id}`,
      optica_id: montura.optica_id || OPTICA_ID, tipo: "prueba",
      sesion_id: S.sesionId, montura_id: id,
      recomendacion_id: fila ? S.eventoRecomendacion : null,
    },
  }).catch(() => {});
}

async function abrirDetalle(id) {
  let montura = monturaPorId(id);
  if (!montura) montura = await monturaDesdeCatalogo(id);
  if (!montura) {
    aviso("No se encontró la montura.", "error");
    return;
  }
  const fila = S.recomendaciones.find((r) => r.montura.id === id);
  const nombreOptica = (fila && fila.optica_nombre) || montura.optica_nombre || NOMBRE_OPTICA;
  const guardada = S.favoritos.has(id);
  $("titulo-detalle").textContent = `${montura.marca} ${montura.modelo}`;
  $("detalle-modal").innerHTML = `
    <div class="detalle-modal__imagen">
      <img src="${escapar(montura.imagen)}" alt="${escapar(montura.marca)} ${escapar(montura.modelo)}">
    </div>
    <div class="detalle-modal__datos">
      <p class="tarjeta-montura__optica">Óptica <strong>${escapar(nombreOptica)}</strong></p>
      <p class="precio">${soles(montura.precio)}</p>
      <p class="tarjeta-montura__meta">${escapar(montura.forma)} · ${escapar(montura.material)} · ${escapar(montura.color_nombre)}</p>
      <dl class="detalle-modal__medidas">
        <dt>Ancho total</dt><dd>${montura.ancho_tot_mm} mm</dd>
        <dt>Lente</dt><dd>${montura.ancho_lente_mm} × ${montura.alto_lente_mm} mm</dd>
        <dt>Puente</dt><dd>${montura.puente_mm} mm</dd>
        <dt>Unidades</dt><dd>${montura.stock} ${montura.stock <= 2 ? "(stock bajo)" : ""}</dd>
        <dt>Para rostro</dt><dd>${escapar((montura.formas_comp || []).join(", ") || "sin dato")}</dd>
      </dl>
      ${fila ? `<p class="motivo">${fila.puntaje} % de compatibilidad · ${escapar(fila.motivo)}</p>` : ""}
      <p class="nota">Simulación orientativa: no reproduce oclusión 3D ni reflejos reales.</p>
      <div class="acciones">
        <button class="boton boton--primario" id="btn-detalle-probar">Probar esta montura</button>
        <button class="boton boton--secundario" id="btn-detalle-favorito" aria-pressed="${guardada}">
          ${guardada ? "★ Guardado" : "☆ Favorito"}
        </button>
      </div>
    </div>`;
  abrirModal($("modal-detalle"));
  $("btn-detalle-probar").addEventListener("click", () => {
    cerrarModal($("modal-detalle"));
    if (!S.consentido) {
      aviso("Acepta el consentimiento antes de probar una montura con la cámara.", "error");
      irA("consentimiento");
      return;
    }
    abrirPrueba(id);
  });
  $("btn-detalle-favorito").addEventListener("click", (evento) => {
    alternarFavorito(id, evento.currentTarget);
  });
}

function pintarDetalleMontura(m) {
  const fila = S.recomendaciones.find((r) => r.montura.id === m.id);
  $("detalle-montura").innerHTML = `
    <h4>${escapar(m.marca)} ${escapar(m.modelo)}</h4>
    <p class="dato">${escapar(m.forma)} · ${escapar(m.material)} · ${escapar(m.color_nombre)}</p>
    <dl>
      <dt>Precio</dt><dd>${soles(m.precio)}</dd>
      <dt>Ancho total</dt><dd>${m.ancho_tot_mm} mm</dd>
      <dt>Lente</dt><dd>${m.ancho_lente_mm} × ${m.alto_lente_mm} mm</dd>
      <dt>Puente</dt><dd>${m.puente_mm} mm</dd>
      <dt>Stock</dt><dd>${m.stock} ${m.stock <= 2 ? "(bajo)" : ""}</dd>
      ${fila ? `<dt>Compatibilidad</dt><dd>${fila.puntaje} % · ${escapar(fila.motivo)}</dd>` : ""}
    </dl>
    <p class="nota">Simulación orientativa: no reproduce oclusión 3D ni reflejos reales.</p>
  `;
}

$("selector-montura").addEventListener("change", async (evento) => {
  await seleccionarMonturaPrueba(evento.target.value);
  if (S.modoPrueba === "foto") componerFotoPrueba();
});

$("galeria-prueba").addEventListener("click", async (evento) => {
  const boton = evento.target.closest("[data-elegir]");
  if (!boton) return;
  $("selector-montura").value = boton.dataset.elegir;
  await seleccionarMonturaPrueba(boton.dataset.elegir);
  if (S.modoPrueba === "foto") componerFotoPrueba();
});

async function activarPrueba() {
  const video = $("video-prueba");
  try {
    $("velo-prueba").hidden = false;
    $("velo-prueba").querySelector("p").textContent = "Activando cámara…";
    const pista = S.flujo && S.flujo.getVideoTracks
      ? S.flujo.getVideoTracks()[0] : null;
    if (!S.flujo || !pista || pista.readyState === "ended") {
      S.flujo = await iniciarCamara(video);
    } else {
      video.srcObject = S.flujo;
    }
    await video.play().catch(() => {});
    S.modoPrueba = "video";
    $("velo-prueba").hidden = true;
    await cargarModeloVideo();
    iniciarBuclePrueba();
    estadoBarra("Probador activo · mueve la cabeza", "ok");
  } catch (error) {
    $("velo-prueba").hidden = false;
    $("velo-prueba").querySelector("p").textContent =
      error.message + " Se usará la foto capturada como respaldo.";
    S.modoPrueba = "foto";
    if (S.fotoBitmap) componerFotoPrueba();
    if (S.clasificacion && S.colorInfo) {
      pintarPanelVivo(S.clasificacion, S.colorInfo, "foto capturada");
    }
  }
}

$("btn-activar-prueba").addEventListener("click", activarPrueba);

/* ------------------------------------------------------------------ */
/* Detalles en vivo del probador (cuadro superior)                     */
/* ------------------------------------------------------------------ */

const ANCHO_MUESTRA_VIVO = 480;

function reiniciarPanelVivo() {
  S.votosForma = [];
  S.fallosVivo = 0;
  S.vivoConRostro = false;
  S.ultimoVivo = 0;
  $("vivo-estado").textContent = "esperando cámara";
  $("vivo-estado").classList.remove("pildora--ok");
  $("vivo-forma").textContent = "—";
  $("vivo-paleta").innerHTML = "";
}

/* Lienzo reducido con el frame actual, sin espejo: así las coordenadas
 * normalizadas de los landmarks caen sobre los píxeles correctos. */
function lienzoMuestraVivo(video) {
  const anchoVideo = video.videoWidth || 640;
  const altoVideo = video.videoHeight || 480;
  const ancho = ANCHO_MUESTRA_VIVO;
  const alto = Math.max(1, Math.round(ancho * altoVideo / anchoVideo));
  if (!S.lienzoVivo) {
    S.lienzoVivo = document.createElement("canvas");
    S.lienzoVivo.width = ancho;
    S.lienzoVivo.height = alto;
  }
  const lienzo = S.lienzoVivo;
  if (lienzo.width !== ancho || lienzo.height !== alto) {
    lienzo.width = ancho;
    lienzo.height = alto;
  }
  lienzo.getContext("2d", { willReadFrequently: true })
    .drawImage(video, 0, 0, ancho, alto);
  return lienzo;
}

function formaMasVotada() {
  const conteo = new Map();
  for (const forma of S.votosForma) {
    conteo.set(forma, (conteo.get(forma) || 0) + 1);
  }
  let ganadora = S.votosForma[S.votosForma.length - 1];
  let maximo = 0;
  for (const [forma, votos] of conteo) {
    if (votos >= maximo) { ganadora = forma; maximo = votos; }
  }
  return ganadora;
}

function actualizarPanelVivo(rostro, video) {
  const ancho = video.videoWidth || 640;
  const alto = video.videoHeight || 480;
  let clasificacion = null;
  let color = null;
  try {
    clasificacion = clasificarForma(rostro, ancho, alto);
    S.votosForma.push(clasificacion.forma);
    while (S.votosForma.length > 4) S.votosForma.shift();
  } catch (error) {
    clasificacion = null;
  }
  try {
    color = analizarColor(lienzoMuestraVivo(video), rostro);
  } catch (error) {
    color = null;
  }
  S.vivoConRostro = true;
  pintarPanelVivo(clasificacion, color, "en vivo");
}

function pintarPanelVivo(clasificacion, color, estado) {
  const pildora = $("vivo-estado");
  pildora.textContent = estado;
  pildora.classList.toggle("pildora--ok", estado === "en vivo");

  if (clasificacion) {
    const forma = S.votosForma.length ? formaMasVotada() : clasificacion.forma;
    $("vivo-forma").textContent = clasificacion.forma === forma
      ? clasificacion.etiqueta
      : (forma === "corazon" ? "corazón" : forma);
  }

  if (!color || !color.suficiente) {
    $("vivo-paleta").innerHTML = "";
    return;
  }
  $("vivo-paleta").innerHTML = color.paleta
    .map((c) => `<div class="paleta__muestra" style="background:${c.hex}" title="${escapar(c.nombre)}"></div>`)
    .join("");
}

function sinRostroEnVivo() {
  S.vivoConRostro = false;
  S.votosForma = [];
  $("vivo-estado").textContent = "sin rostro";
  $("vivo-estado").classList.remove("pildora--ok");
  $("vivo-forma").textContent = "—";
  $("vivo-paleta").innerHTML = "";
}

function iniciarBuclePrueba() {
  const video = $("video-prueba");
  cancelAnimationFrame(S.loopPrueba);
  const iterar = async (ts) => {
    if (S.paso !== "prueba" || S.modoPrueba !== "video") return;
    S.loopPrueba = requestAnimationFrame(iterar);
    if (ts - (S.ultimoFramePrueba || 0) < 50) return;
    S.ultimoFramePrueba = ts;
    if (S.detectandoPrueba) return;
    S.detectandoPrueba = true;
    try {
      const rostros = await detectarEnVideo(video);
      const rostro = rostros.length === 1 ? rostros[0] : null;
      const imagen = S.monturaActual
        ? S.imagenes.get(S.monturaActual.imagen) : null;
      S.probador.componer({
        fuente: video,
        landmarks: rostro,
        imagen,
        espejo: true,
        mostrarMalla: S.probador.mostrarMalla,
      });
      $("hud-prueba-fps").textContent =
        rostro ? "tracking activo" : "sin rostro · montura oculta";
      $("hud-prueba-escala").textContent = `escala ${S.probador.escala.toFixed(2)}×`;
      if (rostro) {
        S.fallosVivo = 0;
        const ahora = performance.now();
        if (ahora - S.ultimoVivo > 500) {
          S.ultimoVivo = ahora;
          actualizarPanelVivo(rostro, video);
        }
      } else if (S.vivoConRostro) {
        S.fallosVivo += 1;
        if (S.fallosVivo > 10) sinRostroEnVivo();
      }
    } catch (error) {
      console.error(error);
    } finally {
      S.detectandoPrueba = false;
    }
  };
  S.loopPrueba = requestAnimationFrame(iterar);
}

function componerFotoPrueba() {
  if (!S.fotoBitmap || !S.probador) return;
  const imagen = S.monturaActual ? S.imagenes.get(S.monturaActual.imagen) : null;
  S.probador.componer({
    fuente: S.fotoBitmap,
    landmarks: S.rostroFoto,
    imagen,
    espejo: false,
    mostrarMalla: S.probador.mostrarMalla,
  });
}

function apagarPrueba() {
  cancelAnimationFrame(S.loopPrueba);
  S.loopPrueba = null;
  if (S.modoPrueba === "video") {
    // El flujo se mantiene para volver a la captura sin pedir permiso otra vez.
  }
}

$("btn-izquierda").addEventListener("click", () => ajustar(-0.03, 0));
$("btn-derecha").addEventListener("click", () => ajustar(0.03, 0));
$("btn-arriba").addEventListener("click", () => ajustar(0, -0.03));
$("btn-abajo").addEventListener("click", () => ajustar(0, 0.03));
$("btn-menos").addEventListener("click", () => ajustarEscala(-0.05));
$("btn-mas").addEventListener("click", () => ajustarEscala(0.05));
$("btn-reset").addEventListener("click", () => {
  S.probador?.reiniciarAjuste();
  aviso("Ajuste de la montura restablecido.");
});

function ajustar(dx, dy) {
  if (!S.probador) return;
  S.probador.ajustar(0, dx, dy);
  if (S.modoPrueba === "foto") componerFotoPrueba();
}

function ajustarEscala(delta) {
  if (!S.probador) return;
  S.probador.ajustar(delta, 0, 0);
  $("hud-prueba-escala").textContent = `escala ${S.probador.escala.toFixed(2)}×`;
  if (S.modoPrueba === "foto") componerFotoPrueba();
}

$("btn-toggle-malla-prueba").addEventListener("click", () => {
  if (!S.probador) return;
  S.probador.mostrarMalla = !S.probador.mostrarMalla;
  $("btn-toggle-malla-prueba").textContent =
    S.probador.mostrarMalla ? "Ocultar malla" : "Malla";
  if (S.modoPrueba === "foto") componerFotoPrueba();
});

/* Tomar foto desde la vista en vivo: congela el frame actual y lo deja
 * listo para analizar en el paso de captura, igual que «Capturar foto». */
$("btn-capturar-prueba").addEventListener("click", async () => {
  const video = $("video-prueba");
  if (S.modoPrueba === "video" && video.videoWidth) {
    const lienzo = document.createElement("canvas");
    lienzo.width = video.videoWidth;
    lienzo.height = video.videoHeight;
    lienzo.getContext("2d").drawImage(video, 0, 0);
    apagarPrueba();
    await usarFoto(lienzo, { origen: "prueba" });
    irA("captura");
    return;
  }
  if (S.fotoBitmap) {
    irA("captura");
    aviso("Ya tienes una foto capturada: pulsa «Analizar foto».");
    return;
  }
  aviso("Activa la cámara para tomar una foto.", "error");
});

$("btn-descargar").addEventListener("click", async () => {
  if (!S.probador) return;
  try {
    const nombre = `optivision-${S.probando || "montura"}-${Date.now()}.png`;
    await S.probador.exportar(nombre);
    aviso("PNG descargado con la composición actual.");
  } catch (error) {
    aviso(error.message, "error");
  }
});

/* ------------------------------------------------------------------ */
/* Ciclo de vida                                                       */
/* ------------------------------------------------------------------ */

window.addEventListener("pagehide", () => {
  detenerCamara(S.flujo, $("video"));
  detenerCamara(S.flujo, $("video-prueba"));
});

document.addEventListener("visibilitychange", () => {
  if (document.hidden && S.camaraActiva) apagarCamara();
});

let focoPrevioModal = null;

function modalAbierto() {
  return [...document.querySelectorAll(".modal")].find((modal) => !modal.hidden);
}

function abrirModal(modal) {
  focoPrevioModal = document.activeElement;
  modal.hidden = false;
  const foco = modal.querySelector("[data-foco-inicial], .modal__cabecera button, button, a[href], input, select");
  if (foco) foco.focus();
}

function cerrarModal(modal) {
  if (!modal) return;
  modal.hidden = true;
  if (focoPrevioModal && document.contains(focoPrevioModal)) focoPrevioModal.focus();
  focoPrevioModal = null;
}

document.querySelectorAll(".modal").forEach((modal) => {
  modal.addEventListener("click", (evento) => {
    if (evento.target === modal) cerrarModal(modal);
  });
});

document.addEventListener("keydown", (evento) => {
  const modal = modalAbierto();
  if (!modal) return;
  if (evento.key === "Escape") {
    evento.preventDefault();
    cerrarModal(modal);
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

/* Arranque */
irA("consentimiento");
prepararModelo();
