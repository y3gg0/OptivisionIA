"""Pruebas de API con estado aislado en un directorio temporal."""

import copy
import io
import json
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path

RAIZ = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(RAIZ))

import pytest  # noqa: E402

import app as appmod  # noqa: E402
from core import cuentas, almacenamiento  # noqa: E402


def _montura(id_, optica, stock, activa=True, impulsar=False, compra=10000):
    ahora = datetime.now(timezone.utc)
    return {
        "id": id_, "optica_id": optica, "marca": "Demo", "modelo": id_,
        "forma": "cuadrado", "estilo": "clasico", "material": "acetato",
        "color_nombre": "Negro mate", "color": "negro mate",
        "familia_color": "neutra", "formas_comp": ["ovalado", "redondo"],
        "ancho_tot_mm": 138, "ancho_lente_mm": 52, "alto_lente_mm": 38,
        "puente_mm": 18, "precio": 18900, "precio_compra": compra,
        "stock": stock, "activa": activa, "impulsar": impulsar,
        "imagen": "/static/monturas/{}.png".format(id_.lower()),
        "fecha_alta": (ahora - timedelta(days=200)).isoformat(timespec="seconds"),
        "ultima_venta": (ahora - timedelta(days=120)).isoformat(timespec="seconds"),
    }


def estado():
    datos = {
        "version": 1,
        "moneda": "PEN",
        "opticas": [
            {"id": "OPT01", "nombre_comercial": "Visión Clara", "ruc": "20512345678",
             "correo": "optica01@demo.local", "estado": "activa",
             "fecha_alta": "2026-01-10T10:00:00-05:00"},
            {"id": "OPT02", "nombre_comercial": "Lentes del Sur", "ruc": "20698765432",
             "correo": "optica02@demo.local", "estado": "activa",
             "fecha_alta": "2026-02-10T10:00:00-05:00"},
        ],
        "cuentas": [],
        "monturas": [
            _montura("A101", "OPT01", 3),
            _montura("B202", "OPT01", 9, activa=False),
            _montura("C303", "OPT01", 0),
            _montura("D404", "OPT01", 2, impulsar=True),
            _montura("G707", "OPT02", 4),
        ],
        "eventos": [],
        "consentimientos": [],
        "selecciones": [],
        "incidencias": [],
        "configuracion": {
            "moneda": "PEN", "zona_horaria": "America/Lima",
            "umbral_baja_rotacion_dias": 90, "stock_bajo": 2,
            "compatibilidad_minima": 60, "version_aviso_consentimiento": "aviso-v1",
            "version_demo": "test",
        },
    }
    cuentas.crear_cuenta(datos, "Visión Clara", "optica01@demo.local", "Demo1234",
                         "optica", "OPT01", "20512345678")
    cuentas.crear_cuenta(datos, "Admin", "admin@demo.local", "Admin1234", "admin")
    return datos


@pytest.fixture()
def cliente(tmp_path, monkeypatch):
    monkeypatch.setattr(almacenamiento, "DATA_DIR", tmp_path)
    monkeypatch.setattr(almacenamiento, "ARCHIVO_ESTADO", tmp_path / "estado.json")
    monkeypatch.setattr(almacenamiento, "ARCHIVO_SEED", tmp_path / "seed.json")
    monkeypatch.setattr(almacenamiento, "ARCHIVO_BACKUP", tmp_path / "estado.json.bak")
    monkeypatch.setattr(cuentas, "ARCHIVO_BUZON", tmp_path / "buzon.json")
    almacenamiento.guardar_datos(copy.deepcopy(estado()))
    appmod.app.config.update(TESTING=True)
    with appmod.app.test_client() as navegador:
        yield navegador


def iniciar_sesion(cliente, correo, clave):
    respuesta = cliente.post("/api/login", json={"correo": correo, "clave": clave})
    assert respuesta.status_code == 200, respuesta.get_json()
    return respuesta


def leer():
    return almacenamiento.cargar_datos()


# --------------------------------------------------------------------------
# Público
# --------------------------------------------------------------------------

def test_health(cliente):
    respuesta = cliente.get("/api/health")
    assert respuesta.status_code == 200
    assert respuesta.get_json()["estado"] == "ok"


