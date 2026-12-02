"""Motor de recomendación heurístico (puntaje, no probabilidad científica).

Reglas portadas del prototipo y ampliadas según el informe:
- Forma: 55 compatible / 12 distinta.
- Color: 25 misma familia / 18 neutro / 8 distinta.
- Tamaño: 12 sin calibrar; calibrado max(0, round(20 - 1.4 * diferencia_mm)).
Elegibilidad se evalúa aparte del puntaje: misma óptica, activa, stock > 0 y
puntaje >= umbral configurable.
"""
from __future__ import annotations

PESO_FORMA_COMPATIBLE = 55
PESO_FORMA_DISTINTA = 12
PESO_COLOR_MISMA = 25
PESO_COLOR_NEUTRO = 18
PESO_COLOR_DISTINTA = 8
PESO_TAMANO_SIN_CALIBRAR = 12
BONO_IMPULSO = 2  # desempate explícito; nunca altera el porcentaje mostrado
UMBRAL_COMPATIBILIDAD_POR_DEFECTO = 60

ETIQUETAS_FORMA = {
    "ovalado": "ovalado",
    "redondo": "redondo",
    "cuadrado": "cuadrado",
    "corazon": "corazón",
    "oblongo": "oblongo",
    "diamante": "diamante",
}


def _compatibilidad_color(piel, montura):
    if piel == montura:
        return PESO_COLOR_MISMA, "misma familia de color"
    if "neutra" in (piel, montura):
        return PESO_COLOR_NEUTRO, "color neutro que combina con la piel"
    return PESO_COLOR_DISTINTA, "familia de color distinta a la piel"


def _puntaje_tamano(montura, ancho_ojos_px, mm_por_px):
    """Devuelve (puntos, detalle, aviso). Sin calibración se aplica 12 fijo."""
    if not ancho_ojos_px or not mm_por_px:
        return (
            PESO_TAMANO_SIN_CALIBRAR,
            "tamaño sin calibrar (no se midió referencia de 85.6 mm)",
            True,
        )
    ancho_ojos_mm = float(ancho_ojos_px) * float(mm_por_px)
    # Heurística de demo: el ancho facial total ronda 1.5 veces la distancia
    # entre esquinas oculares externas. No es una medición antropométrica.
    ancho_rostro_mm = ancho_ojos_mm * 1.5
    diferencia = abs(float(montura.get("ancho_tot_mm", 0)) - ancho_rostro_mm)
    puntos = max(0, int(round(20 - 1.4 * diferencia)))
    return (
        puntos,
        "ancho de montura {:.1f} mm vs rostro estimado {:.1f} mm".format(
            float(montura.get("ancho_tot_mm", 0)), ancho_rostro_mm
        ),
        False,
    )


def puntaje_montura(montura, forma_rostro, familia_color_piel,
                    ancho_ojos_px=None, mm_por_px=None):
    compatible = forma_rostro in (montura.get("formas_comp") or [])
    puntos_forma = PESO_FORMA_COMPATIBLE if compatible else PESO_FORMA_DISTINTA
    puntos_color, detalle_color = _compatibilidad_color(
        familia_color_piel, montura.get("familia_color")
    )
    puntos_tamano, detalle_tamano, sin_calibrar = _puntaje_tamano(
        montura, ancho_ojos_px, mm_por_px
    )

    total = puntos_forma + puntos_color + puntos_tamano
    partes = []
    if compatible:
        partes.append(
            "forma {} compatible con rostro {}".format(
                montura.get("forma"), ETIQUETAS_FORMA.get(forma_rostro, forma_rostro)
            )
        )
    else:
        partes.append(
            "forma {} no está entre las recomendadas para rostro {}".format(
                montura.get("forma"), ETIQUETAS_FORMA.get(forma_rostro, forma_rostro)
            )
        )
    partes.append(detalle_color)
    partes.append(detalle_tamano)

    return {
        "puntaje": total,
        "compatible_forma": compatible,
        "detalle": {
            "forma": puntos_forma,
            "color": puntos_color,
            "tamano": puntos_tamano,
            "sin_calibrar": sin_calibrar,
        },
        "motivo": "; ".join(partes),
        "advertencia": (
            "Puntaje heurístico orientativo (0-100), no una probabilidad validada."
        ),
    }


def elegibles(monturas, optica_id, forma_rostro, familia_color_piel,
              umbral=None, ancho_ojos_px=None, mm_por_px=None):
    """Filtra y ordena monturas elegibles de una óptica, varias o todas.

    `optica_id` puede ser un identificador, una lista de identificadores o None
    (todas las ópticas). El orden final es de mayor a menor recomendación.
    """
    if umbral is None:
        umbral = UMBRAL_COMPATIBILIDAD_POR_DEFECTO
    if optica_id is None:
        permitidas = None
    elif isinstance(optica_id, str):
        permitidas = {optica_id}
    else:
        permitidas = set(optica_id)
    resultados = []
    descartes = {"otra_optica": 0, "inactiva": 0, "sin_stock": 0, "bajo_umbral": 0}

    for montura in monturas:
        if permitidas is not None and montura.get("optica_id") not in permitidas:
            descartes["otra_optica"] += 1
            continue
        if not montura.get("activa"):
            descartes["inactiva"] += 1
            continue
        if int(montura.get("stock", 0)) <= 0:
            descartes["sin_stock"] += 1
            continue
        evaluacion = puntaje_montura(
            montura, forma_rostro, familia_color_piel, ancho_ojos_px, mm_por_px
        )
        if evaluacion["puntaje"] < umbral:
            descartes["bajo_umbral"] += 1
            continue
        prioridad = evaluacion["puntaje"] + (
            BONO_IMPULSO if montura.get("impulsar") else 0
        )
        resultados.append({
            "montura": montura,
            "puntaje": evaluacion["puntaje"],
            "prioridad": prioridad,
            "motivo": evaluacion["motivo"],
            "detalle": evaluacion["detalle"],
            "impulsada": bool(montura.get("impulsar")),
            "advertencia": evaluacion["advertencia"],
        })

    resultados.sort(
        key=lambda r: (-r["prioridad"], -r["puntaje"], r["montura"].get("precio", 0))
    )
    return {
        "elegibles": resultados,
        "descartes": descartes,
        "umbral": umbral,
        "nota_impulso": (
            "Las monturas impulsadas suman 2 puntos de prioridad solo como "
            "desempate entre elegibles; el porcentaje mostrado no se modifica."
        ),
    }
