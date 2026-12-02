"""Pruebas del motor de recomendación (puntaje heurístico y elegibilidad)."""

import sys
from pathlib import Path

RAIZ = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(RAIZ))

from core import recomendador  # noqa: E402


def montura(id_, optica="OPT01", forma="cuadrado", familia="neutra",
            activa=True, stock=5, impulsar=False, precio=18900,
            formas_comp=None, ancho=138):
    return {
        "id": id_,
        "optica_id": optica,
        "marca": "Demo",
        "modelo": id_,
        "forma": forma,
        "familia_color": familia,
        "formas_comp": formas_comp if formas_comp is not None else ["ovalado"],
        "activa": activa,
        "stock": stock,
        "impulsar": impulsar,
        "precio": precio,
        "ancho_tot_mm": ancho,
    }


def test_puntaje_compatible_color_mismo_y_sin_calibrar():
    resultado = recomendador.puntaje_montura(
        montura("A101", familia="calida"), "ovalado", "calida"
    )
    assert resultado["puntaje"] == 55 + 25 + 12
    assert resultado["compatible_forma"] is True
    assert "sin calibrar" in resultado["motivo"]
    assert resultado["detalle"]["sin_calibrar"] is True


def test_puntaje_forma_distinta_color_neutro():
    resultado = recomendador.puntaje_montura(
        montura("B202", familia="neutra"), "redondo", "calida"
    )
    assert resultado["puntaje"] == 12 + 18 + 12
    assert resultado["compatible_forma"] is False


def test_puntaje_color_de_familia_distinta():
    resultado = recomendador.puntaje_montura(
        montura("B202", familia="fria"), "ovalado", "calida"
    )
    assert resultado["detalle"]["color"] == 8


def test_puntaje_con_calibracion_y_tamano_grande():
    # Rostro estimado: 60 px * 0.42 mm/px * 1.5 = 37.8 mm; montura de 138 mm.
    resultado = recomendador.puntaje_montura(
        montura("C303", familia="neutra", ancho=138), "ovalado", "neutra",
        ancho_ojos_px=60, mm_por_px=0.42,
    )
    assert resultado["detalle"]["sin_calibrar"] is False
    assert resultado["detalle"]["tamano"] == 0


def test_elegibilidad_excluye_inactivas_agotadas_y_otra_optica():
    monturas = [
        montura("A101", stock=5),
        montura("B202", activa=False, stock=9),
        montura("C303", stock=0),
        montura("G707", optica="OPT02", stock=4),
    ]
    resultado = recomendador.elegibles(monturas, "OPT01", "ovalado", "neutra")
    ids = [fila["montura"]["id"] for fila in resultado["elegibles"]]
    assert ids == ["A101"]
    assert resultado["descartes"] == {
        "otra_optica": 1, "inactiva": 1, "sin_stock": 1, "bajo_umbral": 0,
    }


def test_elegibilidad_sin_compatibles_devuelve_lista_vacia():
    monturas = [montura("A101", formas_comp=["diamante"], familia="fria")]
    resultado = recomendador.elegibles(
        monturas, "OPT01", "ovalado", "calida", umbral=60
    )
    assert resultado["elegibles"] == []
    assert resultado["descartes"]["bajo_umbral"] == 1


def test_impulso_solo_desempata_sin_cambiar_porcentaje():
    monturas = [
        montura("A101", familia="calida", impulsar=False),
        montura("D404", familia="calida", impulsar=True),
    ]
    resultado = recomendador.elegibles(monturas, "OPT01", "ovalado", "calida")
    primero = resultado["elegibles"][0]
    assert primero["montura"]["id"] == "D404"
    assert primero["puntaje"] == resultado["elegibles"][1]["puntaje"]
    assert primero["impulsada"] is True