def test_catalogo_publico_solo_activos(cliente):
    respuesta = cliente.get("/api/catalogo/OPT01")
    assert respuesta.status_code == 200
    ids = [m["id"] for m in respuesta.get_json()["monturas"]]
    assert "A101" in ids
    assert "B202" not in ids


def test_catalogo_de_optica_suspendida_es_403(cliente):
    def suspender(datos):
        datos["opticas"][0]["estado"] = "suspendida"
    almacenamiento.transaccion(suspender)
    assert cliente.get("/api/catalogo/OPT01").status_code == 403


def test_consentimiento_exige_aceptacion(cliente):
    assert cliente.post("/api/consentimiento", json={}).status_code == 400
    respuesta = cliente.post("/api/consentimiento", json={
        "aceptado": True, "sesion_id": "s-1", "version_aviso": "aviso-v1",
    })
    assert respuesta.status_code == 201
    datos = leer()
    assert len(datos["consentimientos"]) == 1
    assert "imagen" not in datos["consentimientos"][0]


def test_recomendar_devuelve_motivo_y_solo_elegibles(cliente):
    respuesta = cliente.post("/api/recomendar", json={
        "optica_id": "OPT01", "forma": "ovalado", "familia_color_piel": "neutra",
    })
    assert respuesta.status_code == 200
    cuerpo = respuesta.get_json()
    ids = [fila["montura"]["id"] for fila in cuerpo["recomendaciones"]]
    assert set(ids) == {"A101", "D404"}
    assert cuerpo["descartes"]["inactiva"] == 1
    assert cuerpo["descartes"]["sin_stock"] == 1
    assert all("motivo" in fila and fila["puntaje"] > 0 for fila in cuerpo["recomendaciones"])


def test_recomendar_rechaza_forma_invalida(cliente):
    respuesta = cliente.post("/api/recomendar", json={
        "optica_id": "OPT01", "forma": "triangular", "familia_color_piel": "neutra",
    })
    assert respuesta.status_code == 400


def test_evento_idempotente(cliente):
    cuerpo = {"id": "ev-1", "optica_id": "OPT01", "tipo": "prueba",
              "montura_id": "A101", "sesion_id": "s-1"}
    assert cliente.post("/api/eventos", json=cuerpo).status_code == 201
    assert cliente.post("/api/eventos", json=cuerpo).status_code == 201
    assert len(leer()["eventos"]) == 1


# --------------------------------------------------------------------------
# Sesión y permisos
# --------------------------------------------------------------------------

def test_panel_requiere_sesion(cliente):
    assert cliente.get("/api/optica/monturas").status_code == 401


def test_login_generico_con_clave_erronea(cliente):
    respuesta = cliente.post("/api/login", json={
        "correo": "optica01@demo.local", "clave": "incorrecta",
    })
    assert respuesta.status_code == 401
    assert "incorrectas" in respuesta.get_json()["error"].lower()


def test_clave_guardada_como_hash(cliente):
    cuenta = leer()["cuentas"][0]
    assert cuenta["clave_hash"].startswith("pbkdf2_sha256$")
    assert "Demo1234" not in json.dumps(cuenta)


def test_acceso_cruzado_entre_opticas_es_rechazado(cliente):
    iniciar_sesion(cliente, "optica01@demo.local", "Demo1234")
    respuesta = cliente.patch("/api/optica/monturas/G707", json={"stock": 99})
    assert respuesta.status_code == 404


def test_registro_rechaza_correo_duplicado(cliente):
    cuerpo = {"nombre": "Otra", "ruc": "20999999999",
              "correo": "optica01@demo.local", "clave": "Demo12345"}
    respuesta = cliente.post("/api/registro", json=cuerpo)
    assert respuesta.status_code == 400
    assert "correo" in respuesta.get_json()["campos"]


def test_registro_valida_ruc(cliente):
    cuerpo = {"nombre": "Nueva", "ruc": "123", "correo": "nueva@demo.local",
              "clave": "Demo12345"}
    assert cliente.post("/api/registro", json=cuerpo).status_code == 400


# --------------------------------------------------------------------------
# Catálogo, ventas y reportes
# --------------------------------------------------------------------------

