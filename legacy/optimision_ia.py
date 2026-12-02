# -*- coding: utf-8 -*-
"""
OptiVision IA - Prototipo completo (demo de escritorio)
=======================================================
Sistema de Analisis Facial y Colorimetria para la Recomendacion
Personalizada de Monturas mediante Vision Artificial (proyecto de curso).

Modos:
  [1] Cliente : camara -> analiza forma de rostro + colorimetria (piel y
                cabello) -> recomienda monturas del catalogo -> prueba virtual
                en vivo -> registra pruebas y ventas en la optica.
  [2] Optica  : panel de rotacion: que modelos se recomiendan, se prueban y se
                venden, valor inmovilizado sin rotacion y export CSV.

Uso:
  python optimision_ia.py                     # camara en vivo
  python optimision_ia.py --foto cara.jpg     # analiza una foto y guarda informe

Aviso: la forma del rostro y la colorimetria son orientativas (demo academica);
no reemplazan la evaluacion profesional (ver "Alcance y limites" del informe).
"""

import argparse
import csv
import cv2
import datetime
import json
import math
import os
import sys
import time

import numpy as np

# ---------------------------------------------------------------------------
# Configuracion
# ---------------------------------------------------------------------------
ANCHO_REFERENCIA_MM = 85.6          # tarjeta de credito (calibracion manual)
ARCHIVO_CATALOGO = "catalogo.json"
ARCHIVO_DATOS = "datos_optica.json"
ARCHIVO_CSV = "datos_optica.csv"

CARPETA = os.path.dirname(os.path.abspath(__file__))

C_FONDO_PANEL = (35, 30, 25)
C_FONDO_OSCURO = (24, 20, 15)
C_ACENTO = (60, 205, 250)           # amarillo dorado (BGR)
C_TEXTO = (240, 240, 240)
C_TEXTO_SUAVE = (175, 175, 175)
C_OK = (120, 230, 120)
C_ALERTA = (90, 90, 240)
C_TITULO = (70, 160, 240)
C_LINEA_DIP = (60, 205, 250)
C_BBOX = (70, 150, 230)

FUENTE = cv2.FONT_HERSHEY_SIMPLEX

IRIS_IZQ = 468
IRIS_DER = 473


# ---------------------------------------------------------------------------
# Catalogo y estadisticas de la optica
# ---------------------------------------------------------------------------
def cargar_catalogo():
    with open(os.path.join(CARPETA, ARCHIVO_CATALOGO), encoding="utf-8") as f:
        data = json.load(f)
    return data.get("moneda", "S/"), data.get("monturas", [])


def cargar_datos():
    ruta = os.path.join(CARPETA, ARCHIVO_DATOS)
    base = {"contadores": {}, "historial": []}
    if os.path.exists(ruta):
        try:
            with open(ruta, encoding="utf-8") as f:
                base = json.load(f)
        except (json.JSONDecodeError, OSError):
            pass
    return base


def guardar_datos(datos):
    with open(os.path.join(CARPETA, ARCHIVO_DATOS), "w",
              encoding="utf-8") as f:
        json.dump(datos, f, ensure_ascii=False, indent=2)


def registrar_evento(datos, montura_id, tipo):
    """Registra recomendada / probada / vendida y persiste."""
    c = datos["contadores"].setdefault(
        montura_id, {"recomendaciones": 0, "pruebas": 0, "ventas": 0})
    clave = {"recomendada": "recomendaciones",
             "probada": "pruebas", "vendida": "ventas"}[tipo]
    c[clave] += 1
    datos["historial"].append({
        "fecha": datetime.datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
        "montura": montura_id, "evento": tipo,
    })
    datos["historial"] = datos["historial"][-2000:]
    guardar_datos(datos)


def exportar_csv(datos, catalogo):
    ruta = os.path.join(CARPETA, ARCHIVO_CSV)
    precios = {m["id"]: m["precio"] for m in catalogo}
    with open(ruta, "w", newline="", encoding="utf-8-sig") as f:
        w = csv.writer(f, delimiter=";")
        w.writerow(["Montura", "Marca", "Modelo", "Precio", "Stock",
                    "Recomendaciones", "Pruebas", "Ventas"])
        for m in catalogo:
            c = datos["contadores"].get(m["id"], {})
            w.writerow([m["id"], m["marca"], m["modelo"], m["precio"],
                        m["stock"], c.get("recomendaciones", 0),
                        c.get("pruebas", 0), c.get("ventas", 0)])
        w.writerow([])
        w.writerow(["Historial de ventas", "Fecha", "Montura", "Monto"])
        for h in datos.get("historial", []):
            if h.get("evento") == "vendida":
                w.writerow(["venta", h.get("fecha", ""), h.get("montura", ""),
                            precios.get(h.get("montura", ""), "")])
    return ruta


def resetear_datos():
    guardar_datos({"contadores": {}, "historial": []})


