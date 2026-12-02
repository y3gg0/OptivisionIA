/* Probador virtual: composición en Canvas 2D con espejo aplicado una sola vez.
 *
 * El video y el overlay se dibujan en el mismo sistema de coordenadas:
 * un único ctx.setTransform(-1,0,0,1,ancho,0) refleja ambos.
 * Suavizado exponencial (alpha 0.35) en posición, escala y ángulo; los ángulos
 * se interpolan por el camino corto y el estado se reinicia al recuperar rostro.
 */

import { anclaRostro, distancia } from "./geometria-rostro.js";

const ALPHA = 0.35;

/* Ajuste inicial del probador: parte del ajuste previo (offsetY 0.09, escala
 * 1.22) y le suma 3 pulsaciones de ▼ (0.03 cada una) y 2 de + (0.05 cada una),
 * es decir 0.09 + 0.09 y 1.22 + 0.10. El botón ⟲ devuelve a este mismo estado
 * y el HUD muestra la escala resultante. */
const ESCALA_INICIAL = 1.32;
const OFFSET_Y_INICIAL = 0.18;

/* Equivalente a _recortar_transparencia del prototipo: el centro del PNG debe
 * ser el centro visual de la montura, no el del lienzo original. Se cachea por
 * imagen para no recorrer píxeles en cada fotograma. */
const _recortes = new WeakMap();

export function recortarTransparente(fuente) {
  if (!fuente || !fuente.width || !fuente.height) return fuente;
  if (_recortes.has(fuente)) return _recortes.get(fuente);
  let resultado = fuente;
  try {
    const lienzo = document.createElement("canvas");
    lienzo.width = fuente.width;
    lienzo.height = fuente.height;
    const ctx = lienzo.getContext("2d", { willReadFrequently: true });
    ctx.drawImage(fuente, 0, 0);
    const { data } = ctx.getImageData(0, 0, lienzo.width, lienzo.height);
    let minX = lienzo.width, minY = lienzo.height, maxX = -1, maxY = -1;
    for (let y = 0; y < lienzo.height; y += 1) {
      const fila = y * lienzo.width * 4;
      for (let x = 0; x < lienzo.width; x += 1) {
        if (data[fila + x * 4 + 3] > 12) {
          if (x < minX) minX = x;
          if (x > maxX) maxX = x;
          if (y < minY) minY = y;
          if (y > maxY) maxY = y;
        }
      }
    }
    if (maxX > minX && maxY > minY) {
      const ancho = maxX - minX + 1;
      const alto = maxY - minY + 1;
      const recorte = document.createElement("canvas");
      recorte.width = ancho;
      recorte.height = alto;
      recorte.getContext("2d").drawImage(
        lienzo, minX, minY, ancho, alto, 0, 0, ancho, alto
      );
      resultado = recorte;
    }
  } catch (error) {
    console.warn("No se pudo recortar el PNG de la montura:", error);
    resultado = fuente;
  }
  _recortes.set(fuente, resultado);
  return resultado;
}

function cortoAngulo(actual, objetivo) {
  let diferencia = objetivo - actual;
  while (diferencia > Math.PI) diferencia -= Math.PI * 2;
  while (diferencia < -Math.PI) diferencia += Math.PI * 2;
  return actual + diferencia * ALPHA;
}

export class Probador {
  constructor(canvas) {
    this.canvas = canvas;
    this.ctx = canvas.getContext("2d");
    this.estado = null;
    this.escala = ESCALA_INICIAL;
    this.offsetX = 0;
    this.offsetY = OFFSET_Y_INICIAL;
    this.mostrarMalla = false;
  }

  reiniciarAjuste() {
    this.escala = ESCALA_INICIAL;
    this.offsetX = 0;
    this.offsetY = OFFSET_Y_INICIAL;
    this.estado = null;
  }

  reiniciarSuavizado() {
    this.estado = null;
  }

  ajustar(deltaEscala, dx, dy) {
    this.escala = Math.min(1.8, Math.max(0.5, this.escala + deltaEscala));
    this.offsetX = Math.min(1.2, Math.max(-1.2, this.offsetX + dx));
    this.offsetY = Math.min(1.2, Math.max(-1.2, this.offsetY + dy));
  }

  _dimensiones(fuente) {
    const ancho = fuente.videoWidth || fuente.width || 0;
    const alto = fuente.videoHeight || fuente.height || 0;
    return { ancho, alto };
  }

