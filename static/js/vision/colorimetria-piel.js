/* Colorimetría orientativa: mediana RGB de cinco parches de piel.
 *
 * Puntos: 205 y 425 (mejillas), 151 (puente nasal), 109 y 338 (laterales).
 * Se excluyen muestras saturadas o casi negras (oclusión/sombra).
 * Las reglas RGB NO son colorimetría profesional: muestran una aproximación
 * y siempre se ofrecen ajuste manual y advertencia.
 */

const PARCHES = [
  { indice: 205, nombre: "mejilla izquierda" },
  { indice: 425, nombre: "mejilla derecha" },
  { indice: 151, nombre: "puente nasal" },
  { indice: 109, nombre: "sien" },
  { indice: 338, nombre: "sien opuesta" },
];

export const PALETAS = {
  calida: [
    { nombre: "terracota", hex: "#8C4A2F" },
    { nombre: "teja", hex: "#C86F4A" },
    { nombre: "arena", hex: "#E3A77B" },
    { nombre: "marfil", hex: "#F2D3B3" },
    { nombre: "oliva", hex: "#6B5B3E" },
  ],
  fria: [
    { nombre: "vino", hex: "#5B3B4A" },
    { nombre: "malva", hex: "#8E5D74" },
    { nombre: "rosa polvo", hex: "#C08C9B" },
    { nombre: "lila", hex: "#D9B7C1" },
    { nombre: "azul acero", hex: "#2E4A6B" },
  ],
  neutra: [
    { nombre: "grafito", hex: "#3A4A4A" },
    { nombre: "taupe", hex: "#6B5B4D" },
    { nombre: "caqui", hex: "#8E7B63" },
    { nombre: "arena", hex: "#B39C7D" },
    { nombre: "perla", hex: "#D6C4A8" },
  ],
};

function mediana(valores) {
  const orden = [...valores].sort((a, b) => a - b);
  const medio = Math.floor(orden.length / 2);
  return orden.length % 2 ? orden[medio] : (orden[medio - 1] + orden[medio]) / 2;
}

function muestrear(ctx, x, y, radio = 4) {
  const x0 = Math.max(0, Math.round(x - radio));
  const y0 = Math.max(0, Math.round(y - radio));
  const lado = radio * 2 + 1;
  const datos = ctx.getImageData(x0, y0, lado, lado).data;
  const rojos = [], verdes = [], azules = [];
  for (let i = 0; i < datos.length; i += 4) {
    const r = datos[i], g = datos[i + 1], b = datos[i + 2];
    const maximo = Math.max(r, g, b), minimo = Math.min(r, g, b);
    // Descarta píxeles casi negros (sombra) o saturados (fondo/luz quemada).
    if (maximo < 24 || minimo > 250 || maximo - minimo > 150) continue;
    rojos.push(r); verdes.push(g); azules.push(b);
  }
  if (!rojos.length) return null;
  return { r: mediana(rojos), g: mediana(verdes), b: mediana(azules) };
}

function clasificarSubtono(r, g, b) {
  const calidez = r - b;
  const proporcion = r / (b || 1);
  if (calidez >= 26 || proporcion >= 1.35) {
    return { familia: "calida", etiqueta: "cálido", regla: "R−B ≥ 26" };
  }
  if (calidez <= 6 && proporcion <= 1.12) {
    return { familia: "fria", etiqueta: "frío", regla: "R−B ≤ 6" };
  }
  return { familia: "neutra", etiqueta: "neutro", regla: "valores intermedios" };
}

function clasificarTono(luminancia) {
  if (luminancia >= 168) return "claro";
  if (luminancia >= 108) return "medio";
  return "oscuro";
}

export function analizarColor(canvas, landmarks) {
  if (!canvas || !landmarks) throw new Error("Faltan datos para la colorimetría.");
  const ctx = canvas.getContext("2d", { willReadFrequently: true });
  const ancho = canvas.width;
  const alto = canvas.height;
  const muestras = [];

  for (const parche of PARCHES) {
    const punto = landmarks[parche.indice];
    if (!punto) continue;
    const muestra = muestrear(ctx, punto.x * ancho, punto.y * alto);
    if (muestra) muestras.push(Object.assign({ nombre: parche.nombre }, muestra));
  }
  if (muestras.length < 2) {
    return {
      suficiente: false,
      mensaje: "No se pudo muestrear piel suficiente; repite la foto con más luz.",
      muestras,
    };
  }

  const r = mediana(muestras.map((m) => m.r));
  const g = mediana(muestras.map((m) => m.g));
  const b = mediana(muestras.map((m) => m.b));
  const luminancia = 0.2126 * r + 0.7152 * g + 0.0722 * b;
  const subtono = clasificarSubtono(r, g, b);
  const tono = clasificarTono(luminancia);

  return {
    suficiente: true,
    rgb: { r: Math.round(r), g: Math.round(g), b: Math.round(b) },
    hex: "#" + [r, g, b].map((v) => Math.round(v).toString(16).padStart(2, "0")).join(""),
    luminancia: Math.round(luminancia),
    tono,
    subtono: subtono.familia,
    subtonoEtiqueta: subtono.etiqueta,
    reglaSubtono: subtono.regla,
    paleta: PALETAS[subtono.familia],
    muestras,
    luzSuficiente: luminancia >= 70,
    aviso: "Muestreo RGB aproximado; la iluminación altera el color real de la piel.",
  };
}

/* Luminancia media sobre la caja del rostro, para validar iluminación. */
export function luminanciaRostro(canvas, landmarks) {
  if (!canvas || !landmarks) return null;
  const ctx = canvas.getContext("2d", { willReadFrequently: true });
  let suma = 0, cuenta = 0;
  for (const indice of [10, 152, 234, 454, 205, 425]) {
    const punto = landmarks[indice];
    if (!punto) continue;
    const x = Math.min(canvas.width - 9, Math.max(0, punto.x * canvas.width - 4));
    const y = Math.min(canvas.height - 9, Math.max(0, punto.y * canvas.height - 4));
    const datos = ctx.getImageData(Math.round(x), Math.round(y), 9, 9).data;
    for (let i = 0; i < datos.length; i += 4) {
      suma += 0.2126 * datos[i] + 0.7152 * datos[i + 1] + 0.0722 * datos[i + 2];
      cuenta += 1;
    }
  }
  return cuenta ? suma / cuenta : null;
}