# ---------------------------------------------------------------------------
# Formularios con OpenCV (pago demo y login) - sin dependencias externas
# ---------------------------------------------------------------------------
def _dibujar_form(canvas, campos, valores, activo, zonas, botones, w, h,
                  titulo, nota=None, msg=None):
    canvas[:] = C_FONDO_OSCURO
    texto(canvas, titulo, (20, 36), escala=0.72, color=C_TITULO, grosor=2)
    zonas["campos"], zonas["btn"] = [], []
    y = 74
    for i, nombre in enumerate(campos):
        texto(canvas, nombre, (20, y + 21), escala=0.5, color=C_TEXTO_SUAVE)
        x1, y1, x2, y2 = 190, y, w - 20, y + 30
        cv2.rectangle(canvas, (x1, y1), (x2, y2), (48, 40, 30), -1)
        cv2.rectangle(canvas, (x1, y1), (x2, y2),
                      C_OK if i == activo else C_TEXTO_SUAVE,
                      2 if i == activo else 1, cv2.LINE_AA)
        val = valores.get(nombre, "")
        if nombre.lower().startswith("contras"):
            val = "*" * len(val)
        texto(canvas, (val + "_") if i == activo else (val or "-"),
              (x1 + 8, y + 22), escala=0.5, color=C_TEXTO)
        zonas["campos"].append((i, x1, y1, x2, y2))
        y += 44
    bx = 20
    yb = h - 66
    for clave, label, color, txt_color in botones:
        bw = 170
        cv2.rectangle(canvas, (bx, yb), (bx + bw, yb + 44), color, -1,
                      cv2.LINE_AA)
        texto(canvas, label, (bx + bw // 2, yb + 28), escala=0.6,
              color=txt_color, grosor=2, centrado=True)
        zonas["btn"].append((clave, bx, yb, bx + bw, yb + 44))
        bx += bw + 20
    if nota:
        texto(canvas, nota, (20, yb - 16), escala=0.44, color=C_ALERTA,
              grosor=1)
    if msg:
        texto(canvas, msg, (20, h - 10), escala=0.48, color=C_OK, grosor=1)


def _ejecutar_formulario(titulo, campos, valores, botones, w=560,
                         activo_inicial=0, nota=None, msg=None):
    """Ventana de formulario: typing en campos activo, TAB cambia campo,
    ENTER = primer boton, ESC = cancelar; campos y botones son clicables.
    Devuelve (accion, dict_valores)."""
    ventana = "OptiVision IA - " + titulo
    cv2.namedWindow(ventana)
    h = 130 + len(campos) * 44 + 20
    zonas = {"campos": [], "btn": []}
    estado_form = {"activo": activo_inicial, "accion": None}
    valores = {c: v for c, v in valores.items()}

    def en_zonas(lista, x, y):
        for item in lista:
            if item[1] <= x <= item[3] and item[2] <= y <= item[4]:
                return item
        return None

    def _mouse(event, x, y, flags, param):
        if event != cv2.EVENT_LBUTTONDOWN:
            return
        hit = en_zonas(zonas["campos"], x, y)
        if hit:
            estado_form["activo"] = hit[0]
            return
        hit = en_zonas(zonas["btn"], x, y)
        if hit:
            estado_form["accion"] = hit[0]

    cv2.setMouseCallback(ventana, _mouse)
    accion = None
    try:
        while True:
            canvas = np.zeros((h, w, 3), np.uint8)
            _dibujar_form(canvas, campos, valores, estado_form["activo"],
                          zonas, botones, w, h, titulo, nota=nota, msg=msg)
            cv2.imshow(ventana, canvas)
            k = cv2.waitKeyEx(30)
            if k == -1:
                if cv2.getWindowProperty(
                        ventana, cv2.WND_PROP_VISIBLE) < 1:
                    accion = "cancelar"
                    break
                continue
            if k == 27:
                accion = "cancelar"
                break
            if k in (13, 10):                      # ENTER -> primer boton
                accion = botones[0][0]
                break
            if k == 9:                             # TAB -> campo siguiente
                estado_form["activo"] = (estado_form["activo"] + 1) \
                    % len(campos)
                continue
            nombre = campos[estado_form["activo"]]
            if k == 8:                             # BACKSPACE
                valores[nombre] = valores.get(nombre, "")[:-1]
            elif 32 <= k <= 126 and len(valores.get(nombre, "")) < 24:
                valores[nombre] = valores.get(nombre, "") + chr(k)
            elif estado_form["accion"]:
                accion = estado_form["accion"]
                break
        if estado_form["accion"] and accion is None:
            accion = estado_form["accion"]
    finally:
        cv2.destroyWindow(ventana)
    return accion, dict(valores)


def ventana_pago_demo(montura, moneda):
    """Ventana de pago de ejemplo (demo): datos precargados, no procesa
    dinero real. Devuelve True si el usuario presiona PAGAR."""
    m = montura
    titulo = f"Pago (demo) - {m['modelo']} - {moneda}{m['precio']:.2f}"
    campos = ["Numero de tarjeta", "Fecha vencimiento", "CVV", "Titular"]
    valores = {"Numero de tarjeta": "4111 1111 1111 1111",
               "Fecha vencimiento": "12/29", "CVV": "123",
               "Titular": "Cliente demo"}
    botones = [("pagar", "PAGAR (DEMO)", (70, 175, 80), C_FONDO_OSCURO),
               ("cancelar", "Cancelar", (70, 62, 50), C_TEXTO)]
    accion, _vals = _ejecutar_formulario(
        titulo, campos, valores, botones,
        nota="MODO DEMO - datos de ejemplo, no se procesa dinero real; "
             "[ENTER] pagar / [ESC] cancelar")
    return accion == "pagar"


ADMIN_USUARIO = "ADMIN"
ADMIN_CLAVE = "1234"


def ventana_login_admin():
    """Login del panel administrador (usuario ADMIN, clave 1234).
    Devuelve True si las credenciales fueron validadas."""
    campos = ["Usuario", "Contrasena"]
    valores = {"Usuario": "", "Contrasena": ""}
    botones = [("entrar", "Entrar", C_TITULO, C_FONDO_OSCURO),
               ("cancelar", "Cancelar", (70, 62, 50), C_TEXTO)]
    msg = "Ingresa usuario y contrasena"
    while True:
        accion, vals = _ejecutar_formulario(
            "Acceso administrador", campos, valores, botones,
            nota="Modo optica (panel administrativo)", msg=msg)
        msg = None
        if accion == "cancelar":
            return False
        if (vals.get("Usuario", "").strip().upper() == ADMIN_USUARIO
                and vals.get("Contrasena", "") == ADMIN_CLAVE):
            return True
        msg = "Credenciales incorrectas (Admin: ADMIN / 1234), reintenta"


# ---------------------------------------------------------------------------
# Utilidades de dibujo
# ---------------------------------------------------------------------------
def panel_translucido(img, x, y, w, h, color=C_FONDO_PANEL, alpha=0.6,
                      borde=None):
    overlay = img.copy()
    cv2.rectangle(overlay, (x, y), (x + w, y + h), color, -1)
    cv2.addWeighted(overlay, alpha, img, 1 - alpha, 0, img)
    if borde is not None:
        cv2.rectangle(img, (x, y), (x + w, y + h), borde, 1, cv2.LINE_AA)


def texto(img, t, pos, escala=0.6, color=C_TEXTO, grosor=1, centrado=False):
    x, y = pos
    if centrado:
        (tw, _), _ = cv2.getTextSize(t, FUENTE, escala, grosor)
        x = x - tw // 2
    cv2.putText(img, t, (x + 1, y + 1), FUENTE, escala, (0, 0, 0),
                grosor + 1, cv2.LINE_AA)
    cv2.putText(img, t, (x, y), FUENTE, escala, color, grosor, cv2.LINE_AA)


def barra_horizontal(img, x, y, w, valor, valor_max, color, label,
                     label_w=180):
    texto(img, label[:26], (x, y + 10), escala=0.42, color=C_TEXTO)
    x0 = x + label_w
    w_util = max(10, w - label_w - 50)
    panel_translucido(img, x0, y, w_util, 13, color=(60, 55, 45), alpha=0.85)
    if valor_max > 0:
        frac = max(0.0, min(1.0, valor / valor_max))
        cv2.rectangle(img, (x0, y), (x0 + int(w_util * frac), y + 13),
                      color, -1, cv2.LINE_AA)
    texto(img, str(valor), (x0 + w_util + 4, y + 10), escala=0.42,
          color=C_TEXTO_SUAVE)


def color_bgr(hex_color):
    r = int(hex_color[1:3], 16)
    g = int(hex_color[3:5], 16)
    b = int(hex_color[5:7], 16)
    return (b, g, r)


def dentro(zona, x, y):
    return zona["x1"] <= x <= zona["x2"] and zona["y1"] <= y <= zona["y2"]


# ---------------------------------------------------------------------------
# Analisis geometrico del rostro
# ---------------------------------------------------------------------------
IDX_MEJILLAS_FRENTE = (205, 425, 151, 109, 338)   # puntos de piel


def resumen_geometrico(landmarks, w, h):
    def px(i):
        lm = landmarks[i]
        return int(lm.x * w), int(lm.y * h)

    arriba, abajo = px(10), px(152)          # frente y menton
    lado_i, lado_d = px(234), px(454)        # sienes
    frente_i, frente_d = px(127), px(356)
    mand_i, mand_d = px(172), px(397)
    ojo_i_out, ojo_i_in = px(33), px(133)
    ojo_d_in, ojo_d_out = px(362), px(263)
    iris_i, iris_d = px(IRIS_IZQ), px(IRIS_DER)

    def dist(a, b):
        return math.hypot(b[0] - a[0], b[1] - a[1])

    ancho = dist(lado_i, lado_d)
    alto = dist(arriba, abajo)
    ancho_frente = dist(frente_i, frente_d)
    ancho_mandibula = dist(mand_i, mand_d)

    xs = [lm.x * w for lm in landmarks]
    ys = [lm.y * h for lm in landmarks]
    bbox = (int(min(xs)), int(min(ys)), int(max(xs)), int(max(ys)))

    return {
        "arriba": arriba, "abajo": abajo, "lado_i": lado_i, "lado_d": lado_d,
        "ojo_i_out": ojo_i_out, "ojo_i_in": ojo_i_in, "ojo_d_in": ojo_d_in,
        "ojo_d_out": ojo_d_out, "iris_i": iris_i, "iris_d": iris_d,
        "bbox": bbox, "ancho": ancho, "alto": alto,
        "ancho_frente": ancho_frente, "ancho_mandibula": ancho_mandibula,
        "forma": clasificar_forma(ancho, alto, ancho_frente, ancho_mandibula),
    }


def clasificar_forma(ancho, alto, frente, mandibula):
    """Clasificacion orientativa con proporciones del rostro (5 tipos)."""
    if alto <= 0 or ancho <= 0:
        return "Desconocido"
    r_wh = ancho / alto                # ancho/alto general
    r_frente = frente / ancho          # frente vs ancho maximo
    r_mand = mandibula / ancho         # mandibula vs ancho maximo

    if r_wh > 0.86:
        return "Cuadrado" if r_mand > 0.88 else "Redondo"
    if r_wh < 0.70:
        return "Corazon" if (r_frente > 0.90 and r_mand < 0.82) else "Alargado"
    if r_frente > 0.93 and r_mand < 0.80:
        return "Corazon"
    return "Ovalado"


# ---------------------------------------------------------------------------
# Colorimetria (tono de piel y cabello) - orientativa
# ---------------------------------------------------------------------------
def _patch_mediana(img, cx, cy, lado=7):
    h, w = img.shape[:2]
    x0, x1 = max(0, cx - lado), min(w, cx + lado)
    y0, y1 = max(0, cy - lado), min(h, cy + lado)
    if x1 <= x0 or y1 <= y0 or px_invalido(cx, cy, w, h):
        return None
    patch = img[y0:y1, x0:x1].reshape(-1, 3).astype(np.float32)
    return np.median(patch, axis=0)


def px_invalido(cx, cy, w, h):
    return cx < 0 or cy < 0 or cx >= w or cy >= h


def colorimetria(img, landmarks, geo):
    """Muestrea piel (mejillas + frente) y cabello. Devuelve dict resumen."""
    h, w = img.shape[:2]

    def px_idx(i):
        lm = landmarks[i]
        return int(lm.x * w), int(lm.y * h)

    muestras = []
    for i in IDX_MEJILLAS_FRENTE:
        p = px_idx(i)
        m = _patch_mediana(img, p[0], p[1])
        if m is not None:
            muestras.append(m)
    if not muestras:
        return None
    piel = np.median(np.array(muestras), axis=0)
    b, g, r = piel[0], piel[1], piel[2]
    lum = 0.299 * r + 0.587 * g + 0.114 * b
    tono = "Claro" if lum > 165 else ("Medio" if lum > 100 else "Oscuro")
    calidez = r - b
    subtono = ("Calido" if calidez > 14 else
               "Frio" if calidez < -4 else "Neutro")

    res = {"piel_bgr": tuple(int(v) for v in piel),
           "tono_piel": tono, "subtono": subtono,
           "cabello_bgr": None, "tono_cabello": "Desconocido",
           "familia_cabello": "Neutro"}

    # cabello: region sobre el punto superior del rostro
    xh = geo["arriba"][0]
    yh = geo["arriba"][1] - int(0.08 * geo["alto"])
    if yh > 0 and not px_invalido(xh, yh, w, h):
        cab = _patch_mediana(img, xh, yh, lado=12)
        if cab is not None:
            cb, cg, cr = cab
            cl = 0.299 * cr + 0.587 * cg + 0.114 * cb
            res["cabello_bgr"] = tuple(int(v) for v in cab)
            res["tono_cabello"] = ("Claro" if cl > 150 else
                                   "Medio" if cl > 75 else "Oscuro")
            cal_c = cr - cb
            res["familia_cabello"] = ("Calido" if cal_c > 18 else
                                      "Frio" if cal_c < -6 else "Neutro")
    return res


class AnalizadorRostro:
    """MediaPipe FaceMesh + colorimetria cada N cuadros."""

    def __init__(self):
        try:
            import mediapipe as mp
            self.mp_face_mesh = mp.solutions.face_mesh
            cls_face_mesh = mp.solutions.face_mesh.FaceMesh
        except (AttributeError, ModuleNotFoundError) as e:
            raise RuntimeError(
                "El mediapipe del python actual no es compatible (no expone "
                "solutions.face_mesh). Ejecuta la demo con el venv del "
                "proyecto:\n"
                "  /Users/macbit/Documents/\"PRACTICAS VSCODE\"/venv/bin/python "
                "optimision_ia.py\n"
                "o usa ./run.sh") from e
        self.mesh = cls_face_mesh(
            max_num_faces=1, refine_landmarks=True,
            min_detection_confidence=0.55, min_tracking_confidence=0.55)
        self.frame_n = 0
        self.geometria = None
        self.colores = None

    def procesar(self, frame_bgr):
        h, w = frame_bgr.shape[:2]
        rgb = cv2.cvtColor(frame_bgr, cv2.COLOR_BGR2RGB)
        res = self.mesh.process(rgb)
        if not res.multi_face_landmarks:
            self.geometria = None
            self.colores = None
            return None, None
        landmarks = res.multi_face_landmarks[0].landmark
        geo = resumen_geometrico(landmarks, w, h)
        self.frame_n += 1
        self.geometria = geo
        if self.colores is None or self.frame_n % 8 == 1:
            self.colores = colorimetria(frame_bgr, landmarks, geo)
        return geo, self.colores


# ---------------------------------------------------------------------------
# Recomendacion de monturas
# ---------------------------------------------------------------------------
def puntaje_montura(m, geo, col, mm_px):
    """Puntaje 0..100: forma (55) + color (25) + tamano (20)."""
    forma_ok = geo["forma"] in m["formas_comp"]
    p_forma = 55 if forma_ok else 12

    familia = m["familia_color"].lower()
    subtono = (col or {}).get("subtono", "Neutro").lower()
    if familia == subtono:
        p_color = 25
    elif "neutro" in (familia, subtono):
        p_color = 18
    else:
        p_color = 8

    p_tamano = 12
    detalle_t = "tamano: sin calibrar"
    if mm_px is not None:
        ancho_rostro_mm = geo["ancho"] * mm_px
        dif = abs(ancho_rostro_mm - m["ancho_tot_mm"])
        p_tamano = max(0, round(20 - dif * 1.4))
        detalle_t = (f"tamano: rostro ~{ancho_rostro_mm:.0f} mm vs "
                     f"montura {m['ancho_tot_mm']} mm")

    total = p_forma + p_color + p_tamano
    por_que = [f"rostro {geo['forma']} "
               f"{'compatible' if forma_ok else 'distinto'}",
               f"color {familia} / piel {subtono}"]
    return total, por_que, detalle_t


def recomendar(geo, col, mm_px, monturas, top=6):
    recs = []
    for m in monturas:
        total, por_que, detalle_t = puntaje_montura(m, geo, col, mm_px)
        recs.append({"m": m, "puntaje": int(total), "por_que": por_que,
                     "tam": detalle_t,
                     "agotado": m["stock"] <= 0})
    recs.sort(key=lambda r: (-r["puntaje"], r["m"]["modelo"]))
    return recs[:top]


# ---------------------------------------------------------------------------
# Dibujo de monturas (try-on e iconos)
# ---------------------------------------------------------------------------
def _poligono_lente(forma, cx, cy, ancho_l, alto_l, angulo_deg=0.0):
    """Puntos poligonales de un lente segun su forma (con rotacion)."""
    a = ancho_l / 2.0
    b = alto_l / 2.0
    rad = math.radians(angulo_deg)
    ca, sa = math.cos(rad), math.sin(rad)

    if forma == "rectangular":
        pts_base = []
        for i in range(72):
            t = i / 72 * 2 * math.pi
            ct, st = math.cos(t), math.sin(t)
            sx = math.copysign(abs(ct) ** 0.42, ct)
            sy = math.copysign(abs(st) ** 0.55, st)
            pts_base.append((sx * a, sy * b))
    elif forma in ("ovalada", "pantos"):
        pts_base = [(math.cos(i / 36 * 2 * math.pi) * a,
                     math.sin(i / 36 * 2 * math.pi) * b) for i in range(37)]
    elif forma == "hexagonal":
        pts_base = [(-a, -b * 0.55), (0, -b), (a, -b * 0.55),
                    (a, b * 0.55), (0, b), (-a, b * 0.55)]
    elif forma == "redonda":
        pts_base = [(math.cos(i / 40 * 2 * math.pi) * a,
                     math.sin(i / 40 * 2 * math.pi) * a) for i in range(41)]
    elif forma in ("aviador", "gato"):
        pts_base = []
        for i in range(49):
            t = i / 48 * 2 * math.pi
            ct, st = math.cos(t), math.sin(t)
            yy = st * b * (0.65 if st > 0 else 1.15)
            xx = ct * a * (1.0 if ct > 0 else 0.94)
            if forma == "gato":
                yy -= 0.22 * b * max(0.0, -ct)   # eleva el borde externo
            pts_base.append((xx, yy))
    else:
        pts_base = [(math.cos(i / 36 * 2 * math.pi) * a,
                     math.sin(i / 36 * 2 * math.pi) * b) for i in range(37)]

    puntos = []
    for x0, y0 in pts_base:
        xr = cx + x0 * ca - y0 * sa
        yr = cy + x0 * sa + y0 * ca
        puntos.append((int(round(xr)), int(round(yr))))
    return puntos


_CACHE_IMAGENES = {}


def _recortar_transparencia(img_bgra):
    """Recorta el margen transparente para que el centro del PNG sea
    el centro visual de la montura (clave para ubicarla bien)."""
    if img_bgra is None or img_bgra.ndim != 3 or img_bgra.shape[2] != 4:
        return img_bgra
    ys, xs = np.where(img_bgra[:, :, 3] > 12)
    if len(xs) == 0:
        return img_bgra
    return img_bgra[ys.min():ys.max() + 1, xs.min():xs.max() + 1]


def obtener_imagen(montura):
    """Devuelve la imagen (BGRA/BGR) registrada en montura['imagen'], o None."""
    rel = (montura or {}).get("imagen")
    if not rel:
        return None
    ruta = os.path.join(CARPETA, rel)
    if ruta not in _CACHE_IMAGENES:
        _CACHE_IMAGENES[ruta] = _recortar_transparencia(
            cv2.imread(ruta, cv2.IMREAD_UNCHANGED))
    return _CACHE_IMAGENES[ruta]


def _pegar_con_alpha(img, pieza, centro, ancho_dest, angulo_deg=0.0):
    """Escala/rota 'pieza' (4 canales) y la compone sobre img con su alpha."""
    if pieza is None or pieza.ndim != 3 or ancho_dest < 4:
        return False
    h_s, w_s = pieza.shape[:2]
    if h_s < 1 or w_s < 1:
        return False
    alto_dest = max(4, round(ancho_dest * h_s / w_s))
    esc = cv2.resize(pieza, (int(ancho_dest), alto_dest),
                     interpolation=cv2.INTER_AREA)
    if esc.shape[2] == 3:                       # sin alpha: canal opaco
        esc = cv2.cvtColor(esc, cv2.COLOR_BGR2BGRA)
        esc[:, :, 3] = 255
    if abs(angulo_deg) > 0.5:
        h0, w0 = esc.shape[:2]
        M = cv2.getRotationMatrix2D((w0 / 2.0, h0 / 2.0), angulo_deg, 1.0)
        cos_a, sin_a = abs(M[0, 0]), abs(M[0, 1])
        n_w = int(h0 * sin_a + w0 * cos_a)
        n_h = int(h0 * cos_a + w0 * sin_a)
        M[0, 2] += (n_w - w0) / 2.0
        M[1, 2] += (n_h - h0) / 2.0
        esc = cv2.warpAffine(esc, M, (n_w, n_h),
                             flags=cv2.INTER_LANCZOS4,
                             borderValue=(0, 0, 0, 0))
    h2, w2 = esc.shape[:2]
    H, W = img.shape[:2]
    cx, cy = int(centro[0]), int(centro[1])
    x0, y0 = cx - w2 // 2, cy - h2 // 2
    xi1, yi1 = max(0, x0), max(0, y0)
    xi2, yi2 = min(W, x0 + w2), min(H, y0 + h2)
    if xi2 <= xi1 or yi2 <= yi1:
        return False
    sub = esc[yi1 - y0:yi2 - y0, xi1 - x0:xi2 - x0]
    alpha = sub[:, :, 3:4].astype(np.float32) / 255.0
    fg = sub[:, :, :3].astype(np.float32)
    roi = img[yi1:yi2, xi1:xi2].astype(np.float32)
    img[yi1:yi2, xi1:xi2] = (fg * alpha + roi * (1.0 - alpha)).astype(np.uint8)
    return True


def dibujar_icono_montura(img, montura, x, y, w_caja=66, h_caja=30):
    """Icono pequenio de la montura para el panel de recomendaciones.
    Usa imagen del catalogo si existe; si no, dibujo vectorial."""
    src = obtener_imagen(montura)
    if src is not None:
        h_s, w_s = src.shape[:2]
        esc = min(w_caja / max(1, w_s), h_caja / max(1, h_s))
        _pegar_con_alpha(img, src, (x + w_caja // 2, y + h_caja // 2),
                         int(w_s * esc))
        return
    ancho_l = int(w_caja * 0.40)
    alto_l = max(4, int(h_caja * 0.60))
    cy = y + h_caja // 2
    col = color_bgr(montura["color"])
    for i in (0, 1):
        cx = int(x + w_caja * (0.28 if i == 0 else 0.72))
        pts = _poligono_lente(montura["forma"], cx, cy, ancho_l, alto_l)
        cv2.polylines(img, [np.array(pts, np.int32)], True, col, 1, cv2.LINE_AA)
    bx1 = int(x + w_caja * 0.45)
    bx2 = int(x + w_caja * 0.55)
    by = cy - int(alto_l * 0.45)
    cv2.line(img, (bx1, by), (bx2, by), col, 1, cv2.LINE_AA)
    cv2.line(img, (int(x + w_caja * 0.08), cy), (x, cy - 2), col, 1, cv2.LINE_AA)
    cv2.line(img, (int(x + w_caja * 0.92), cy), (x + w_caja, cy - 2),
             col, 1, cv2.LINE_AA)


def dibujar_tryon(img, montura, geo, ajuste=None):
    """Prueba virtual: dibuja la montura del catalogo sobre el rostro.
    ajuste: dict con dx, dy (px) y escala para el ajuste manual.
    Prioriza la imagen del catalogo; si no hay, dibujo vectorial."""
    ajuste = ajuste or {}
    adx = int(ajuste.get("dx", 0))
    ady = int(ajuste.get("dy", 0))
    esc = ajuste.get("escala", 1.0)

    src = obtener_imagen(montura)
    if src is not None:
        # anclaje: ancho = distancia entre esquinas externas de los ojos
        # (+ varillas), centro = linea de los iris (los lentes van ahi)
        oj_i, oj_d = geo["ojo_i_out"], geo["ojo_d_out"]
        ancho_ojos = math.hypot(oj_d[0] - oj_i[0], oj_d[1] - oj_i[1])
        ancho_dest = max(30, int(ancho_ojos * 1.14 * esc))
        dx_ = oj_d[1] - oj_i[1]
        dxx = oj_d[0] - oj_i[0]
        angulo = math.degrees(math.atan2(dx_, dxx))
        mx = (geo["iris_i"][0] + geo["iris_d"][0]) // 2
        my = (geo["iris_i"][1] + geo["iris_d"][1]) // 2
        centro = (mx + adx, my + ady - int(ancho_ojos * 0.05))
        _pegar_con_alpha(img, src, centro, ancho_dest, angulo)
        return

    col = color_bgr(montura["color"])
    sombra = tuple(max(0, int(c * 0.35)) for c in col)

    ancho_rostro = geo["ancho"]
    ancho_l = max(8, int(ancho_rostro * 0.34 * esc))
    alto_l = max(7, int(ancho_rostro * 0.30 * esc))
    grosor = max(3, int(ancho_rostro * 0.022 * esc))

    dx = geo["ojo_d_out"][1] - geo["ojo_i_out"][1]
    dxx = geo["ojo_d_out"][0] - geo["ojo_i_out"][0]
    angulo = math.degrees(math.atan2(dx, dxx))

    def centro_ojo(out_, in_):
        cx = (out_[0] + in_[0]) // 2 + adx
        cy = (out_[1] + in_[1]) // 2 - int(alto_l * 0.06) + ady
        return cx, cy

    c_izq = centro_ojo(geo["ojo_i_out"], geo["ojo_i_in"])
    c_der = centro_ojo(geo["ojo_d_out"], geo["ojo_d_in"])

    for i, (cx, cy) in enumerate((c_izq, c_der)):
        lado = -1 if i == 0 else 1
        pts_s = _poligono_lente(montura["forma"], cx + lado * grosor,
                                cy + grosor, ancho_l, alto_l, angulo)
        cv2.polylines(img, [np.array(pts_s, np.int32)], True, sombra,
                      grosor + 2, cv2.LINE_AA)
        pts = _poligono_lente(montura["forma"], cx, cy, ancho_l, alto_l,
                              angulo)
        cv2.polylines(img, [np.array(pts, np.int32)], True, col,
                      grosor, cv2.LINE_AA)

    # puente
    bx1 = int(c_izq[0] + ancho_l * 0.55 * math.cos(math.radians(angulo)))
    by1 = int(c_izq[1] - alto_l * 0.35)
    bx2 = int(c_der[0] - ancho_l * 0.55 * math.cos(math.radians(angulo)))
    by2 = int(c_der[1] - alto_l * 0.35)
    cv2.line(img, (bx1, by1), (bx2, by2), col, grosor, cv2.LINE_AA)

    # varillas hacia las sienes
    gx = max(2, grosor // 2)
    cv2.line(img, (c_izq[0] - int(ancho_l * 0.5), c_izq[1]),
             geo["lado_i"], col, gx, cv2.LINE_AA)
    cv2.line(img, (c_der[0] + int(ancho_l * 0.5), c_der[1]),
             geo["lado_d"], col, gx, cv2.LINE_AA)


# ---------------------------------------------------------------------------
# UI: pantalla de menu
# ---------------------------------------------------------------------------
BOTON_CLIENTE = {"x1": 0, "y1": 0, "x2": 0, "y2": 0}
BOTON_OPTICA = {"x1": 0, "y1": 0, "x2": 0, "y2": 0}


def pantalla_menu(w=1280, h=760, datos=None):
    img = np.full((h, w, 3), C_FONDO_OSCURO, np.uint8)
    cx, cy0 = w // 2, int(h * 0.20)
    for i, ang in enumerate((-25, -10, 8, 22)):
        cv2.ellipse(img, (cx, cy0 + i * 8),
                    (int(w * 0.44) - i * 30, int(h * 0.30) - i * 26),
                    ang, 0, 360, (46, 38, 28), 2, cv2.LINE_AA)
    cv2.circle(img, (cx, cy0), 46, C_ACENTO, 2, cv2.LINE_AA)
    cv2.line(img, (cx - 90, cy0 + 30), (cx + 90, cy0 + 30), C_ACENTO, 2,
             cv2.LINE_AA)
    texto(img, "OPTIVISION IA", (cx, cy0 + 8), escala=1.0, color=C_ACENTO,
          grosor=2, centrado=True)
    texto(img, "Sistema de Analisis Facial y Colorimetria para la",
          (cx, cy0 + 80), escala=0.5, color=C_TEXTO_SUAVE, centrado=True)
    texto(img, "Recomendacion Personalizada de Monturas",
          (cx, cy0 + 100), escala=0.5, color=C_TEXTO_SUAVE, centrado=True)

    total_rec = total_prue = total_ven = 0
    if datos:
        for _, c in datos["contadores"].items():
            total_rec += c.get("recomendaciones", 0)
            total_prue += c.get("pruebas", 0)
            total_ven += c.get("ventas", 0)
    texto(img, f"Registro acumulado: {total_rec} recomendaciones | "
               f"{total_prue} pruebas | {total_ven} ventas",
          (cx, cy0 + 140), escala=0.5, color=C_TEXTO_SUAVE, centrado=True)

    global BOTON_CLIENTE, BOTON_OPTICA
    y1, y2 = int(h * 0.44), int(h * 0.44) + 118

    def boton(y, tecla, titulo, sub, color, zona):
        x1, x2 = cx - 240, cx + 240
        panel_translucido(img, x1, y, x2 - x1, 96, alpha=0.75, borde=color)
        cv2.circle(img, (x1 + 46, y + 48), 26, color, 2, cv2.LINE_AA)
        texto(img, tecla, (x1 + 46, y + 56), escala=0.72, color=color,
              grosor=2, centrado=True)
        texto(img, titulo, (x1 + 92, y + 42), escala=0.6, color=C_TEXTO,
              grosor=2)
        texto(img, sub, (x1 + 92, y + 70), escala=0.42, color=C_TEXTO_SUAVE)
        zona.update(x1=x1, y1=y, x2=x2, y2=y + 96)

    boton(y1, "1", "Modo Cliente",
          "Analisis de rostro, colorimetria y prueba virtual", C_OK,
          BOTON_CLIENTE)
    boton(y2, "2", "Modo Optica",
          "Panel administrativo (requiere login ADMIN)", C_TITULO,
          BOTON_OPTICA)
    texto(img, "[ESC] Salir", (cx, h - 26), escala=0.55, color=C_TEXTO_SUAVE,
          centrado=True)
    if datos and datos.get("menu_denegado"):
        texto(img, "Acceso denegado al panel administrativo",
              (cx, h - 52), escala=0.5, color=C_ALERTA, grosor=1,
              centrado=True)
    return img


# ---------------------------------------------------------------------------
# UI: modo cliente
# ---------------------------------------------------------------------------
BOTON_CERRAR = {"x1": 0, "y1": 0, "x2": 0, "y2": 0}
BOTON_COMPRAR = {"x1": 0, "y1": 0, "x2": 0, "y2": 0}
FILAS_CLICK = []   # (x1, y1, x2, y2, indice)


def dibujar_header_cliente(img, w):
    panel_translucido(img, 0, 0, w, 46, color=(25, 20, 15), alpha=0.78)
    texto(img, "OPTIVISION IA - MODO CLIENTE", (14, 29), escala=0.7,
          color=C_ACENTO, grosor=2)
    texto(img, "[M] menu", (340, 29), escala=0.5, color=C_TEXTO_SUAVE)
    lado, mx = 30, 9
    x2 = w - 10
    x1 = x2 - lado
    y1, y2 = 8, 8 + lado
    BOTON_CERRAR.update(x1=x1, y1=y1, x2=x2, y2=y2)
    cv2.rectangle(img, (x1, y1), (x2, y2), (60, 60, 220), -1, cv2.LINE_AA)
    cv2.line(img, (x1 + mx, y1 + mx), (x2 - mx, y2 - mx),
             (255, 255, 255), 2, cv2.LINE_AA)
    cv2.line(img, (x2 - mx, y1 + mx), (x1 + mx, y2 - mx),
             (255, 255, 255), 2, cv2.LINE_AA)


def panel_cliente(img, geo, col, recs, seleccion, mm_px, fps, w):
    global FILAS_CLICK
    FILAS_CLICK = []
    x, y, wp, hp = 10, 56, 305, 240
    panel_translucido(img, x, y, wp, hp, borde=C_ACENTO)
    texto(img, "ANALISIS EN VIVO", (x + 14, y + 24), escala=0.55,
          color=C_ACENTO, grosor=2)
    if geo is None:
        texto(img, "Rostro no detectado", (x + 14, y + 54), escala=0.6,
              color=C_ALERTA, grosor=1)
        texto(img, "Acerca el rostro con buena luz", (x + 14, y + 78),
              escala=0.45, color=C_TEXTO_SUAVE)
    else:
        ty = y + 50
        texto(img, f"Forma de rostro: {geo['forma']}", (x + 14, ty),
              escala=0.53)
        ty += 24
        dip = math.hypot(geo["iris_d"][0] - geo["iris_i"][0],
                         geo["iris_d"][1] - geo["iris_i"][1])
        dip_s = f"DIP: {dip:.1f} px" + (
            f"  ~ {dip * mm_px:.1f} mm" if mm_px else "  (sin calibrar)")
        texto(img, dip_s, (x + 14, ty), escala=0.5,
              color=C_OK if mm_px else C_TEXTO_SUAVE)
        ty += 24
        if col:
            texto(img, f"Piel: {col['tono_piel']} | subtono {col['subtono']}",
                  (x + 14, ty), escala=0.5)
            cv2.rectangle(img, (x + wp - 42, ty - 13), (x + wp - 18, ty + 3),
                          col["piel_bgr"], -1, cv2.LINE_AA)
            cv2.rectangle(img, (x + wp - 42, ty - 13), (x + wp - 18, ty + 3),
                          (255, 255, 255), 1, cv2.LINE_AA)
            ty += 24
            texto(img, f"Cabello: {col['tono_cabello']}"
                       f" ({col['familia_cabello']})", (x + 14, ty),
                  escala=0.5)
            if col["cabello_bgr"]:
                cv2.rectangle(img, (x + wp - 42, ty - 13),
                              (x + wp - 18, ty + 3),
                              col["cabello_bgr"], -1, cv2.LINE_AA)
                cv2.rectangle(img, (x + wp - 42, ty - 13),
                              (x + wp - 18, ty + 3),
                              (255, 255, 255), 1, cv2.LINE_AA)
        else:
            texto(img, "Colorimetria: esperando...", (x + 14, ty),
                  escala=0.5, color=C_TEXTO_SUAVE)
        ty += 26
        cv2.line(img, (x + 12, ty), (x + wp - 12, ty), (90, 80, 60), 1,
                 cv2.LINE_AA)
        texto(img, f"FPS: {fps:.0f}", (x + 14, ty + 18), escala=0.44,
              color=C_TEXTO_SUAVE)
        texto(img, f"Calibracion: {'%.4f' % mm_px + ' mm/px' if mm_px else 'sin calibrar'}",
              (x + 120, ty + 18), escala=0.44, color=C_TEXTO_SUAVE)

    # panel recomendaciones (derecha)
    prx = w - 350
    alto_rec = 24 + len(recs) * 78 + 44
    panel_translucido(img, prx, y, 340, alto_rec, borde=C_ACENTO)
    texto(img, "RECOMENDADAS PARA TI", (prx + 14, y + 24), escala=0.55,
          color=C_ACENTO, grosor=2)
    ry = y + 46
    for i, r in enumerate(recs):
        alto_f = 74
        if i == seleccion:
            cv2.rectangle(img, (prx + 5, ry - 2), (prx + 334, ry + alto_f),
                          C_OK, 2, cv2.LINE_AA)
        dibujar_icono_montura(img, r["m"], prx + 14, ry + 8, 66, 30)
        texto(img, f"[{i + 1}] {r['m']['modelo'][:20]}",
              (prx + 94, ry + 18), escala=0.47, grosor=1)
        texto(img, f"{r['m']['marca']} | {r['m']['color_nombre'][:16]} | "
                   f"S/ {r['m']['precio']:.0f}",
              (prx + 94, ry + 38), escala=0.4, color=C_TEXTO_SUAVE)
        estado = " | AGOTADA" if r["agotado"] else ""
        texto(img, f"Puntaje {r['puntaje']}/100{estado}",
              (prx + 94, ry + 58), escala=0.4,
              color=C_ALERTA if r["agotado"] else C_OK, grosor=1)
        FILAS_CLICK.append((prx + 5, ry - 2, prx + 334, ry + alto_f, i))
        ry += alto_f + 4
    texto(img, "[SPACE] probar   [V] registrar venta   [P] guardar informe",
          (prx + 14, y + alto_rec - 16), escala=0.42, color=C_TEXTO_SUAVE)


def dibujar_boton_comprar(img, w, h, probando):
    """Boton grande COMPRAR: abre la ventana de pago (demo)."""
    x1, y1, x2, y2 = w - 340, 612, w - 20, 668
    activo = probando is not None
    color = (70, 190, 90) if activo else (75, 68, 56)
    cv2.rectangle(img, (x1, y1), (x2, y2), color, -1, cv2.LINE_AA)
    cv2.rectangle(img, (x1, y1), (x2, y2),
                  C_FONDO_OSCURO if activo else C_TEXTO_SUAVE, 1, cv2.LINE_AA)
    if activo:
        label = f"COMPRAR  ({probando['m']['color_nombre'].split()[0]}) " \
                f"- S/ {probando['m']['precio']:.2f}"
    else:
        label = "COMPRAR (elige una montura)"
    texto(img, label, ((x1 + x2) // 2, (y1 + y2) // 2 + 9), escala=0.62,
          color=C_FONDO_OSCURO if activo else C_TEXTO_SUAVE, grosor=2,
          centrado=True)
    texto(img, "[B]", (x1 + 26, y1 + 26), escala=0.5,
          color=C_FONDO_OSCURO if activo else C_TEXTO_SUAVE, grosor=1)
    BOTON_COMPRAR.update(x1=x1, y1=y1, x2=x2, y2=y2)


def footer_cliente(img, w, h, calibrando, n_puntos, probando):
    panel_translucido(img, 0, h - 36, w, 36, color=(20, 15, 10), alpha=0.8)
    y = h - 14
    if calibrando:
        texto(img, f"CALIBRANDO: clic en 2 puntos de {ANCHO_REFERENCIA_MM} mm "
                   f"({n_puntos}/2) - usa una tarjeta", (14, y), escala=0.5,
              color=(80, 200, 255), grosor=1)
    else:
        modo = (f"Probando: {probando['m']['modelo']} "
                f"({probando['m']['color_nombre']})" if probando
                else "Sin prueba activa")
        texto(img, f"[1-6] montura   [SPACE] probar   [B] comprar   [V] venta "
                   f"  [P] informe"
                   f"   [W/S/A/D] mover   [Q/E] tamano   [Z] centrar"
                   f"   |   {modo}", (14, y), escala=0.44, color=C_TEXTO)


def aviso_no_rostro(img, w, h):
    panel_translucido(img, w // 2 - 160, h // 2 - 26, 320, 52,
                      color=(20, 20, 60), alpha=0.7)
    texto(img, "Rostro no detectado", (w // 2, h // 2 + 4), escala=0.65,
          color=C_ALERTA, grosor=2, centrado=True)


# ---------------------------------------------------------------------------
# Panel de ajuste manual de la montura (botones clicables + mantener
# presionado mueve continuamente; cada toque desplaza un paso)
# ---------------------------------------------------------------------------
AJUSTE_ZONES = []       # [(clave, x1, y1, x2, y2, ancho_btn, alto_btn)]
PASO_MOVER = 2          # px por toque cuadro
PASO_ESCALA = 0.008     # por toque cuadro


def ajustar_montura(ajuste, clave):
    if clave == "up":
        ajuste["dy"] = max(-200, ajuste.get("dy", 0) - PASO_MOVER)
    elif clave == "down":
        ajuste["dy"] = min(200, ajuste.get("dy", 0) + PASO_MOVER)
    elif clave == "left":
        ajuste["dx"] = max(-200, ajuste.get("dx", 0) - PASO_MOVER)
    elif clave == "right":
        ajuste["dx"] = min(200, ajuste.get("dx", 0) + PASO_MOVER)
    elif clave == "big":
        ajuste["escala"] = min(1.8, ajuste.get("escala", 1.0) + PASO_ESCALA)
    elif clave == "small":
        ajuste["escala"] = max(0.5, ajuste.get("escala", 1.0) - PASO_ESCALA)
    elif clave == "reset":
        ajuste.update(dx=0, dy=0, escala=1.0)


def panel_ajuste(img, w, h, ajuste=None, btn_held=None):
    """Dibuja los botones de ajuste (abajo-izquierda) y sus zonas clicables.
    Mientras btn_held sea una clave, la mantenido indicada."""
    global AJUSTE_ZONES
    AJUSTE_ZONES = []
    ajuste = ajuste or {}
    x0, y0 = 12, 312
    ancho, alto = 168, 158
    panel_translucido(img, x0, y0, ancho, alto, borde=C_OK)
    texto(img, "AJUSTE MONTURA", (x0 + 12, y0 + 20), escala=0.5,
          color=C_OK, grosor=1)
    texto(img, f"mover: {int(ajuste.get('dx', 0))},{int(ajuste.get('dy', 0))} "
               f"| escala: {ajuste.get('escala', 1.0):.2f}",
          (x0 + 12, y0 + 38), escala=0.4, color=C_TEXTO_SUAVE)

    fs = [("up", "^", 8, 50), ("down", "v", 86, 50),
          ("left", "<", 8, 92), ("right", ">", 86, 92),
          ("big", "+", 8, 134), ("small", "-", 86, 134)]
    for clave, label, bx, by in fs:
        bx_abs, by_abs = x0 + bx, y0 + by
        w_btn, h_btn = 74, 34
        activo = (btn_held == clave)
        fill = C_OK if activo else (70, 62, 50)
        overlay = img.copy()
        cv2.rectangle(overlay, (bx_abs, by_abs),
                      (bx_abs + w_btn, by_abs + h_btn), fill, -1, cv2.LINE_AA)
        cv2.addWeighted(overlay, 0.75, img, 0.25, 0, img)
        cv2.rectangle(img, (bx_abs, by_abs),
                      (bx_abs + w_btn, by_abs + h_btn),
                      C_OK if activo else C_TEXTO_SUAVE, 1, cv2.LINE_AA)
        texto(img, label, (bx_abs + w_btn // 2, by_abs + 24), escala=0.55,
              color=C_FONDO_OSCURO if activo else C_TEXTO, grosor=2,
              centrado=True)
        AJUSTE_ZONES.append((clave, bx_abs, by_abs,
                             bx_abs + w_btn, by_abs + h_btn))
    # reset (fila 4, ancho completo)
    bx_abs, by_abs = x0 + 8, y0 + 172
    w_btn, h_btn = 142, 30
    cv2.rectangle(img, (bx_abs, by_abs), (bx_abs + w_btn, by_abs + h_btn),
                  (70, 62, 50), -1, cv2.LINE_AA)
    cv2.rectangle(img, (bx_abs, by_abs), (bx_abs + w_btn, by_abs + h_btn),
                  C_TEXTO_SUAVE, 1, cv2.LINE_AA)
    texto(img, "Z - centrar", (bx_abs + w_btn // 2, by_abs + 21),
          escala=0.44, color=C_TEXTO, centrado=True)
    AJUSTE_ZONES.append(("reset", bx_abs, by_abs,
                         bx_abs + w_btn, by_abs + h_btn))


# ---------------------------------------------------------------------------
# UI: modo optica (panel de rotacion)
# ---------------------------------------------------------------------------
def pantalla_optica(w=1280, h=760, datos=None, monturas=None, moneda="S/",
                    mensaje=None, confirmando=False):
    img = np.full((h, w, 3), C_FONDO_OSCURO, np.uint8)
    panel_translucido(img, 0, 0, w, 46, color=(25, 20, 15), alpha=0.85)
    texto(img, "OPTIVISION IA - PANEL DE ROTACION (MODO OPTICA)",
          (14, 29), escala=0.66, color=C_TITULO, grosor=2)
    texto(img, "[ESC] menu", (455, 29), escala=0.5, color=C_TEXTO_SUAVE)

    cont = (datos or {}).get("contadores", {})
    monturas = monturas or []

    total_rec = sum(c.get("recomendaciones", 0) for c in cont.values())
    total_prue = sum(c.get("pruebas", 0) for c in cont.values())
    total_ven = sum(c.get("ventas", 0) for c in cont.values())
    valor_inmov = sum(m["stock"] * m["precio"] for m in monturas
                      if cont.get(m["id"], {}).get("ventas", 0) == 0)

    yk = 62
    kpis = [("Recomendaciones IA", total_rec, C_ACENTO),
            ("Pruebas de montura", total_prue, C_OK),
            ("Ventas registradas", total_ven, (110, 230, 110)),
            (f"Valor sin rotacion ({moneda})", int(valor_inmov), C_ALERTA)]
    x0 = 20
    for titulo, valor, color in kpis:
        panel_translucido(img, x0, yk, 300, 60, alpha=0.7, borde=color)
        texto(img, titulo, (x0 + 14, yk + 22), escala=0.44,
              color=C_TEXTO_SUAVE)
        texto(img, str(valor), (x0 + 14, yk + 50), escala=0.7, color=color,
              grosor=2)
        x0 += 312

    con_ventas = sorted(monturas, key=lambda m: -cont.get(m["id"], {})
                        .get("ventas", 0))
    con_rec = sorted(monturas, key=lambda m: -cont.get(m["id"], {})
                     .get("recomendaciones", 0))

    yb = yk + 76
    panel_translucido(img, 20, yb, 612, 9 * 34 + 58, alpha=0.55, borde=C_OK)
    texto(img, "TOP VENTAS registradas", (36, yb + 24), escala=0.5,
          color=C_OK, grosor=2)
    yy = yb + 48
    max_v = max([cont.get(m["id"], {}).get("ventas", 0) for m in monturas]
                + [1])
    filas_v = [m for m in con_ventas
               if cont.get(m["id"], {}).get("ventas", 0) > 0][:9] or con_ventas[:3]
    for m in filas_v:
        v = cont.get(m["id"], {}).get("ventas", 0)
        barra_horizontal(img, 36, yy, 580, v, max_v, C_OK,
                         f"{m['modelo']} ({moneda}{m['precio']:.0f})")
        yy += 34

    panel_translucido(img, 648, yb, 612, 9 * 34 + 58, alpha=0.55,
                      borde=C_ACENTO)
    texto(img, "TOP RECOMENDACIONES de IA", (664, yb + 24), escala=0.5,
          color=C_ACENTO, grosor=2)
    yy = yb + 48
    max_r = max([cont.get(m["id"], {}).get("recomendaciones", 0)
                 for m in monturas] + [1])
    filas_r = [m for m in con_rec
               if cont.get(m["id"], {}).get("recomendaciones", 0) > 0][:9] \
        or con_rec[:3]
    for m in filas_r:
        r = cont.get(m["id"], {}).get("recomendaciones", 0)
        barra_horizontal(img, 664, yy, 580, r, max_r, C_ACENTO,
                         f"{m['modelo']} ({m['color_nombre'][:16]})")
        yy += 34

    # sin rotacion
    ysin = yb + 9 * 34 + 76
    sin_rot = [m for m in monturas
               if cont.get(m["id"], {}).get("ventas", 0) == 0
               and cont.get(m["id"], {}).get("pruebas", 0) == 0
               and cont.get(m["id"], {}).get("recomendaciones", 0) == 0]
    panel_translucido(img, 20, ysin, 1240, 100, alpha=0.6, borde=C_ALERTA)
    texto(img, f"MONTURAS SIN ROTACION ({len(sin_rot)}) - candidatos a "
               f"descuento o a no recomprar", (36, ysin + 26), escala=0.5,
          color=C_ALERTA, grosor=1)
    if sin_rot:
        items = [f"{m['modelo']} ({moneda}{m['stock'] * m['precio']:.0f})"
                 for m in sin_rot[:10]]
        l1, l2, acc = [], [], 0
        for it in items:
            if acc + len(it) < 100:
                acc += len(it) + 2
                l1.append(it)
            else:
                l2.append(it)
        texto(img, ", ".join(l1), (36, ysin + 54), escala=0.42)
        if l2:
            texto(img, ", ".join(l2), (36, ysin + 78), escala=0.42)
    else:
        texto(img, "- Todas las monturas tuvieron actividad registrada -",
              (36, ysin + 56), escala=0.44, color=C_OK)

    # historial local: ultimas ventas (fecha, montura, monto)
    yhist = ysin + 112
    historial_ventas = [h for h in (datos or {}).get("historial", [])
                        if h.get("evento") == "vendida"][-5:][::-1]
    precios_map = {m["id"]: (m["modelo"], m["precio"]) for m in monturas}
    panel_translucido(img, 20, yhist, 1240, 64, alpha=0.6, borde=C_OK)
    texto(img, f"HISTORIAL DE VENTAS ({len([h for h in (datos or {}).get('historial', []) if h.get('evento') == 'vendida'])} en total)",
          (36, yhist + 22), escala=0.5, color=C_OK, grosor=1)
    if historial_ventas:
        partes = [f"{h['fecha'][-8:]} {precios_map.get(h['montura'], ('?', 0))[0][:18]} "
                  f"({moneda}{precios_map.get(h['montura'], ('', 0))[1]:.0f})"
                  for h in historial_ventas]
        texto(img, "  |  ".join(partes), (36, yhist + 48), escala=0.42,
              color=C_TEXTO)
    else:
        texto(img, "- Aun no hay ventas registradas (se registran al "
                   "comprar [B] en el modo cliente) -",
              (36, yhist + 48), escala=0.42, color=C_TEXTO_SUAVE)

    panel_translucido(img, 0, h - 40, w, 40, color=(20, 15, 10), alpha=0.8)
    pie = "[E] Exportar CSV   [R] Reiniciar registro   [ESC] Menu"
    if confirmando:
        pie += "   --   [Y] confirmar reinicio   [N] cancelar"
    texto(img, pie, (14, h - 14), escala=0.5, color=C_TEXTO)
    if mensaje:
        texto(img, mensaje, (w // 2, h - 13), escala=0.5, color=C_OK,
              grosor=1, centrado=True)
    return img


def click_optica(event, x, y, flags, param):
    pass


# ---------------------------------------------------------------------------
# Calibracion
# ---------------------------------------------------------------------------



# ---------------------------------------------------------------------------
# Modo cliente (loop)
# ---------------------------------------------------------------------------
def click_cliente(event, x, y, flags, param):
    estado = param
    if event == cv2.EVENT_LBUTTONUP:
        # soltar el boton de ajuste (mantiene de moverse)
        estado["anclar_btn"] = None
        return
    if event != cv2.EVENT_LBUTTONDOWN:
        return
    if dentro(BOTON_CERRAR, x, y):
        estado["cerrar_app"] = True
        return
    if estado["calibrando"]:
        estado["puntos"] = estado["puntos"] + [(x, y)]
        return
    # boton COMPRAR: click = abrir pago demo

    for (clave, x1, y1, x2, y2) in AJUSTE_ZONES:
        if x1 <= x <= x2 and y1 <= y <= y2:
            estado["anclar_btn"] = clave
            ajustar_montura(estado["ajuste"], clave)  # toque = 1 paso
            return
    if dentro(BOTON_COMPRAR, x, y):
        estado["pedir_compra"] = True
        return
    for (x1, y1, x2, y2, i) in FILAS_CLICK:
        if x1 <= x <= x2 and y1 <= y <= y2:
            estado["sel"] = i
            estado["activar_prueba"] = i
            return


def correr_cliente(cap, analizador, datos, monturas):
    ventana = "OptiVision IA - Cliente"
    cv2.namedWindow(ventana)
    estado = {"cerrar_app": False, "sel": 0, "probando": None,
              "calibrando": False, "puntos": [], "mm_px": None,
              "mensaje": "", "mensaje_t": 0.0, "activar_prueba": None,
              "registrar_venta": False, "guardar_informe": False,
              "salir_menu": False, "ajuste": {}, "anclar_btn": None,
              "pedir_compra": False}
    cv2.setMouseCallback(ventana, click_cliente, estado)

    fps = 0.0
    t_prev = time.time()
    informe_n = 0

    while True:
        ret, frame = cap.read()
        if not ret:
            break
        frame = cv2.flip(frame, 1)
        h, w = frame.shape[:2]

        dt = time.time() - t_prev
        t_prev = time.time()
        if dt > 0:
            fps = fps * 0.9 + (1.0 / dt) * 0.1

        geo, col = analizador.procesar(frame)

        if geo:
            cv2.rectangle(frame, geo["bbox"][:2], geo["bbox"][2:], C_BBOX,
                          1, cv2.LINE_AA)
            cv2.line(frame, geo["iris_i"], geo["iris_d"], C_LINEA_DIP, 1,
                     cv2.LINE_AA)
            for c in (geo["iris_i"], geo["iris_d"]):
                cv2.circle(frame, c, 6, C_OK, 1, cv2.LINE_AA)
                cv2.circle(frame, c, 2, C_OK, -1, cv2.LINE_AA)
            recs = recomendar(geo, col, estado["mm_px"], monturas)
        else:
            recs = []
            estado["probando"] = None

        # acciones de teclado acumuladas por el loop de teclas
        if estado["activar_prueba"] is not None and len(recs) > 0:
            i = estado["activar_prueba"]
            estado["activar_prueba"] = None
            if i < len(recs):
                rec = recs[i]
                estado["sel"] = i
                if estado["probando"] is None or \
                        estado["probando"]["m"]["id"] != rec["m"]["id"]:
                    registrar_evento(datos, rec["m"]["id"], "probada")
                    estado["probando"] = rec
                    estado["mensaje"] = f"Probando {rec['m']['modelo']}"
                    estado["mensaje_t"] = time.time()

        if estado["registrar_venta"]:
            estado["registrar_venta"] = False
            if estado["probando"]:
                m = estado["probando"]["m"]
                if m["stock"] > 0:
                    m["stock"] -= 1
                    registrar_evento(datos, m["id"], "vendida")
                    path_cat = os.path.join(CARPETA, ARCHIVO_CATALOGO)
                    with open(path_cat, "w", encoding="utf-8") as f:
                        json.dump({"moneda": "S/", "monturas": monturas}, f,
                                  ensure_ascii=False, indent=2)
                    estado["mensaje"] = f"Venta registrada: {m['modelo']}"
                else:
                    estado["mensaje"] = f"Sin stock de {m['modelo']}"
                estado["mensaje_t"] = time.time()
            else:
                estado["mensaje"] = "Elige una montura [1-6] y prueba [SPACE]"
                estado["mensaje_t"] = time.time()

        if estado["guardar_informe"]:
            estado["guardar_informe"] = False
            informe_n += 1
            path = os.path.join(
                CARPETA, f"informe_cliente_{informe_n:02d}.png")
            cv2.imwrite(path, frame)
            estado["mensaje"] = f"Informe guardado: {os.path.basename(path)}"
            estado["mensaje_t"] = time.time()

        # calibracion: mostrar puntos en pantalla
        if estado["calibrando"]:
            for p in estado["puntos"]:
                cv2.circle(frame, p, 5, (80, 200, 255), -1, cv2.LINE_AA)

        # toque vs mantener presionado el boton de ajuste:
        if estado["anclar_btn"]:
            ajustar_montura(estado["ajuste"], estado["anclar_btn"])

        # compra: abre la ventana de pago (demo) y confirma la venta
        if estado["pedir_compra"]:
            estado["pedir_compra"] = False
            if estado["probando"]:
                pago_ok = ventana_pago_demo(dict(estado["probando"]["m"]),
                                             "S/")
                if pago_ok:
                    estado["registrar_venta"] = True
                    estado["mensaje"] = "Pago registrado (demo) - acuerdo con venta"
                    estado["mensaje_t"] = time.time()
                else:
                    estado["mensaje"] = "Pago cancelado"
                    estado["mensaje_t"] = time.time()
            else:
                estado["mensaje"] = "Elige una montura [1-6] y prueba [SPACE]"
                estado["mensaje_t"] = time.time()

        if estado["probando"] and geo:
            dibujar_tryon(frame, estado["probando"]["m"], geo,
                          estado["ajuste"])

        dibujar_header_cliente(frame, w)
        panel_cliente(frame, geo, col, recs, estado["sel"], estado["mm_px"],
                      fps, w)
        panel_ajuste(frame, w, h, estado["ajuste"], estado["anclar_btn"])
        dibujar_boton_comprar(frame, w, h, estado["probando"])
        if geo is None:
            aviso_no_rostro(frame, w, h)
        footer_cliente(frame, w, h, estado["calibrando"],
                       len(estado["puntos"]), estado["probando"])

        if estado["mensaje"] and time.time() - estado["mensaje_t"] < 2.5:
            texto(frame, estado["mensaje"], (w // 2, h - 46), escala=0.55,
                  color=C_OK, grosor=1, centrado=True)

        cv2.imshow(ventana, frame)

        tecla = cv2.waitKey(1) & 0xFF
        if tecla == 27:                         # ESC -> cerrar app
            estado["cerrar_app"] = True
        elif tecla in (ord('m'), ord('M')):     # volver al menu
            estado["salir_menu"] = True
        elif tecla in (ord('r'), ord('R')):
            estado["calibrando"] = True
            estado["puntos"] = []
        elif tecla in (ord('c'), ord('C')):
            estado["mm_px"] = None
            estado["mensaje"] = "Calibracion borrada"
            estado["mensaje_t"] = time.time()
        elif tecla in (ord('w'), ord('W')):
            ajustar_montura(estado["ajuste"], "up")
        elif tecla in (ord('s'), ord('S')):
            ajustar_montura(estado["ajuste"], "down")
        elif tecla in (ord('a'), ord('A')):
            ajustar_montura(estado["ajuste"], "left")
        elif tecla in (ord('d'), ord('D')):
            ajustar_montura(estado["ajuste"], "right")
        elif tecla in (ord('q'), ord('Q')):
            ajustar_montura(estado["ajuste"], "big")
        elif tecla in (ord('e'), ord('E')):
            ajustar_montura(estado["ajuste"], "small")
        elif tecla in (ord('z'), ord('Z')):
            ajustar_montura(estado["ajuste"], "reset")
        elif ord('1') <= tecla <= ord('6'):
            i = tecla - ord('1')
            if i < len(recs):
                rec = recs[i]
                if estado["probando"] is None or \
                        estado["probando"]["m"]["id"] != rec["m"]["id"]:
                    registrar_evento(datos, rec["m"]["id"], "probada")
                    estado["probando"] = rec
                    estado["mensaje"] = f"Probando {rec['m']['modelo']}"
                    estado["mensaje_t"] = time.time()
        elif tecla == 32:                        # SPACE -> probar seleccion
            if len(recs) > 0:
                i = min(estado["sel"], len(recs) - 1)
                rec = recs[i]
                if estado["probando"] is None or \
                        estado["probando"]["m"]["id"] != rec["m"]["id"]:
                    registrar_evento(datos, rec["m"]["id"], "probada")
                estado["probando"] = rec
                estado["mensaje"] = f"Probando {rec['m']['modelo']}"
                estado["mensaje_t"] = time.time()
        elif tecla in (ord('b'), ord('B')):
            estado["pedir_compra"] = True
        elif tecla in (ord('v'), ord('V')):
            estado["registrar_venta"] = True
        elif tecla in (ord('p'), ord('P')):
            estado["guardar_informe"] = True

        # procesar clicks de calibracion (puntos agregados por el mouse)
        if estado["calibrando"] and len(estado["puntos"]) >= 2:
            ok, _pts, mm_px, msg = flujocal_simple(estado)
            if not ok:
                estado["mensaje"] = msg
                estado["mensaje_t"] = time.time()
                estado["puntos"] = []   # reintenta los 2 clics

        if estado["cerrar_app"]:
            return None
        if estado["salir_menu"]:
            return "menu"
        if cv2.getWindowProperty(ventana, cv2.WND_PROP_VISIBLE) < 1:
            return None


def flujocal_simple(estado):
    """Calcula mm/px a partir de los 2 puntos clicados."""
    (x1, y1), (x2, y2) = estado["puntos"][0], estado["puntos"][1]
    d = math.hypot(x2 - x1, y2 - y1)
    estado["puntos"] = []
    if d > 10:
        estado["mm_px"] = ANCHO_REFERENCIA_MM / d
        return True, [], estado["mm_px"], \
            f"Calibracion lista: {ANCHO_REFERENCIA_MM / d:.4f} mm/px"
    return False, [], None, "Distancia muy corta, reintenta con [R]"


# ---------------------------------------------------------------------------
# Modo foto (verificacion / informe sin camara)
# ---------------------------------------------------------------------------
def correr_foto(analizador, datos, monturas, ruta_foto, ruta_salida):
    frame = cv2.imread(ruta_foto)
    if frame is None:
        print(f"[error] No se pudo leer la imagen: {ruta_foto}")
        return 2
    h, w = frame.shape[:2]
    if max(h, w) > 1280:
        esc = 1280.0 / max(h, w)
        frame = cv2.resize(frame, (int(w * esc), int(h * esc)))
    h, w = frame.shape[:2]

    geo, col = analizador.procesar(frame)
    if geo is None:
        print("[error] No se detecto ningun rostro en la imagen.")
        return 3

    mm_px = None
    recs = recomendar(geo, col, mm_px, monturas)

    cv2.rectangle(frame, geo["bbox"][:2], geo["bbox"][2:], C_BBOX, 1,
                  cv2.LINE_AA)
    cv2.line(frame, geo["iris_i"], geo["iris_d"], C_LINEA_DIP, 1, cv2.LINE_AA)
    dibujar_tryon(frame, recs[0]["m"], geo)
    dibujar_header_cliente(frame, w)
    panel_cliente(frame, geo, col, recs, 0, mm_px, 0.0, w)

    cv2.imwrite(ruta_salida, frame)
    dip = math.hypot(geo["iris_d"][0] - geo["iris_i"][0],
                     geo["iris_d"][1] - geo["iris_i"][1])
    print(f"[ok] Analisis guardado en: {ruta_salida}")
    print(f"     Forma de rostro : {geo['forma']}")
    print(f"     DIP             : {dip:.1f} px (sin calibrar)")
    if col:
        print(f"     Piel            : {col['tono_piel']} / {col['subtono']}")
        print(f"     Cabello         : {col['tono_cabello']} "
              f"({col['familia_cabello']})")
    print("     Top recomendaciones:")
    for i, r in enumerate(recs[:3]):
        print(f"       {i + 1}. {r['m']['modelo']} ({r['m']['marca']}) - "
              f"{r['m']['color_nombre']} - puntaje {r['puntaje']}")
    return 0


# ---------------------------------------------------------------------------
# Loop principal con menu
# ---------------------------------------------------------------------------
def abrir_camara(indice=0):
    cap = cv2.VideoCapture(indice)
    if not cap.isOpened():
        return None
    try:
        cap.set(cv2.CAP_PROP_FRAME_WIDTH, ANCHO_CAM)
        cap.set(cv2.CAP_PROP_FRAME_HEIGHT, 720)
    except Exception:
        pass
    return cap


CANDIDATOS_VENV_PY = [
    os.path.abspath(os.path.join(
        CARPETA, "..", "..", "PRACTICAS VSCODE", "venv", "bin", "python")),
    os.path.abspath(os.path.join(
        CARPETA, "..", "PRACTICAS VSCODE", "venv", "bin", "python")),
]


def _venv_python_disponible():
    for ruta in CANDIDATOS_VENV_PY:
        if os.path.exists(ruta):
            return ruta
    return None


def crear_analizador():
    """Crea el analizador; si el python actual no tiene mediapipe
    compatible, se relanza solo con el venv del proyecto (una vez)."""
    try:
        return AnalizadorRostro()
    except RuntimeError:
        venv_python = _venv_python_disponible()
        if (venv_python
                and os.path.abspath(sys.executable) != venv_python):
            print("[info] El python actual no tiene mediapipe compatible; "
                  "relanzando con el venv del proyecto...")
            os.execv(venv_python, [venv_python] + list(sys.argv))
        raise


def main():
    parser = argparse.ArgumentParser(
        description="OptiVision IA - prototipo de recomendacion de monturas")
    parser.add_argument("--foto",
                        help="ruta de una foto para analizar (sin camara)")
    parser.add_argument("--camara", type=int, default=0,
                        help="indice de camara (por defecto 0)")
    args = parser.parse_args()

    moneda, monturas = cargar_catalogo()
    datos = cargar_datos()

    if args.foto:
        analizador = crear_analizador()
        return correr_foto(analizador, datos, monturas, args.foto,
                           "informe_foto.png")

    cap = abrir_camara(args.camara)
    if cap is None:
        print("[error] No se pudo abrir la camara. Usa --foto para probar "
              "sin camara.")
        return 1

    analizador = crear_analizador()
    salida_final = False
    try:
        while True:
            img_menu = pantalla_menu(datos=datos)
            ventana_menu = "OptiVision IA"
            cv2.namedWindow(ventana_menu)

            zona = {"eleccion": None}

            def mouse_menu(event, mx, my, flags, prm):
                if event == cv2.EVENT_LBUTTONDOWN:
                    if dentro(BOTON_CLIENTE, mx, my):
                        zona["eleccion"] = "cliente"
                    elif dentro(BOTON_OPTICA, mx, my):
                        zona["eleccion"] = "optica"

            cv2.setMouseCallback(ventana_menu, mouse_menu)
            cv2.imshow(ventana_menu, img_menu)
            while zona["eleccion"] is None:
                k = cv2.waitKey(30) & 0xFF
                if k == 27:
                    salida_final = True
                    break
                if k == ord('1'):
                    zona["eleccion"] = "cliente"
                elif k == ord('2'):
                    zona["eleccion"] = "optica"
                if cv2.getWindowProperty(ventana_menu,
                                         cv2.WND_PROP_VISIBLE) < 1:
                    salida_final = True
                    break
            cv2.destroyWindow(ventana_menu)
            if salida_final:
                break
            datos.pop("menu_denegado", None)

            if zona["eleccion"] == "cliente":
                resultado = correr_cliente(cap, analizador, datos, monturas)
                if resultado is None:
                    break
            else:
                if ventana_login_admin():
                    estado_reg = correr_optica(datos, monturas, moneda)
                    if estado_reg is None:
                        break
                else:
                    datos["menu_denegado"] = True
    finally:
        cap.release()
        cv2.destroyAllWindows()
    return 0


def correr_optica(datos, monturas, moneda):
    ventana = "OptiVision IA - Optica"
    cv2.namedWindow(ventana)
    mensaje = None
    confirmando = False
    while True:
        img = pantalla_optica(datos=datos, monturas=monturas, moneda=moneda,
                              mensaje=mensaje, confirmando=confirmando)
        mensaje = None
        cv2.imshow(ventana, img)
        k = cv2.waitKey(30) & 0xFF
        if k == 27:
            cv2.destroyWindow(ventana)
            return "menu"
        if k in (ord('e'), ord('E')):
            ruta = exportar_csv(datos, monturas)
            mensaje = f"CSV exportado: {os.path.basename(ruta)}"
        elif k in (ord('r'), ord('R')):
            confirmando = True
        elif confirmando and k in (ord('y'), ord('Y')):
            resetear_datos()
            datos["contadores"] = {}
            datos["historial"] = []
            confirmando = False
            mensaje = "Registro reiniciado"
        elif confirmando and k in (ord('n'), ord('N')):
            confirmando = False
        if cv2.getWindowProperty(ventana, cv2.WND_PROP_VISIBLE) < 1:
            cv2.destroyWindow(ventana)
            return None


if __name__ == "__main__":
    sys.exit(main())
