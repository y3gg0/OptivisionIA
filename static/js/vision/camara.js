/* Cámara local, validación de archivos y heurísticas de calidad. */

export const LIMITE_FOTO = 10 * 1024 * 1024;

export function mensajeErrorCamara(error) {
  const nombre = error && error.name;
  if (nombre === "NotAllowedError" || nombre === "SecurityError") {
    return "Permiso de cámara rechazado. Puedes subir una foto en su lugar.";
  }
  if (nombre === "NotFoundError" || nombre === "DevicesNotFoundError") {
    return "No se encontró ninguna cámara en este equipo.";
  }
  if (nombre === "NotReadableError" || nombre === "TrackStartError") {
    return "La cámara está ocupada por otra aplicación.";
  }
  if (nombre === "OverconstrainedError") {
    return "La cámara no admite la resolución solicitada.";
  }
  return "No se pudo iniciar la cámara: " + (error && error.message ? error.message : "error desconocido");
}

export async function iniciarCamara(video) {
  if (!navigator.mediaDevices || !navigator.mediaDevices.getUserMedia) {
    throw new Error("Este navegador no expone getUserMedia. Usa Chrome o Safari reciente.");
  }
  if (!window.isSecureContext) {
    throw new Error(
      "La cámara requiere un contexto seguro (localhost o HTTPS). " +
      "Abrir por IP en HTTP no habilita la cámara."
    );
  }
  const restricciones = {
    video: { facingMode: "user", width: { ideal: 1280 }, height: { ideal: 720 } },
    audio: false,
  };
  let flujo;
  try {
    flujo = await navigator.mediaDevices.getUserMedia(restricciones);
  } catch (error) {
    if (error.name === "OverconstrainedError") {
      flujo = await navigator.mediaDevices.getUserMedia({
        video: { facingMode: "user" }, audio: false,
      });
    } else {
      throw new Error(mensajeErrorCamara(error));
    }
  }
  video.srcObject = flujo;
  await new Promise((resolver) => {
    if (video.readyState >= 2) return resolver();
    video.onloadedmetadata = () => resolver();
  });
  await video.play().catch(() => {});
  return flujo;
}

export function detenerCamara(flujo, video) {
  if (flujo) {
    flujo.getTracks().forEach((pista) => pista.stop());
  }
  if (video) {
    video.srcObject = null;
  }
}

export function resolucion(video) {
  const ancho = video.videoWidth || 0;
  const alto = video.videoHeight || 0;
  // PPP de pantalla: aproximación del navegador (no es el DPI del sensor).
  const ppp = Math.round(96 * (window.devicePixelRatio || 1));
  return { ancho, alto, ppp };
}

export async function cargarFoto(archivo) {
  if (!archivo) throw new Error("No se seleccionó ningún archivo.");
  if (!["image/jpeg", "image/png"].includes(archivo.type)) {
    throw new Error("Formato no admitido. Usa JPG o PNG.");
  }
  if (archivo.size > LIMITE_FOTO) {
    throw new Error("La imagen supera 10 MB. Reduce su tamaño e inténtalo de nuevo.");
  }
  let mapa;
  try {
    // createImageBitmap aplica la orientación EXIF automaticamente en Chrome.
    mapa = await createImageBitmap(archivo, { imageOrientation: "from-image" });
  } catch (error) {
    throw new Error("El archivo no se pudo decodificar como imagen válida.");
  }
  const maximo = 1600;
  const escala = Math.min(1, maximo / Math.max(mapa.width, mapa.height));
  const ancho = Math.round(mapa.width * escala);
  const alto = Math.round(mapa.height * escala);
  const lienzo = document.createElement("canvas");
  lienzo.width = ancho;
  lienzo.height = alto;
  lienzo.getContext("2d").drawImage(mapa, 0, 0, ancho, alto);
  mapa.close?.();
  return { canvas: lienzo, ancho, alto, bytes: archivo.size, nombre: archivo.name };
}

export function nitidez(canvas) {
  // Varianza del laplaciano sobre una copia de 320 px de ancho.
  const escala = Math.min(1, 320 / canvas.width);
  const ancho = Math.max(32, Math.round(canvas.width * escala));
  const alto = Math.max(32, Math.round(canvas.height * escala));
  const copia = document.createElement("canvas");
  copia.width = ancho;
  copia.height = alto;
  const ctx = copia.getContext("2d", { willReadFrequently: true });
  ctx.drawImage(canvas, 0, 0, ancho, alto);
  const datos = ctx.getImageData(0, 0, ancho, alto).data;
  const gris = new Float32Array(ancho * alto);
  for (let i = 0, j = 0; i < datos.length; i += 4, j += 1) {
    gris[j] = 0.299 * datos[i] + 0.587 * datos[i + 1] + 0.114 * datos[i + 2];
  }
  let suma = 0, sumaCuadrados = 0, cuenta = 0;
  for (let y = 1; y < alto - 1; y += 1) {
    for (let x = 1; x < ancho - 1; x += 1) {
      const i = y * ancho + x;
      const valor = (
        4 * gris[i] - gris[i - 1] - gris[i + 1] - gris[i - ancho] - gris[i + ancho]
      );
      suma += valor;
      sumaCuadrados += valor * valor;
      cuenta += 1;
    }
  }
  if (!cuenta) return 0;
  const media = suma / cuenta;
  return sumaCuadrados / cuenta - media * media;
}

export function calidadNitidez(valor) {
  // Umbrales calibrados sobre la copia de 320 px: <4 insuficiente, <14 aceptable.
  if (valor < 4) return { nivel: "insuficiente", texto: "imagen borrosa o muy oscura" };
  if (valor < 14) return { nivel: "aceptable", texto: "nitidez aceptable" };
  return { nivel: "buena", texto: "nitidez buena" };
}

export function areaRostro(landmarks, ancho, alto) {
  let minX = 1, minY = 1, maxX = 0, maxY = 0;
  for (const punto of landmarks) {
    if (punto.x < minX) minX = punto.x;
    if (punto.y < minY) minY = punto.y;
    if (punto.x > maxX) maxX = punto.x;
    if (punto.y > maxY) maxY = punto.y;
  }
  const area = (maxX - minX) * (maxY - minY);
  return { relativa: area, ancho: (maxX - minX) * ancho, alto: (maxY - minY) * alto };
}