def test_venta_descuenta_stock_y_rechaza_sin_stock(cliente):
    iniciar_sesion(cliente, "optica01@demo.local", "Demo1234")
    respuesta = cliente.post("/api/optica/ventas", json={
        "montura_id": "A101", "id": "venta-1",
    })
    assert respuesta.status_code == 201
    assert respuesta.get_json()["stock_restante"] == 2

    sin_stock = cliente.post("/api/optica/ventas", json={"montura_id": "C303"})
    assert sin_stock.status_code == 400


def test_importacion_reporta_filas_invalidas(cliente):
    iniciar_sesion(cliente, "optica01@demo.local", "Demo1234")
    encabezados = ("marca,modelo,forma,estilo,material,color,familia_color,"
                   "formas_comp,ancho_tot_mm,ancho_lente_mm,alto_lente_mm,"
                   "puente_mm,precio,precio_compra,stock\n")
    filas = (
        "Nueva,Uno,cuadrado,clasico,acetato,Negro,neutra,ovalado,140,52,40,18,199,90,4\n"
        "Nueva,Dos,redondo,moderno,metal,Carey,calida,cuadrado,136,50,42,19,249,120,3\n"
        "Nueva,Tres,inesperado,clasico,acetato,Negro,neutra,ovalado,140,52,40,18,199,90,4\n"
    )
    respuesta = cliente.post("/api/optica/importar", data={
        "archivo": (io.BytesIO((encabezados + filas).encode("utf-8")), "lote.csv"),
    }, content_type="multipart/form-data")
    assert respuesta.status_code == 201
    cuerpo = respuesta.get_json()
    assert cuerpo["importadas"] == 2
    assert len(cuerpo["errores"]) == 1
    assert cuerpo["errores"][0]["fila"] == 4


def test_descargas_pdf_csv_y_qr(cliente):
    iniciar_sesion(cliente, "optica01@demo.local", "Demo1234")
    pdf = cliente.get("/api/optica/reporte.pdf")
    assert pdf.status_code == 200
    assert pdf.data.startswith(b"%PDF")
    csv = cliente.get("/api/optica/reporte.csv")
    assert csv.status_code == 200
    assert "optica,fecha" in csv.data.decode("utf-8-sig")
    qr = cliente.get("/api/optica/qr")
    assert qr.status_code == 200
    assert qr.mimetype == "image/png"
    assert qr.data.startswith(b"\x89PNG")


def test_dashboard_reporta_capital_con_costo_de_compra(cliente):
    iniciar_sesion(cliente, "optica01@demo.local", "Demo1234")
    cuerpo = cliente.get("/api/optica/dashboard").get_json()
    # A101 (3), B202 inactiva (9) y D404 (2) superan 90 días sin venta con stock:
    # el capital usa costo de compra, también para stock inactivo (14 * 100 soles).
    assert cuerpo["metricas"]["tarjetas"]["capital_inmovilizado"] == 14 * 10000
    assert cuerpo["umbral_dias"] == 90


def test_edicion_actualiza_precio_y_stock(cliente):
    iniciar_sesion(cliente, "optica01@demo.local", "Demo1234")
    respuesta = cliente.patch("/api/optica/monturas/A101", json={
        "precio": "199.90", "stock": 7,
    })
    assert respuesta.status_code == 200
    assert respuesta.get_json()["montura"]["precio"] == 19990
    assert respuesta.get_json()["montura"]["stock"] == 7


def test_stock_negativo_es_rechazado(cliente):
    iniciar_sesion(cliente, "optica01@demo.local", "Demo1234")
    respuesta = cliente.patch("/api/optica/monturas/A101", json={"stock": -1})
    assert respuesta.status_code == 400


# --------------------------------------------------------------------------
# Selección compartida
# --------------------------------------------------------------------------

def test_seleccion_compartida_sin_datos_personales(cliente):
    respuesta = cliente.post("/api/selecciones", json={
        "optica_id": "OPT01", "montura_ids": ["A101", "D404"], "sesion_id": "s-1",
    })
    assert respuesta.status_code == 201
    token = respuesta.get_json()["seleccion"]["token"]
    publica = cliente.get("/api/selecciones/" + token)
    assert publica.status_code == 200
    texto = json.dumps(publica.get_json())
    assert "sesion_id" not in texto
    assert "foto" not in texto.lower()


