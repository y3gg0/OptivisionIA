"""Genera data/seed.json y data/estado.json con datos ficticios reproducibles.

Catálogo de demostración: GNO (4 monturas) y EcoLen (8 monturas). Las métricas
de actividad arrancan en cero: solo existen catálogo, cuentas y configuración.

Uso:
    python scripts/seed_demo.py               # crea estado solo si no existe
    python scripts/seed_demo.py --forzar      # sobrescribe el estado (destructivo)
"""
from __future__ import annotations

import json
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path

RAIZ = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(RAIZ))

from core import cuentas, almacenamiento  # noqa: E402

AHORA = datetime.now(timezone.utc)


def hace(dias, hora=11):
    base = AHORA - timedelta(days=dias)
    return base.replace(hour=hora, minute=15, second=0, microsecond=0).astimezone().isoformat()


OPTICAS = [
    {
        "id": "OPT01",
        "nombre_comercial": "GNO",
        "ruc": "20512345678",
        "correo": "gno@demo.local",
        "estado": "activa",
        "fecha_alta": hace(60, 9),
    },
    {
        "id": "OPT02",
        "nombre_comercial": "EcoLen",
        "ruc": "20698765432",
        "correo": "ecolen@demo.local",
        "estado": "activa",
        "fecha_alta": hace(45, 10),
    },
]


def montura(id_, optica, marca, modelo, forma, estilo, material, color, familia,
            formas_comp, ancho_tot, ancho_lente, alto_lente, puente,
            precio, compra, stock, activa=True, impulsar=False, alta=10,
            ultima_venta=None):
    return {
        "id": id_,
        "optica_id": optica,
        "marca": marca,
        "modelo": modelo,
        "forma": forma,
        "estilo": estilo,
        "material": material,
        "color_nombre": color,
        "color": color.lower(),
        "familia_color": familia,
        "formas_comp": formas_comp,
        "ancho_tot_mm": ancho_tot,
        "ancho_lente_mm": ancho_lente,
        "alto_lente_mm": alto_lente,
        "puente_mm": puente,
        "precio": int(precio * 100),
        "precio_compra": int(compra * 100) if compra is not None else None,
        "stock": stock,
        "activa": activa,
        "impulsar": impulsar,
        "imagen": "/static/monturas/{}.png".format(id_.lower()),
        "fecha_alta": hace(alta, 10),
        "ultima_venta": hace(ultima_venta, 12) if ultima_venta is not None else None,
    }


MONTURAS = [
    # GNO · 4 monturas, todas de modelo distinto
    montura("G101", "OPT01", "GNO", "Aura", "ovalado", "moderno", "acetato",
            "Negro mate", "neutra", ["cuadrado", "diamante"],
            136, 51, 40, 18, 219, 110, 6, impulsar=True, alta=8),
    montura("G102", "OPT01", "GNO", "Nova", "gato", "elegante", "metal",
            "Dorado", "calida", ["ovalado", "redondo"],
            140, 53, 44, 19, 289, 160, 4, alta=12),
    montura("G103", "OPT01", "GNO", "Vector", "rectangular", "clasico", "acetato",
            "Carey", "calida", ["ovalado", "redondo"],
            138, 52, 38, 18, 199, 95, 7, alta=6),
    montura("G104", "OPT01", "GNO", "Zenit", "redondo", "moderno", "titanio",
            "Plata", "fria", ["cuadrado", "oblongo"],
            134, 50, 42, 18, 329, 190, 3, alta=15),
    # EcoLen · 8 monturas, todas de modelo distinto
    montura("E201", "OPT02", "EcoLen", "Brisa", "redondo", "clasico", "acetato",
            "Carey claro", "calida", ["cuadrado", "oblongo"],
            133, 49, 41, 19, 189, 90, 8, alta=5),
    montura("E202", "OPT02", "EcoLen", "Duna", "ovalado", "elegante", "metal",
            "Dorado", "calida", ["cuadrado", "diamante"],
            139, 52, 40, 20, 269, 140, 5, alta=9),
    montura("E203", "OPT02", "EcoLen", "Faro", "rectangular", "deportivo", "acero",
            "Azul marino", "fria", ["ovalado", "redondo"],
            145, 55, 38, 17, 179, 85, 6, alta=7),
    montura("E204", "OPT02", "EcoLen", "Gala", "gato", "moderno", "acetato",
            "Negro brillante", "neutra", ["ovalado", "diamante"],
            142, 54, 45, 18, 249, 130, 4, impulsar=True, alta=11),
    montura("E205", "OPT02", "EcoLen", "Halo", "diamante", "elegante", "acetato",
            "Cristal", "neutra", ["redondo", "corazon"],
            137, 51, 43, 19, 239, 120, 3, alta=13),
    montura("E206", "OPT02", "EcoLen", "Iris", "cuadrado", "clasico", "acetato",
            "Carey oscuro", "calida", ["ovalado", "redondo"],
            141, 53, 41, 18, 209, 100, 7, alta=4),
    montura("E207", "OPT02", "EcoLen", "Jade", "aviador", "deportivo", "metal",
            "Gris humo", "fria", ["ovalado", "corazon"],
            146, 56, 47, 16, 259, 145, 5, alta=10),
    montura("E208", "OPT02", "EcoLen", "Koa", "oblongo", "moderno", "titanio",
            "Negro grafito", "neutra", ["cuadrado", "diamante"],
            135, 50, 39, 18, 309, 175, 2, alta=14),
]

