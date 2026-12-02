/* Geometría facial: proporciones y clasificación en seis formas.
 *
 * Puntos usados (MediaPipe Face Landmarker, 468 puntos):
 *   10 frente · 152 mentón · 234/454 sienes-pómulos · 127/356 frente
 *   172/397 mandíbula · 33/263 esquinas externas de ojos · 133/362 internas
 *
 * Orden de reglas documentado (la primera que coincide gana):
 *   1. oblongo   → rostro claramente más largo que ancho
 *   2. diamante  → frente y mandíbula estrechas frente a pómulos
 *   3. cuadrado  → mandíbula ancha y tercio inferior marcado
 *   4. corazón   → frente notablemente más ancha que la mandíbula
 *   5. redondo   → proporciones cortas y anchas con mandíbula suave
 *   6. ovalado   → caso base
 * Los umbrales son heurísticos de demo, no medidas antropométricas.
 */

export const UMBRALES = {
  oblongo: 0.64,
  redondoLargo: 0.78,
  redondoMandibula: 0.82,
  cuadradoLargo: 0.72,
  cuadradoMandibula: 0.84,
  cuadradoFrente: 0.86,
  diamanteFrente: 0.84,
  diamanteMandibula: 0.8,
  corazonDiferencia: 0.06,
};

const ETIQUETAS = {
  ovalado: "ovalado",
  redondo: "redondo",
  cuadrado: "cuadrado",
  corazon: "corazón",
  oblongo: "oblongo",
  diamante: "diamante",
};

export function distancia(a, b, ancho, alto) {
  const dx = (a.x - b.x) * ancho;
  const dy = (a.y - b.y) * alto;
  return Math.hypot(dx, dy);
}

export function puntoCentro(landmarks, izq, der, ancho, alto) {
  return {
    x: (landmarks[izq].x + landmarks[der].x) / 2,
    y: (landmarks[izq].y + landmarks[der].y) / 2,
  };
}

export function centroOjos(landmarks, ancho, alto) {
  if (landmarks[468] && landmarks[473]) {
    const derecho = { x: landmarks[468].x * ancho, y: landmarks[468].y * alto };
    const izquierdo = { x: landmarks[473].x * ancho, y: landmarks[473].y * alto };
    return { x: (derecho.x + izquierdo.x) / 2, y: (derecho.y + izquierdo.y) / 2,
             usaIris: true };
  }
  const derecho = puntoCentro(landmarks, 33, 133, ancho, alto);
  const izquierdo = puntoCentro(landmarks, 362, 263, ancho, alto);
  return {
    x: ((derecho.x + izquierdo.x) / 2) * ancho,
    y: ((derecho.y + izquierdo.y) / 2) * alto,
    usaIris: false,
  };
}

export function anclaRostro(landmarks, ancho, alto) {
  const ojoD = landmarks[33];
  const ojoI = landmarks[263];
  const anchoOjos = distancia(ojoD, ojoI, ancho, alto);
  const centro = centroOjos(landmarks, ancho, alto);
  return {
    x: centro.x,
    y: centro.y - 0.05 * anchoOjos,
    anchoOjos,
    angulo: Math.atan2(
      (ojoI.y - ojoD.y) * alto,
      (ojoI.x - ojoD.x) * ancho
    ),
    usaIris: centro.usaIris,
  };
}

export function proporciones(landmarks, ancho, alto) {
  const anchoRostro = distancia(landmarks[234], landmarks[454], ancho, alto);
  const altoRostro = distancia(landmarks[10], landmarks[152], ancho, alto);
  const anchoFrente = distancia(landmarks[127], landmarks[356], ancho, alto);
  const anchoMandibula = distancia(landmarks[172], landmarks[397], ancho, alto);
  const anchoOjos = distancia(landmarks[33], landmarks[263], ancho, alto);

  const largo = anchoRostro / (altoRostro || 1);
  return {
    anchoRostro,
    altoRostro,
    anchoFrente,
    anchoMandibula,
    anchoOjos,
    anchoAlto: largo,
    frenteRel: anchoFrente / (anchoRostro || 1),
    mandibulaRel: anchoMandibula / (anchoRostro || 1),
  };
}

export function clasificarForma(landmarks, ancho, alto) {
  if (!Array.isArray(landmarks) || landmarks.length < 468) {
    throw new Error("Se necesitan al menos 468 landmarks para clasificar.");
  }
  const p = proporciones(landmarks, ancho, alto);
  const margenes = [];
  let forma = "ovalado";
  let regla = "caso base: proporciones equilibradas";

  const candidatos = [
    ["oblongo", p.anchoAlto < UMBRALES.oblongo,
      UMBRALES.oblongo - p.anchoAlto,
      "ancho/alto " + p.anchoAlto.toFixed(2) + " < " + UMBRALES.oblongo],
    ["diamante",
      p.frenteRel < UMBRALES.diamanteFrente && p.mandibulaRel < UMBRALES.diamanteMandibula,
      Math.min(UMBRALES.diamanteFrente - p.frenteRel,
               UMBRALES.diamanteMandibula - p.mandibulaRel),
      "frente y mandíbula estrechas frente a pómulos"],
    ["cuadrado",
      p.anchoAlto >= UMBRALES.cuadradoLargo &&
        p.mandibulaRel >= UMBRALES.cuadradoMandibula &&
        p.frenteRel >= UMBRALES.cuadradoFrente,
      Math.min(p.mandibulaRel - UMBRALES.cuadradoMandibula,
               p.frenteRel - UMBRALES.cuadradoFrente),
      "mandíbula ancha (" + p.mandibulaRel.toFixed(2) + ") con frente amplia"],
    ["corazon",
      p.frenteRel - p.mandibulaRel > UMBRALES.corazonDiferencia,
      p.frenteRel - p.mandibulaRel - UMBRALES.corazonDiferencia,
      "frente más ancha que la mandíbula"],
    ["redondo",
      p.anchoAlto >= UMBRALES.redondoLargo &&
        p.mandibulaRel >= UMBRALES.redondoMandibula,
      Math.min(p.anchoAlto - UMBRALES.redondoLargo,
               p.mandibulaRel - UMBRALES.redondoMandibula),
      "proporción corta y ancha con contorno suave"],
  ];

  for (const [nombre, cumple, margen, explicacion] of candidatos) {
    if (cumple) {
      forma = nombre;
      regla = explicacion;
      margenes.push(margen);
      break;
    }
  }

  // Confianza heurística: cercanía a los umbrales, no probabilidad validada.
  const margen = margenes.length ? margenes[0] : 0;
  let confianza = "no concluyente";
  let nivel = 0;
  if (p.anchoRostro > 40) {
    if (margen >= 0.06) { confianza = "alta"; nivel = 3; }
    else if (margen >= 0.025) { confianza = "media"; nivel = 2; }
    else { confianza = "baja"; nivel = 1; }
  }

  return {
    forma,
    etiqueta: ETIQUETAS[forma],
    regla,
    confianza,
    nivel,
    proporciones: p,
    aviso: "Clasificación heurística con seis reglas ordenadas; no es diagnóstico.",
  };
}

export function describirProporciones(p) {
  return [
    ["Ancho / alto", p.anchoAlto.toFixed(2)],
    ["Frente / ancho", p.frenteRel.toFixed(2)],
    ["Mandíbula / ancho", p.mandibulaRel.toFixed(2)],
    ["Ancho rostro", Math.round(p.anchoRostro) + " px"],
    ["Alto rostro", Math.round(p.altoRostro) + " px"],
  ];
}
