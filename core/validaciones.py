"""Validación de entradas reutilizada por la API y por los formularios."""
from __future__ import annotations

import re
from decimal import Decimal, InvalidOperation, ROUND_HALF_UP

CORREO_RE = re.compile(r"^[^@\s]+@[^@\s]+\.[A-Za-z]{2,}$")
RUC_RE = re.compile(r"^\d{11}$")

FORMAS = ("ovalado", "redondo", "cuadrado", "corazon", "oblongo", "diamante")
# Forma física de la montura (no confundir con la forma de rostro compatible).
FORMAS_MONTURA = FORMAS + ("rectangular", "gato", "aviador")
ESTILOS = ("clasico", "moderno", "deportivo", "elegante")
MATERIALES = ("acetato", "metal", "titanio", "acero")
FAMILIAS_COLOR = ("calida", "fria", "neutra")
ROLES = ("optica", "admin")


class ErrorValidacion(Exception):
    def __init__(self, errores):
        if isinstance(errores, str):
            errores = {"general": errores}
        self.errores = errores
        super().__init__("; ".join("{}: {}".format(k, v) for k, v in errores.items()))


def texto(valor, campo, maximo=120, obligatorio=True):
    if valor is None:
        valor = ""
    cadena = str(valor).strip()
    if not cadena:
        if obligatorio:
            raise ErrorValidacion({campo: "es obligatorio"})
        return ""
    if len(cadena) > maximo:
        raise ErrorValidacion({campo: "máximo {} caracteres".format(maximo)})
    return cadena


def correo(valor, campo="correo"):
    cadena = texto(valor, campo, 160).lower()
    if not CORREO_RE.match(cadena):
        raise ErrorValidacion({campo: "correo no válido"})
    return cadena


def ruc(valor, campo="ruc"):
    cadena = str(valor or "").strip()
    if not RUC_RE.match(cadena):
        raise ErrorValidacion({campo: "RUC debe tener 11 dígitos"})
    return cadena


def entero(valor, campo, minimo=0, maximo=10_000_000):
    try:
        numero = int(str(valor).strip())
    except (TypeError, ValueError):
        raise ErrorValidacion({campo: "debe ser un número entero"})
    if numero < minimo:
        raise ErrorValidacion({campo: "debe ser mayor o igual a {}".format(minimo)})
    if numero > maximo:
        raise ErrorValidacion({campo: "debe ser menor o igual a {}".format(maximo)})
    return numero


def centimos(valor, campo, obligatorio=True, permitir_vacio=False):
    """Convierte 'S/ 129.90' o 129.9 a céntimos enteros (12990)."""
    if valor is None or str(valor).strip() == "":
        if obligatorio:
            raise ErrorValidacion({campo: "es obligatorio"})
        return None
    limpio = str(valor).replace("S/", "").replace(",", "").strip()
    try:
        numero = Decimal(limpio)
    except (InvalidOperation, ValueError):
        raise ErrorValidacion({campo: "monto no válido"})
    if numero < 0:
        raise ErrorValidacion({campo: "no puede ser negativo"})
    if numero > Decimal("1000000"):
        raise ErrorValidacion({campo: "monto fuera de rango"})
    return int((numero * 100).quantize(Decimal("1"), rounding=ROUND_HALF_UP))


def medida_mm(valor, campo, obligatorio=True):
    if valor is None or str(valor).strip() == "":
        if obligatorio:
            raise ErrorValidacion({campo: "es obligatorio"})
        return None
    try:
        numero = Decimal(str(valor).strip())
    except (InvalidOperation, ValueError):
        raise ErrorValidacion({campo: "medida no válida"})
    if numero <= 0 or numero > Decimal("400"):
        raise ErrorValidacion({campo: "medida fuera de rango (0-400 mm)"})
    return float(numero.quantize(Decimal("0.1")))


def opcion(valor, permitidas, campo):
    cadena = texto(valor, campo, 40).lower()
    if cadena not in permitidas:
        raise ErrorValidacion({campo: "valor no permitido"})
    return cadena


def validar_montura(payload, existente=None):
    """Devuelve un dict normalizado listo para persistir (precios en céntimos)."""
    if not isinstance(payload, dict):
        raise ErrorValidacion("cuerpo JSON inválido")
    datos = dict(existente or {})

    datos["marca"] = texto(payload.get("marca", datos.get("marca")), "marca", 60)
    datos["modelo"] = texto(payload.get("modelo", datos.get("modelo")), "modelo", 60)
    datos["forma"] = opcion(
        payload.get("forma", datos.get("forma")), FORMAS_MONTURA, "forma")
    datos["estilo"] = opcion(payload.get("estilo", datos.get("estilo")), ESTILOS, "estilo")
    datos["material"] = opcion(
        payload.get("material", datos.get("material")), MATERIALES, "material"
    )
    datos["color_nombre"] = texto(payload.get("color", datos.get("color_nombre")),
                                  "color", 60)
    datos["color"] = datos["color_nombre"].lower()
    datos["familia_color"] = opcion(
        payload.get("familia_color", datos.get("familia_color")),
        FAMILIAS_COLOR, "familia_color",
    )

    formas_comp = payload.get("formas_comp", datos.get("formas_comp", []))
    if isinstance(formas_comp, str):
        formas_comp = [p.strip() for p in formas_comp.split(",") if p.strip()]
    limpias = []
    for forma in formas_comp or []:
        if forma not in FORMAS:
            raise ErrorValidacion({"formas_comp": "forma no permitida: {}".format(forma)})
        limpias.append(forma)
    datos["formas_comp"] = limpias

    datos["ancho_tot_mm"] = medida_mm(
        payload.get("ancho_tot_mm", datos.get("ancho_tot_mm")), "ancho_tot_mm")
    datos["ancho_lente_mm"] = medida_mm(
        payload.get("ancho_lente_mm", datos.get("ancho_lente_mm")), "ancho_lente_mm")
    datos["alto_lente_mm"] = medida_mm(
        payload.get("alto_lente_mm", datos.get("alto_lente_mm")), "alto_lente_mm")
    datos["puente_mm"] = medida_mm(
        payload.get("puente_mm", datos.get("puente_mm")), "puente_mm")
    datos["precio"] = centimos(payload.get("precio", datos.get("precio")), "precio")
    datos["precio_compra"] = centimos(
        payload.get("precio_compra", datos.get("precio_compra")),
        "precio_compra", obligatorio=False,
    )
    datos["stock"] = entero(payload.get("stock", datos.get("stock")), "stock", 0, 100000)
    datos["activa"] = bool(payload.get("activa", datos.get("activa", True)))
    datos["impulsar"] = bool(payload.get("impulsar", datos.get("impulsar", False)))

    imagen = payload.get("imagen")
    if imagen is not None:
        cadena = str(imagen).strip()
        if cadena and not re.match(r"^/static/monturas/[A-Za-z0-9_\-]+\.png$", cadena):
            raise ErrorValidacion({"imagen": "solo se aceptan PNG de /static/monturas/"})
        datos["imagen"] = cadena or datos.get("imagen", "")

    defecto = "/static/monturas/generica.png"
    if not datos.get("imagen"):
        datos["imagen"] = defecto
    return datos