# Sin actividad: recomendaciones, pruebas, ventas, ingresos y capital parten en 0.
EVENTOS = []

CONFIGURACION = {
    "moneda": "PEN",
    "zona_horaria": "America/Lima",
    "umbral_baja_rotacion_dias": 90,
    "stock_bajo": 2,
    "compatibilidad_minima": 60,
    "version_aviso_consentimiento": "aviso-v1-2026-11",
    "version_demo": "1.0.0",
}


def construir():
    datos = {
        "version": 1,
        "moneda": "PEN",
        "opticas": json.loads(json.dumps(OPTICAS)),
        "cuentas": [],
        "monturas": json.loads(json.dumps(MONTURAS)),
        "eventos": json.loads(json.dumps(EVENTOS)),
        "consentimientos": [
            {"id": "cons-semilla-1", "sesion_id": "demo", "version_aviso": "aviso-v1-2026-11",
             "fecha": hace(1, 9), "finalidad": "analisis facial orientativo"},
        ],
        "selecciones": [],
        "incidencias": [],
        "configuracion": dict(CONFIGURACION),
    }
    cuentas.crear_cuenta(datos, "GNO", "gno@demo.local", "Demo1234",
                         "optica", "OPT01", "20512345678")
    cuentas.crear_cuenta(datos, "EcoLen", "ecolen@demo.local", "Demo1234",
                         "optica", "OPT02", "20698765432")
    cuentas.crear_cuenta(datos, "Lucía Ramos", "trabajador.gno@demo.local", "Trabajo1234",
                         "trabajador", "OPT01")
    cuentas.crear_cuenta(datos, "Diego Flores", "trabajador.ecolen@demo.local", "Trabajo1234",
                         "trabajador", "OPT02")
    cuentas.crear_cuenta(datos, "Administración OptiVision", "admin@demo.local",
                         "Admin1234", "admin", None, None)
    for cuenta in datos["cuentas"]:
        cuenta.pop("recuperacion", None)
    return datos


def main():
    forzar = "--forzar" in sys.argv
    datos = construir()
    almacenamiento.DATA_DIR.mkdir(parents=True, exist_ok=True)
    almacenamiento.ARCHIVO_SEED.write_text(
        json.dumps(datos, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    print("seed.json escrito · {} monturas · {} eventos".format(
        len(datos["monturas"]), len(datos["eventos"])))

    if almacenamiento.ARCHIVO_ESTADO.exists() and not forzar:
        print("estado.json ya existe; no se sobrescribe. Usa --forzar para regenerar.")
        return
    if almacenamiento.ARCHIVO_ESTADO.exists() and forzar:
        print("Sobrescribiendo estado.json (--forzar).")
    almacenamiento.guardar_datos(json.loads(json.dumps(datos)))
    print("estado.json generado.")
    print("Cuentas demo: gno@demo.local / Demo1234 · ecolen@demo.local / Demo1234 · "
          "admin@demo.local / Admin1234")


if __name__ == "__main__":
    main()
