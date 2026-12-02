"""Prepara los recursos de IA y los PNG sintéticos de monturas.

1. Copia @mediapipe/tasks-vision (ESM + WASM) desde node_modules a static/vendor.
2. Descarga face_landmarker.task oficial a static/models si falta.
3. Genera 12 PNG frontales con transparencia real (monturas sintéticas de demo).

Los PNG se centran en el puente porque el probador (portado de optimision_ia.py)
dibuja el centro de la imagen sobre la línea de los iris.

Uso: python scripts/setup_assets.py
"""
from __future__ import annotations

import json
import shutil
import sys
import urllib.request
from pathlib import Path

RAIZ = Path(__file__).resolve().parent.parent
VENDOR = RAIZ / "static" / "vendor" / "mediapipe"
MODELOS = RAIZ / "static" / "models"
MONTURAS = RAIZ / "static" / "monturas"
MODELO_URL = (
    "https://storage.googleapis.com/mediapipe-models/face_landmarker/"
    "face_landmarker/float16/1/face_landmarker.task"
)


def copiar_mediapipe():
    origen = RAIZ / "node_modules" / "@mediapipe" / "tasks-vision"
    if not origen.exists():
        print("ERROR: falta node_modules/@mediapipe/tasks-vision. Ejecuta: npm install")
        return False
    VENDOR.mkdir(parents=True, exist_ok=True)
    wasm_origen = origen / "wasm"
    wasm_destino = VENDOR / "wasm"
    wasm_destino.mkdir(parents=True, exist_ok=True)
    for archivo in wasm_origen.iterdir():
        if archivo.is_file():
            shutil.copy2(archivo, wasm_destino / archivo.name)
    for nombre in ("vision_bundle.mjs", "vision_bundle.js"):
        origen_bundle = origen / nombre
        if origen_bundle.exists():
            shutil.copy2(origen_bundle, VENDOR / nombre)
    print("MediaPipe copiado a static/vendor/mediapipe "
          "({} archivos WASM)".format(len(list(wasm_destino.iterdir()))))
    return True


def descargar_modelo():
    MODELOS.mkdir(parents=True, exist_ok=True)
    destino = MODELOS / "face_landmarker.task"
    if destino.exists() and destino.stat().st_size > 1_000_000:
        print("Modelo ya presente: {} bytes".format(destino.stat().st_size))
        return True
    print("Descargando face_landmarker.task ...")
    try:
        with urllib.request.urlopen(MODELO_URL, timeout=120) as respuesta:
            contenido = respuesta.read()
        destino.write_bytes(contenido)
        print("Modelo descargado: {} bytes".format(destino.stat().st_size))
        return True
    except Exception as exc:  # noqa: BLE001
        print("ERROR al descargar el modelo: {}".format(exc))
        print("Descárgalo manualmente en {}".format(destino))
        return False


PALETA = {
    "negro mate": (24, 24, 26), "carey": (94, 55, 24), "negro grafito": (52, 54, 58),
    "dorado": (198, 158, 74), "carey oscuro": (68, 40, 20), "azul marino": (31, 52, 84),
    "cristal": (170, 188, 190), "carey claro": (150, 108, 66), "plata": (176, 180, 186),
    "gris humo": (112, 118, 124), "negro brillante": (16, 16, 18),
}


def _lente(dibujo, caja, forma):
    if forma == "redondo":
        dibujo.ellipse(caja, fill=(235, 245, 246, 26))
    elif forma == "cuadrado":
        dibujo.rounded_rectangle(caja, radius=16, fill=(235, 245, 246, 26))
    elif forma == "gato":
        x0, y0, x1, y1 = caja
        dibujo.polygon([
            (x0, y0 + 12), (x0 + 10, y0), (x1 - 4, y0), (x1, y0 + 26),
            (x1 - 6, y1), (x0 + 8, y1),
        ], fill=(235, 245, 246, 26))
    elif forma == "diamante":
        x0, y0, x1, y1 = caja
        cx, cy = (x0 + x1) // 2, (y0 + y1) // 2
        dibujo.polygon([(cx, y0), (x1, cy), (cx, y1), (x0, cy)],
                       fill=(235, 245, 246, 26))
    else:
        dibujo.ellipse(caja, fill=(235, 245, 246, 26))


def _aro(dibujo, caja, forma, color, grosor):
    if forma == "redondo":
        dibujo.ellipse(caja, outline=color, width=grosor)
    elif forma == "cuadrado":
        dibujo.rounded_rectangle(caja, radius=16, outline=color, width=grosor)
    elif forma == "gato":
        x0, y0, x1, y1 = caja
        puntos = [(x0, y0 + 14), (x0 + 12, y0 + 2), (x1 - 2, y0),
                  (x1, y0 + 28), (x1 - 8, y1), (x0 + 10, y1)]
        dibujo.line(puntos + [puntos[0]], fill=color, width=grosor, joint="curve")
    elif forma == "diamante":
        x0, y0, x1, y1 = caja
        cx, cy = (x0 + x1) // 2, (y0 + y1) // 2
        puntos = [(cx, y0), (x1, cy), (cx, y1), (x0, cy)]
        dibujo.line(puntos + [puntos[0]], fill=color, width=grosor, joint="curve")
    else:
        dibujo.ellipse(caja, outline=color, width=grosor)