  /**
   * Dibuja una composición completa.
   * @param {object} opciones
   *   fuente, landmarks, imagen (HTMLImageElement), espejo (bool),
   *   mostrarMalla (bool), soloOverlay (bool), fondo (bool)
   */
  componer(opciones) {
    const {
      fuente, landmarks, imagen, espejo = false, mostrarMalla = this.mostrarMalla,
      fondo = true,
    } = opciones;
    const { ancho, alto } = this._dimensiones(fuente);
    if (!ancho || !alto) return;

    if (this.canvas.width !== ancho || this.canvas.height !== alto) {
      this.canvas.width = ancho;
      this.canvas.height = alto;
    }
    const ctx = this.ctx;
    ctx.setTransform(1, 0, 0, 1, 0, 0);
    ctx.clearRect(0, 0, ancho, alto);

    ctx.save();
    if (espejo) ctx.setTransform(-1, 0, 0, 1, ancho, 0);
    if (fondo) ctx.drawImage(fuente, 0, 0, ancho, alto);

    if (landmarks && landmarks.length >= 468) {
      const bruto = anclaRostro(landmarks, ancho, alto);
      const objetivo = {
        x: bruto.x + this.offsetX * bruto.anchoOjos,
        y: bruto.y + this.offsetY * bruto.anchoOjos,
        ancho: 1.14 * bruto.anchoOjos * this.escala,
        angulo: bruto.angulo,
      };
      if (!this.estado) {
        this.estado = Object.assign({}, objetivo);
      } else {
        this.estado.x += (objetivo.x - this.estado.x) * ALPHA;
        this.estado.y += (objetivo.y - this.estado.y) * ALPHA;
        this.estado.ancho += (objetivo.ancho - this.estado.ancho) * ALPHA;
        this.estado.angulo = cortoAngulo(this.estado.angulo, objetivo.angulo);
      }

      if (imagen && imagen.complete !== false) {
        // Igual que el prototipo: se dibuja el PNG recortado, de modo que el
        // centro de la imagen coincida con el puente sobre la línea de los iris.
        const pieza = recortarTransparente(imagen);
        const altoImagen = this.estado.ancho * (pieza.height / pieza.width);
        ctx.save();
        ctx.translate(this.estado.x, this.estado.y);
        ctx.rotate(this.estado.angulo);
        ctx.imageSmoothingQuality = "high";
        ctx.drawImage(
          pieza,
          -this.estado.ancho / 2,
          -altoImagen / 2,
          this.estado.ancho,
          altoImagen
        );
        ctx.restore();
      }

      if (mostrarMalla) dibujarMalla(ctx, landmarks, ancho, alto);
    } else {
      this.estado = null;
    }
    ctx.restore();

    if (mostrarMalla) dibujarEtiquetasMalla(ctx, landmarks, ancho, alto, espejo);
  }

  /** Exporta la composición actual; nunca inventa una imagen si no hay vídeo. */
  async exportar(nombre = "optivision.png") {
    if (!this.canvas.width) throw new Error("El visor aún no tiene imagen para exportar.");
    const blob = await new Promise((resolver, rechazar) => {
      this.canvas.toBlob((resultado) => {
        if (resultado) resolver(resultado);
        else rechazar(new Error("No se pudo generar el PNG."));
      }, "image/png");
    });
    const url = URL.createObjectURL(blob);
    const enlace = document.createElement("a");
    enlace.href = url;
    enlace.download = nombre;
    document.body.appendChild(enlace);
    enlace.click();
    enlace.remove();
    setTimeout(() => URL.revokeObjectURL(url), 5000);
    return blob;
  }
}

export function dibujarMalla(ctx, landmarks, ancho, alto) {
  ctx.save();
  ctx.fillStyle = "rgba(102, 225, 206, 0.42)";
  for (let i = 0; i < landmarks.length; i += 1) {
    const punto = landmarks[i];
    const x = punto.x * ancho;
    const y = punto.y * alto;
    ctx.fillRect(x - 1, y - 1, 2, 2);
  }
  ctx.restore();
}

export function dibujarEtiquetasMalla(ctx, landmarks, ancho, alto, espejo) {
  if (!landmarks) return;
  ctx.save();
  const mapa = (indice, color, radio) => {
    const punto = landmarks[indice];
    if (!punto) return;
    const x = (espejo ? 1 - punto.x : punto.x) * ancho;
    const y = punto.y * alto;
    ctx.beginPath();
    ctx.arc(x, y, radio, 0, Math.PI * 2);
    ctx.fillStyle = color;
    ctx.fill();
    ctx.lineWidth = 2;
    ctx.strokeStyle = "rgba(37, 36, 30, 0.85)";
    ctx.stroke();
  };
  // Iris 468/473 si existen; si no, centros oculares.
  if (landmarks[468] && landmarks[473]) {
    mapa(468, "#F3F2EE", 5);
    mapa(473, "#F3F2EE", 5);
  } else {
    mapa(159, "#F3F2EE", 5);
    mapa(386, "#F3F2EE", 5);
  }
  mapa(33, "#CFCABC", 3.5);
  mapa(263, "#CFCABC", 3.5);
  mapa(10, "rgba(255,255,255,0.8)", 3);
  mapa(152, "rgba(255,255,255,0.8)", 3);
  ctx.restore();
}

export function dibujarLandmarksEnCanvas(canvas, fuente, landmarks) {
  const ancho = fuente.videoWidth || fuente.width;
  const alto = fuente.videoHeight || fuente.height;
  if (canvas.width !== ancho || canvas.height !== alto) {
    canvas.width = ancho;
    canvas.height = alto;
  }
  const ctx = canvas.getContext("2d");
  ctx.clearRect(0, 0, ancho, alto);
  if (!landmarks) return;
  dibujarMalla(ctx, landmarks, ancho, alto);
  dibujarEtiquetasMalla(ctx, landmarks, ancho, alto, false);
}

export function distanciaOjos(landmarks, ancho, alto) {
  if (!landmarks) return 0;
  return distancia(landmarks[33], landmarks[263], ancho, alto);
}