def test_seleccion_bloquea_cuarta_montura(cliente):
    respuesta = cliente.post("/api/selecciones", json={
        "optica_id": "OPT01", "montura_ids": ["A101", "D404", "C303", "B202"],
    })
    assert respuesta.status_code == 400


def test_seleccion_vencida_no_es_accesible(cliente):
    respuesta = cliente.post("/api/selecciones", json={
        "optica_id": "OPT01", "montura_ids": ["A101", "D404"],
    })
    token = respuesta.get_json()["seleccion"]["token"]

    def vencer(datos):
        for seleccion in datos["selecciones"]:
            seleccion["vence"] = (
                datetime.now(timezone.utc) - timedelta(days=1)
            ).isoformat(timespec="seconds")
    almacenamiento.transaccion(vencer)
    assert cliente.get("/api/selecciones/" + token).status_code == 404


# --------------------------------------------------------------------------
# Administración
# --------------------------------------------------------------------------

def test_admin_suspende_y_reactiva_conservando_catalogo(cliente):
    iniciar_sesion(cliente, "admin@demo.local", "Admin1234")
    assert cliente.patch("/api/admin/opticas/OPT02",
                         json={"estado": "suspendida"}).status_code == 200
    assert cliente.get("/cliente/OPT02").status_code == 404
    assert cliente.get("/api/catalogo/OPT02").status_code == 403

    assert cliente.patch("/api/admin/opticas/OPT02",
                         json={"estado": "activa"}).status_code == 200
    assert cliente.get("/cliente/OPT02").status_code == 200
    catalogo = cliente.get("/api/catalogo/OPT02").get_json()
    assert [m["id"] for m in catalogo["monturas"]] == ["G707"]


def test_monitoreo_umbral_15_por_ciento(cliente):
    def sembrar(fallos):
        datos = leer()
        datos["eventos"] = []
        for indice in range(100 - fallos):
            datos["eventos"].append({
                "id": "a-{}".format(indice), "optica_id": "OPT01",
                "tipo": "analisis", "fecha": almacenamiento.ahora_iso(),
                "montura_ids": [], "montura_id": None,
            })
        for indice in range(fallos):
            datos["eventos"].append({
                "id": "f-{}".format(indice), "optica_id": "OPT01",
                "tipo": "fallo", "motivo_fallo": "Iluminación insuficiente",
                "fecha": almacenamiento.ahora_iso(), "montura_ids": [], "montura_id": None,
            })
        almacenamiento.guardar_datos(datos)

    iniciar_sesion(cliente, "admin@demo.local", "Admin1234")
    sembrar(15)
    datos = cliente.get("/api/admin/monitoreo").get_json()["monitoreo"]
    optica = next(f for f in datos if f["optica_id"] == "OPT01")
    assert optica["porcentaje_fallido"] == 15.0
    assert optica["alerta"] is False

    sembrar(16)
    datos = cliente.get("/api/admin/monitoreo").get_json()["monitoreo"]
    optica = next(f for f in datos if f["optica_id"] == "OPT01")
    assert optica["porcentaje_fallido"] == 16.0
    assert optica["alerta"] is True
    assert optica["motivo_frecuente"] == "Iluminación insuficiente"


def test_admin_no_puede_usar_endpoints_de_optica_sin_optica_id(cliente):
    iniciar_sesion(cliente, "admin@demo.local", "Admin1234")
    assert cliente.get("/api/optica/dashboard").status_code == 400
    assert cliente.get("/api/optica/dashboard?optica_id=OPT01").status_code == 200


def test_reset_requiere_confirmacion(cliente):
    iniciar_sesion(cliente, "admin@demo.local", "Admin1234")
    assert cliente.post("/api/admin/reset", json={}).status_code == 400


def test_logout_invalida_sesion(cliente):
    iniciar_sesion(cliente, "optica01@demo.local", "Demo1234")
    assert cliente.post("/api/logout").status_code == 200
    assert cliente.get("/api/optica/monturas").status_code == 401