def _centrar_puente(imagen, puente_y):
    """Rellena con transparencia para que el puente quede en el centro vertical."""
    from PIL import Image

    ancho, alto = imagen.size
    arriba = max(0, int(puente_y))
    abajo = max(0, alto - int(puente_y))
    if arriba == abajo:
        return imagen
    extra = abs(arriba - abajo)
    nueva = Image.new("RGBA", (ancho, alto + extra), (0, 0, 0, 0))
    nueva.paste(imagen, (0, 0 if arriba > abajo else extra))
    return nueva


def generar_monturas():
    from PIL import Image, ImageDraw

    MONTURAS.mkdir(parents=True, exist_ok=True)
    ruta_seed = RAIZ / "data" / "seed.json"
    catalogo = json.loads(ruta_seed.read_text(encoding="utf-8")) if ruta_seed.exists() \
        else {"monturas": []}
    if not catalogo["monturas"]:
        print("Sin seed.json: ejecuta scripts/seed_demo.py antes de generar PNG.")
        return False

    for montura in catalogo["monturas"]:
        color = PALETA.get(montura["color_nombre"].lower(), (30, 30, 32))
        ancho, alto = 1024, 512
        centro_y = alto // 2
        alto_lente = 260
        imagen = Image.new("RGBA", (ancho, alto), (0, 0, 0, 0))
        dibujo = ImageDraw.Draw(imagen)
        grosor = 16 if montura["material"] in ("acetato", "titanio") else 11
        forma = montura["forma"]
        caja_izq = (96, centro_y - alto_lente // 2, 470, centro_y + alto_lente // 2)
        caja_der = (554, centro_y - alto_lente // 2, 928, centro_y + alto_lente // 2)
        _lente(dibujo, caja_izq, forma)
        _lente(dibujo, caja_der, forma)
        _aro(dibujo, caja_izq, forma, color + (255,), grosor)
        _aro(dibujo, caja_der, forma, color + (255,), grosor)
        # Puente exactamente en el centro vertical (línea de los iris).
        dibujo.line([(470, centro_y), (554, centro_y)],
                    fill=color + (255,), width=grosor)
        # Patillas cortas hacia las sienes.
        dibujo.line([(96, centro_y - 30), (62, centro_y - 54)],
                    fill=color + (255,), width=grosor)
        dibujo.line([(928, centro_y - 30), (962, centro_y - 54)],
                    fill=color + (255,), width=grosor)
        # Reflejo tenue en los lentes.
        dibujo.line([(150, centro_y + 70), (300, centro_y - 70)],
                    fill=(255, 255, 255, 44), width=10)
        dibujo.line([(608, centro_y + 70), (758, centro_y - 70)],
                    fill=(255, 255, 255, 44), width=10)

        caja_contenido = imagen.getbbox()
        if caja_contenido:
            margen = 6
            recorte = (
                max(0, caja_contenido[0] - margen),
                max(0, caja_contenido[1] - margen),
                min(ancho, caja_contenido[2] + margen),
                min(alto, caja_contenido[3] + margen),
            )
            imagen = imagen.crop(recorte)
            imagen = _centrar_puente(imagen, centro_y - recorte[1])
        destino = MONTURAS / "{}.png".format(montura["id"].lower())
        imagen.save(destino, format="PNG", optimize=True)

    generica = MONTURAS / "generica.png"
    if not generica.exists():
        imagen = Image.new("RGBA", (900, 420), (0, 0, 0, 0))
        dibujo = ImageDraw.Draw(imagen)
        dibujo.ellipse((60, 110, 410, 350), fill=(235, 245, 246, 26))
        dibujo.ellipse((490, 110, 840, 350), fill=(235, 245, 246, 26))
        dibujo.ellipse((60, 110, 410, 350), outline=(70, 74, 78, 255), width=14)
        dibujo.ellipse((490, 110, 840, 350), outline=(70, 74, 78, 255), width=14)
        dibujo.line([(410, 230), (490, 230)], fill=(70, 74, 78, 255), width=14)
        recorte = imagen.getbbox()
        if recorte:
            imagen = imagen.crop((recorte[0] - 4, recorte[1] - 4,
                                  recorte[2] + 4, recorte[3] + 4))
        imagen.save(generica, format="PNG", optimize=True)

    print("{} PNG sintéticos generados en static/monturas/".format(
        len(catalogo["monturas"])))
    return True


def main():
    ok = copiar_mediapipe()
    ok = descargar_modelo() and ok
    generar_monturas()
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
