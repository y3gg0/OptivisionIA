"""Pruebas de inventario: stock, rotación y capital inmovilizado."""

import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path

RAIZ = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(RAIZ))

import pytest  # noqa: E402

from core import inventario  # noqa: E402


def crear_montura(id_="A101", stock=3, compra=10000, dias=10):
    ahora = datetime.now(timezone.utc)
    return {
        "id": id_,
        "optica_id": "OPT01",
        "marca": "Demo",
        "modelo": id_,
        "forma": "cuadrado",
        "estilo": "clasico",
        "color_nombre": "Negro",
        "precio": 18900,
        "precio_compra": compra,
        "stock": stock,
        "activa": True,
        "impulsar": False,
        "fecha_alta": (ahora - timedelta(days=200)).isoformat(timespec="seconds"),
        "ultima_venta": (ahora - timedelta(days=dias)).isoformat(timespec="seconds"),
    }


def estado_base(monturas):
    return {
        "version": 1,
        "moneda": "PEN",
        "opticas": [{"id": "OPT01", "nombre_comercial": "Demo", "estado": "activa"}],
        "cuentas": [],
        "monturas": monturas,
        "eventos": [],
        "consentimientos": [],
        "selecciones": [],
        "incidencias": [],
        "configuracion": {"umbral_baja_rotacion_dias": 90},
    }


def test_venta_descuenta_una_unidad():
    datos = estado_base([crear_montura(stock=3)])
    evento, creada = inventario.registrar_venta(
        datos, "OPT01", {"montura_id": "A101", "id": "v-1"}
    )
    assert creada is True
    assert datos["monturas"][0]["stock"] == 2
    assert evento["precio_venta"] == 18900


def test_venta_sin_stock_es_rechazada():
    datos = estado_base([crear_montura(stock=0)])
    with pytest.raises(ValueError):
        inventario.registrar_venta(datos, "OPT01", {"montura_id": "A101"})


def test_venta_repetida_no_descuenta_dos_veces():
    datos = estado_base([crear_montura(stock=3)])
    inventario.registrar_venta(datos, "OPT01", {"montura_id": "A101", "id": "v-1"})
    evento, creada = inventario.registrar_venta(
        datos, "OPT01", {"montura_id": "A101", "id": "v-1"}
    )
    assert creada is False
    assert datos["monturas"][0]["stock"] == 2
    assert len(datos["eventos"]) == 1


def test_venta_de_otra_optica_es_rechazada():
    datos = estado_base([crear_montura()])
    with pytest.raises(LookupError):
        inventario.registrar_venta(datos, "OPT02", {"montura_id": "A101"})


def test_umbral_baja_rotacion_es_estricto():
    ahora = datetime.now(timezone.utc)
    montura = crear_montura(dias=0)
    montura["ultima_venta"] = (ahora - timedelta(days=90)).isoformat(timespec="seconds")
    assert inventario.es_baja_rotacion(montura, 90, ahora) is False
    montura["ultima_venta"] = (ahora - timedelta(days=91)).isoformat(timespec="seconds")
    assert inventario.es_baja_rotacion(montura, 90, ahora) is True
    montura["ultima_venta"] = (ahora - timedelta(days=105)).isoformat(timespec="seconds")
    assert inventario.es_baja_rotacion(montura, 90, ahora) is True


def test_capital_inmovilizado_suma_costo_por_stock():
    ahora = datetime.now(timezone.utc)
    a101 = crear_montura("A101", stock=5, compra=10000, dias=120)
    c303 = crear_montura("C303", stock=4, compra=15000, dias=120)
    resultado = inventario.capital_inmovilizado([a101, c303], 90, ahora)
    assert resultado["total"] == 10000 * 5 + 15000 * 4
    assert resultado["faltan_costos"] == []


def test_capital_avisa_cuando_falta_costo():
    ahora = datetime.now(timezone.utc)
    montura = crear_montura("E505", stock=2, compra=None, dias=140)
    resultado = inventario.capital_inmovilizado([montura], 90, ahora)
    assert resultado["total"] == 0
    assert resultado["faltan_costos"] == ["E505"]
    assert "no se reemplazan por el precio de venta" in resultado["aviso"]


def test_capital_ignora_monturas_sin_stock():
    ahora = datetime.now(timezone.utc)
    montura = crear_montura("F606", stock=0, compra=9000, dias=200)
    resultado = inventario.capital_inmovilizado([montura], 90, ahora)
    assert resultado["total"] == 0
