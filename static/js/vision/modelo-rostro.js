/* Carga única del Face Landmarker local (MediaPipe Tasks Vision 0.10.14).
 * Todo se sirve desde /static: sin CDN ni envío de frames a servidores externos.
 */

const BUNDLE = "/static/vendor/mediapipe/vision_bundle.mjs";
const WASM = "/static/vendor/mediapipe/wasm";
const MODELO = "/static/models/face_landmarker.task";

let videoLandmarker = null;
let imagenLandmarker = null;
let promesaVideo = null;
let promesaImagen = null;
let ultimoTimestamp = 0;

export const estadoModelo = {
  cargado: false,
  error: null,
  delegado: null,
  detecciones: 0,
};

async function crear(runningMode, delegado) {
  const modulo = await import(BUNDLE);
  const fileset = await modulo.FilesetResolver.forVisionTasks(WASM);
  return modulo.FaceLandmarker.createFromOptions(fileset, {
    baseOptions: { modelAssetPath: MODELO, delegate: delegado },
    runningMode,
    numFaces: 2,
    minFaceDetectionConfidence: 0.5,
    minFacePresenceConfidence: 0.5,
    minTrackingConfidence: 0.5,
    outputFaceBlendshapes: false,
    outputFacialTransformationMatrixes: false,
  });
}

async function crearConFallback(runningMode) {
  try {
    const instancia = await crear(runningMode, "GPU");
    estadoModelo.delegado = "GPU";
    return instancia;
  } catch (errorGpu) {
    console.warn("MediaPipe GPU no disponible, se usa CPU:", errorGpu);
    const instancia = await crear(runningMode, "CPU");
    estadoModelo.delegado = "CPU";
    return instancia;
  }
}

export async function cargarModeloVideo() {
  if (videoLandmarker) return videoLandmarker;
  if (promesaVideo) return promesaVideo;
  promesaVideo = (async () => {
    try {
      videoLandmarker = await crearConFallback("VIDEO");
      estadoModelo.cargado = true;
      estadoModelo.error = null;
      console.info("Face Landmarker listo · delegado " + estadoModelo.delegado);
      return videoLandmarker;
    } catch (error) {
      estadoModelo.error = error;
      promesaVideo = null;
      throw new Error(
        "No se pudo cargar el modelo local de MediaPipe. " +
        "Ejecuta: python scripts/setup_assets.py"
      );
    }
  })();
  return promesaVideo;
}

export async function cargarModeloImagen() {
  if (imagenLandmarker) return imagenLandmarker;
  if (promesaImagen) return promesaImagen;
  promesaImagen = (async () => {
    try {
      imagenLandmarker = await crearConFallback("IMAGE");
      return imagenLandmarker;
    } catch (error) {
      estadoModelo.error = error;
      promesaImagen = null;
      throw new Error("No se pudo cargar el modelo local para fotos.");
    }
  })();
  return promesaImagen;
}

export async function detectarEnVideo(video) {
  const landmarker = await cargarModeloVideo();
  if (!video || video.readyState < 2 || !video.videoWidth) return null;
  ultimoTimestamp = Math.max(ultimoTimestamp + 1, Math.round(performance.now()));
  const resultado = landmarker.detectForVideo(video, ultimoTimestamp);
  estadoModelo.detecciones += 1;
  return resultado.faceLandmarks || [];
}

export async function detectarEnImagen(fuente) {
  const landmarker = await cargarModeloImagen();
  const resultado = landmarker.detect(fuente);
  return resultado.faceLandmarks || [];
}

export function reiniciarTimestamps() {
  ultimoTimestamp = 0;
}
