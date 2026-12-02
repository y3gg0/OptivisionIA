"""OptiVision IA · servidor local Flask.

Demo B2B2C para ópticas: análisis facial orientativo, recomendación, probador
virtual en vivo y gestión comercial. Persistencia exclusiva en JSON local.
"""
from __future__ import annotations

import csv
import io
import json
import os
import secrets
from datetime import datetime, timezone
from functools import wraps
from pathlib import Path

from flask import (Flask, abort, jsonify, redirect, render_template, request,
                   send_file, session, url_for)
from werkzeug.exceptions import HTTPException

from core import cuentas, inventario, recomendador, reportes, almacenamiento, validaciones
from core.validaciones import ErrorValidacion

BASE_DIR = Path(__file__).resolve().parent
SECRETO = almacenamiento.DATA_DIR / ".flask_secret"
MAX_IMPORTACION = 2 * 1024 * 1024

app = Flask(__name__, static_folder="static", template_folder="templates")
app.config["MAX_CONTENT_LENGTH"] = 8 * 1024 * 1024
app.config["JSON_SORT_KEYS"] = False
app.json.ensure_ascii = False


def _cargar_secreto():
    almacenamiento.DATA_DIR.mkdir(parents=True, exist_ok=True)
    if SECRETO.exists():
        valor = SECRETO.read_text(encoding="utf-8").strip()
        if len(valor) >= 32:
            return valor
    valor = secrets.token_hex(32)
    SECRETO.write_text(valor, encoding="utf-8")
    try:
        SECRETO.chmod(0o600)
    except OSError:
        pass
    return valor


app.secret_key = _cargar_secreto()


# --------------------------------------------------------------------------
# Errores y utilidades
# --------------------------------------------------------------------------

@app.errorhandler(ErrorValidacion)
def _error_validacion(exc):
    return jsonify({"error": "Datos inválidos", "campos": exc.errores}), 400


@app.errorhandler(almacenamiento.EstadoCorrupto)
def _error_corrupto(exc):
    return jsonify({
        "error": "El estado local está dañado y no se sobrescribió.",
        "detalle": str(exc),
        "solucion": "Restaura data/estado.json.bak o ejecuta el reset de demo.",
    }), 500


@app.errorhandler(almacenamiento.ErrorAlmacenamiento)
def _error_almacenamiento(exc):
    return jsonify({"error": str(exc)}), 500


@app.errorhandler(LookupError)
def _error_no_encontrado(exc):
    if request.path.startswith("/api/"):
        return jsonify({"error": str(exc) or "Recurso no encontrado."}), 404
    abort(404)


@app.errorhandler(ValueError)
def _error_valor(exc):
    """Errores de regla de negocio (por ejemplo venta sin stock)."""
    if request.path.startswith("/api/"):
        return jsonify({"error": str(exc)}), 400
    abort(400)


@app.errorhandler(HTTPException)
def _error_http(exc):
    if request.path.startswith("/api/"):
        return jsonify({"error": exc.description or exc.name}), exc.code
    return exc


def _json():
    datos = request.get_json(silent=True)
    if datos is None:
        raise ErrorValidacion("El cuerpo debe ser JSON válido.")
    if not isinstance(datos, dict):
        raise ErrorValidacion("El cuerpo debe ser un objeto JSON.")
    return datos


def _cuenta_actual(datos):
    cuenta_id = session.get("cuenta_id")
    if not cuenta_id:
        return None
    for cuenta in datos["cuentas"]:
        if cuenta["id"] == cuenta_id and cuenta.get("estado") == "activo":
            return cuenta
    return None


def requiere_rol(*roles):
    def decorador(funcion):
        @wraps(funcion)
        def envoltura(*args, **kwargs):
            datos = almacenamiento.cargar_datos()
            cuenta = _cuenta_actual(datos)
            if cuenta is None:
                return jsonify({"error": "Sesión no válida o vencida."}), 401
            if roles and cuenta["rol"] not in roles:
                return jsonify({"error": "No tienes permiso para esta acción."}), 403
            if cuenta["rol"] == "optica":
                optica = almacenamiento.buscar_optica(datos, cuenta.get("optica_id"))
                if optica is None or optica.get("estado") != "activa":
                    return jsonify({"error": "La óptica está suspendida."}), 403
            return funcion(cuenta, datos, *args, **kwargs)
        return envoltura
    return decorador


def _optica_de(cuenta, datos, optica_id=None):
    """Nunca confiar en la óptica declarada por el cliente: se deriva de la sesión."""
    if cuenta["rol"] == "optica":
        return cuenta.get("optica_id")
    if not optica_id:
        raise ErrorValidacion({"optica_id": "es obligatorio para el administrador"})
    if almacenamiento.buscar_optica(datos, optica_id) is None:
        raise LookupError("óptica no encontrada")
    return optica_id


def _montura_publica(montura):
    return {
        "id": montura["id"],
        "optica_id": montura["optica_id"],
        "marca": montura["marca"],
        "modelo": montura["modelo"],
        "forma": montura["forma"],
        "estilo": montura["estilo"],
        "material": montura["material"],
        "color_nombre": montura["color_nombre"],
        "familia_color": montura["familia_color"],
        "formas_comp": montura.get("formas_comp", []),
        "ancho_tot_mm": montura["ancho_tot_mm"],
        "ancho_lente_mm": montura["ancho_lente_mm"],
        "alto_lente_mm": montura["alto_lente_mm"],
        "puente_mm": montura["puente_mm"],
        "precio": montura["precio"],
        "stock": montura["stock"],
        "disponible": int(montura["stock"]) > 0 and bool(montura["activa"]),
        "activa": montura["activa"],
        "impulsar": bool(montura.get("impulsar")),
        "imagen": montura["imagen"],
    }


def _montura_admin(montura, umbral):
    datos = dict(montura)
    datos["dias_sin_venta"] = inventario.dias_sin_venta(montura)
    datos["baja_rotacion"] = inventario.es_baja_rotacion(montura, umbral)
    return datos


# --------------------------------------------------------------------------
# Páginas
# --------------------------------------------------------------------------

@app.route("/")
def portada():
    datos = almacenamiento.cargar_datos()
    return render_template(
        "portada.html",
        opticas=[o for o in datos["opticas"] if o.get("estado") == "activa"],
        configuracion=datos["configuracion"],
    )


@app.route("/cliente/<optica_id>")
def cliente(optica_id):
    datos = almacenamiento.cargar_datos()
    optica = almacenamiento.buscar_optica(datos, optica_id)
    if optica is None or optica.get("estado") != "activa":
        return render_template("optica-no-disponible.html", optica_id=optica_id), 404
    return render_template("cliente-flujo.html", optica=optica,
                           configuracion=datos["configuracion"])


@app.route("/optica")
def acceso_optica():
    return render_template("panel-optica.html", modo="acceso", optica=None)


@app.route("/optica/panel")
def panel_optica():
    return render_template("panel-optica.html", modo="panel", optica=None)


@app.route("/admin")
def acceso_admin():
    return render_template("panel-admin.html")


@app.route("/seleccion/<token>")
def seleccion_publica(token):
    try:
        datos = almacenamiento.cargar_datos()
    except almacenamiento.ErrorAlmacenamiento:
        return render_template("optica-no-disponible.html", optica_id=""), 500
    almacenamiento.expirar_selecciones(datos)
    seleccion = next((s for s in datos["selecciones"] if s["token"] == token), None)
    if seleccion is None:
        return render_template("seleccion-token.html", seleccion=None, monturas=[],
                               optica=None, vencida=True), 404
    optica = almacenamiento.buscar_optica(datos, seleccion["optica_id"])
    monturas = [
        _montura_publica(m) for m in datos["monturas"]
        if m["id"] in seleccion["montura_ids"]
    ]
    return render_template("seleccion-token.html", seleccion=seleccion, monturas=monturas,
                           optica=optica, vencida=False)


# --------------------------------------------------------------------------
# Catálogo público, consentimiento y análisis
# --------------------------------------------------------------------------

@app.get("/api/opticas")
def api_opticas():
    datos = almacenamiento.cargar_datos()
    return jsonify({
        "opticas": [
            {"id": o["id"], "nombre_comercial": o["nombre_comercial"]}
            for o in datos["opticas"] if o.get("estado") == "activa"
        ]
    })


@app.get("/api/catalogo/<optica_id>")
def api_catalogo(optica_id):
    datos = almacenamiento.cargar_datos()
    if not almacenamiento.opca_habilitada(datos, optica_id):
        return jsonify({"error": "Óptica no disponible."}), 403
    optica = almacenamiento.buscar_optica(datos, optica_id)
    umbral = datos["configuracion"]["stock_bajo"]
    monturas = [
        dict(_montura_publica(m), stock_bajo=int(m["stock"]) <= int(umbral))
        for m in datos["monturas"]
        if m["optica_id"] == optica_id and m.get("activa")
    ]
    return jsonify({
        "optica": {"id": optica["id"], "nombre_comercial": optica["nombre_comercial"]},
        "monturas": monturas,
        "stock_bajo": umbral,
    })


@app.get("/api/monturas-disponibles")
def api_monturas_disponibles():
    """Todas las monturas probables de las ópticas activas, sin filtro de forma."""
    datos = almacenamiento.cargar_datos()
    activas = {o["id"]: o["nombre_comercial"]
               for o in datos["opticas"] if o.get("estado") == "activa"}
    umbral = int(datos["configuracion"]["stock_bajo"])
    monturas = []
    for montura in datos["monturas"]:
        if montura["optica_id"] not in activas:
            continue
        if not montura.get("activa") or int(montura["stock"]) <= 0:
            continue
        monturas.append(dict(
            _montura_publica(montura),
            stock_bajo=int(montura["stock"]) <= umbral,
            optica_nombre=activas[montura["optica_id"]],
        ))
    monturas.sort(key=lambda m: (m["optica_nombre"], m["marca"], m["modelo"]))
    return jsonify({"monturas": monturas})


@app.post("/api/consentimiento")
def api_consentimiento():
    payload = _json()
    if payload.get("aceptado") is not True:
        raise ErrorValidacion({"aceptado": "debes aceptar el aviso para continuar"})

    def operacion(datos):
        registro = {
            "id": almacenamiento.nuevo_id("cons"),
            "sesion_id": str(payload.get("sesion_id") or "")[:64],
            "version_aviso": str(payload.get("version_aviso") or "v1")[:16],
            "fecha": almacenamiento.ahora_iso(),
            "finalidad": "analisis facial orientativo y prueba virtual en el navegador",
        }
        datos["consentimientos"].append(registro)
        return registro

    return jsonify({"consentimiento": almacenamiento.transaccion(operacion)}), 201


@app.post("/api/analisis")
def api_analisis():
    """Registro anónimo del resultado del análisis (sin imagen ni biométricos)."""
    payload = _json()
    optica_id = str(payload.get("optica_id") or "")
    exito = bool(payload.get("exito"))
    motivo = str(payload.get("motivo") or "")[:80]

    def operacion(datos):
        if not almacenamiento.opca_habilitada(datos, optica_id):
            raise ErrorValidacion({"optica_id": "óptica no disponible"})
        evento = {
            "id": almacenamiento.nuevo_id("an"),
            "optica_id": optica_id,
            "montura_id": None,
            "montura_ids": [],
            "sesion_id": str(payload.get("sesion_id") or "")[:64],
            "tipo": "analisis" if exito else "fallo",
            "fecha": almacenamiento.ahora_iso(),
            "recomendacion_id": None,
            "precio_venta": None,
            "motivo_fallo": "" if exito else motivo or "sin motivo",
            "duracion_ms": int(payload.get("duracion_ms") or 0),
        }
        datos["eventos"].append(evento)
        return evento

    return jsonify({"evento": almacenamiento.transaccion(operacion)}), 201


@app.post("/api/recomendar")
def api_recomendar():
    payload = _json()
    optica_id = str(payload.get("optica_id") or "")
    forma = validaciones.opcion(payload.get("forma"), validaciones.FORMAS, "forma")
    familia = validaciones.opcion(payload.get("familia_color_piel"),
                                  validaciones.FAMILIAS_COLOR, "familia_color_piel")

    ancho_ojos = payload.get("ancho_ojos_px")
    mm_por_px = payload.get("mm_por_px")
    try:
        ancho_ojos = float(ancho_ojos) if ancho_ojos not in (None, "") else None
        mm_por_px = float(mm_por_px) if mm_por_px not in (None, "") else None
    except (TypeError, ValueError):
        raise ErrorValidacion({"calibracion": "valores de medición no válidos"})

    datos = almacenamiento.cargar_datos()
    if not almacenamiento.opca_habilitada(datos, optica_id):
        return jsonify({"error": "Óptica no disponible."}), 403

    # `todas` agrega el catálogo de las ópticas activas: el cliente ve una sola
    # lista ordenada por recomendación, con el nombre de la óptica en cada ficha.
    todas = bool(payload.get("todas"))
    objetivos = [o["id"] for o in datos["opticas"] if o.get("estado") == "activa"] \
        if todas else optica_id

    config = datos["configuracion"]
    resultado = recomendador.elegibles(
        datos["monturas"], objetivos, forma, familia,
        umbral=int(config.get("compatibilidad_minima", 60)),
        ancho_ojos_px=ancho_ojos, mm_por_px=mm_por_px,
    )
    nombres_opticas = {o["id"]: o["nombre_comercial"] for o in datos["opticas"]}

    filtros = payload.get("filtros") or {}
    estilo = (filtros.get("estilo") or "").strip()
    material = (filtros.get("material") or "").strip()
    color = (filtros.get("color") or "").strip().lower()
    precio_max = filtros.get("precio_max")
    try:
        precio_max = int(float(precio_max) * 100) if precio_max not in (None, "") else None
    except (TypeError, ValueError):
        raise ErrorValidacion({"precio_max": "valor no válido"})

    elegibles = resultado["elegibles"]
    filtrados = []
    for fila in elegibles:
        montura = fila["montura"]
        if estilo and montura["estilo"] != estilo:
            continue
        if material and montura["material"] != material:
            continue
        if color and color not in (montura["color_nombre"].lower(),
                                   montura["familia_color"]):
            continue
        if precio_max is not None and int(montura["precio"]) > precio_max:
            continue
        filtrados.append(fila)

    respuesta = {
        "optica_id": optica_id,
        "todas": todas,
        "forma": forma,
        "familia_color_piel": familia,
        "umbral": resultado["umbral"],
        "nota_impulso": resultado["nota_impulso"],
        "descartes": resultado["descartes"],
        "total_elegibles": len(elegibles),
        "total_mostradas": len(filtrados),
        "filtros_activos": {k: v for k, v in filtros.items() if v not in (None, "")},
        "recomendaciones": [
            {
                "montura": _montura_publica(fila["montura"]),
                "optica_nombre": nombres_opticas.get(
                    fila["montura"].get("optica_id"), ""
                ),
                "puntaje": fila["puntaje"],
                "motivo": fila["motivo"],
                "detalle": fila["detalle"],
                "impulsada": fila["impulsada"],
                "advertencia": fila["advertencia"],
            }
            for fila in filtrados
        ],
    }
    if not filtrados:
        respuesta["mensaje"] = (
            "No hay monturas compatibles con los filtros actuales. "
            "Limpia los filtros o amplía el rango de precio."
        )
    return jsonify(respuesta)


@app.post("/api/eventos")
def api_eventos():
    payload = _json()
    optica_id = str(payload.get("optica_id") or "")
    datos = almacenamiento.cargar_datos()
    if not almacenamiento.opca_habilitada(datos, optica_id):
        return jsonify({"error": "Óptica no disponible."}), 403

    def operacion(estado):
        return inventario.registrar_evento(estado, payload, optica_id)

    evento = almacenamiento.transaccion(operacion)
    return jsonify({"evento": evento}), 201


@app.post("/api/selecciones")
def api_selecciones():
    payload = _json()
    optica_id = str(payload.get("optica_id") or "")
    ids = payload.get("montura_ids") or []
    if not isinstance(ids, list) or not 2 <= len(ids) <= 3:
        raise ErrorValidacion({"montura_ids": "selecciona entre 2 y 3 monturas"})
    datos = almacenamiento.cargar_datos()
    if not almacenamiento.opca_habilitada(datos, optica_id):
        return jsonify({"error": "Óptica no disponible."}), 403
    for montura_id in ids:
        montura = inventario.montura_por_id(datos, montura_id)
        if montura is None or montura["optica_id"] != optica_id:
            raise ErrorValidacion({"montura_ids": "montura ajena a la óptica"})

    def operacion(estado):
        registro = almacenamiento.crear_seleccion(estado, optica_id, ids)
        estado["eventos"].append({
            "id": almacenamiento.nuevo_id("ev"),
            "optica_id": optica_id,
            "montura_id": None,
            "montura_ids": ids,
            "sesion_id": str(payload.get("sesion_id") or "")[:64],
            "tipo": "recomendacion",
            "fecha": almacenamiento.ahora_iso(),
            "recomendacion_id": registro["token"],
            "precio_venta": None,
        })
        return registro

    registro = almacenamiento.transaccion(operacion)
    return jsonify({"seleccion": registro,
                    "url": url_for("seleccion_publica", token=registro["token"])}), 201


@app.get("/api/selecciones/<token>")
def api_seleccion(token):
    datos = almacenamiento.cargar_datos()
    almacenamiento.expirar_selecciones(datos)
    seleccion = next((s for s in datos["selecciones"] if s["token"] == token), None)
    if seleccion is None:
        return jsonify({"error": "Selección no encontrada o vencida."}), 404
    monturas = [
        _montura_publica(m) for m in datos["monturas"]
        if m["id"] in seleccion["montura_ids"]
    ]
    return jsonify({
        "seleccion": {k: v for k, v in seleccion.items() if k != "sesion_id"},
        "monturas": monturas,
    })


# --------------------------------------------------------------------------
# Cuentas
# --------------------------------------------------------------------------

@app.post("/api/registro")
def api_registro():
    payload = _json()
    nombre = validaciones.texto(payload.get("nombre"), "nombre", 120)
    correo = validaciones.correo(payload.get("correo"))
    ruc = validaciones.ruc(payload.get("ruc"))
    clave = str(payload.get("clave") or "")
    if len(clave) < 8:
        raise ErrorValidacion({"clave": "mínimo 8 caracteres"})

    def operacion(datos):
        if any(o["correo"] == correo for o in datos["opticas"]):
            raise ErrorValidacion({"correo": "ya existe una óptica con ese correo"})
        optica = {
            "id": almacenamiento.nuevo_id("opt"),
            "nombre_comercial": nombre,
            "ruc": ruc,
            "correo": correo,
            "estado": "activa",
            "fecha_alta": almacenamiento.ahora_iso(),
        }
        datos["opticas"].append(optica)
        cuenta = cuentas.crear_cuenta(datos, nombre, correo, clave, "optica", optica["id"])
        token = cuentas.crear_token_recuperacion(datos, cuenta)
        cuentas.enviar_buzon(
            correo, "Confirma tu cuenta de OptiVision IA",
            "Correo simulado local. La cuenta ya está activa en la demo.",
            "/optica?confirmar={}".format(token),
        )
        return {"optica": optica, "cuenta": {k: v for k, v in cuenta.items()
                                             if k != "clave_hash"}}

    return jsonify(almacenamiento.transaccion(operacion)), 201


@app.post("/api/login")
def api_login():
    payload = _json()
    correo = str(payload.get("correo") or "").strip().lower()
    clave = str(payload.get("clave") or "")
    datos = almacenamiento.cargar_datos()
    cuenta = cuentas.validar_credenciales(datos, correo, clave)
    if cuenta is None:
        return jsonify({"error": "Credenciales incorrectas."}), 401
    session.clear()
    session["cuenta_id"] = cuenta["id"]
    session["rol"] = cuenta["rol"]
    session.permanent = False
    return jsonify({
        "cuenta": {
            "id": cuenta["id"], "nombre": cuenta["nombre"], "rol": cuenta["rol"],
            "correo": cuenta["correo"], "optica_id": cuenta.get("optica_id"),
        }
    })


@app.post("/api/login-optica")
def api_login_optica():
    """Acceso al panel con doble credencial: óptica titular + trabajador."""
    payload = _json()
    correo = str(payload.get("correo") or "").strip().lower()
    clave = str(payload.get("clave") or "")
    correo_trabajador = str(payload.get("correo_trabajador") or "").strip().lower()
    clave_trabajador = str(payload.get("clave_trabajador") or "")
    datos = almacenamiento.cargar_datos()
    cuenta = cuentas.validar_credenciales(datos, correo, clave)
    trabajador = cuentas.validar_credenciales(datos, correo_trabajador, clave_trabajador)
    valido = (
        cuenta is not None and cuenta.get("rol") == "optica"
        and trabajador is not None and trabajador.get("rol") == "trabajador"
        and trabajador.get("optica_id") == cuenta.get("optica_id")
    )
    if not valido:
        return jsonify({
            "error": "Credenciales de la óptica o del trabajador incorrectas."
        }), 401
    optica = almacenamiento.buscar_optica(datos, cuenta["optica_id"])
    if optica is None or optica.get("estado") != "activa":
        return jsonify({"error": "La óptica está suspendida."}), 403
    session.clear()
    session["cuenta_id"] = cuenta["id"]
    session["rol"] = cuenta["rol"]
    session.permanent = False
    return jsonify({
        "cuenta": {
            "id": cuenta["id"], "nombre": cuenta["nombre"], "rol": cuenta["rol"],
            "correo": cuenta["correo"], "optica_id": cuenta.get("optica_id"),
        },
        "trabajador": {
            "nombre": trabajador["nombre"], "correo": trabajador["correo"],
        },
    })


@app.post("/api/logout")
def api_logout():
    session.clear()
    return jsonify({"ok": True})


@app.get("/api/sesion")
def api_sesion():
    datos = almacenamiento.cargar_datos()
    cuenta = _cuenta_actual(datos)
    if cuenta is None:
        return jsonify({"cuenta": None}), 200
    return jsonify({
        "cuenta": {
            "id": cuenta["id"], "nombre": cuenta["nombre"], "rol": cuenta["rol"],
            "correo": cuenta["correo"], "optica_id": cuenta.get("optica_id"),
        }
    })


@app.post("/api/recuperacion")
def api_recuperacion():
    payload = _json()
    correo = validaciones.correo(payload.get("correo"))
    datos = almacenamiento.cargar_datos()
    cuenta = cuentas.cuenta_por_correo(datos, correo)
    if cuenta is not None:
        def operacion(estado):
            objetivo = cuentas.cuenta_por_correo(estado, correo)
            token = cuentas.crear_token_recuperacion(estado, objetivo)
            cuentas.enviar_buzon(
                correo, "Recupera tu contraseña",
                "Enlace simulado local, válido 2 horas.",
                "/optica?recuperar={}".format(token),
            )
            return token
        almacenamiento.transaccion(operacion)
    # Respuesta neutra para no revelar si el correo existe.
    return jsonify({"mensaje": "Si el correo está registrado, enviamos un enlace simulado."})


@app.post("/api/confirmacion")
def api_confirmacion():
    payload = _json()
    token = str(payload.get("token") or "")
    clave = str(payload.get("clave") or "")

    def operacion(datos):
        return cuentas.consumir_token_recuperacion(datos, token, clave)

    cuenta = almacenamiento.transaccion(operacion)
    return jsonify({"mensaje": "Contraseña actualizada.", "correo": cuenta["correo"]})


@app.get("/api/buzon")
def api_buzon():
    """Buzón simulado local, claramente identificado como tal."""
    return jsonify({
        "simulado": True,
        "aviso": "No se envían correos reales; este buzón vive en data/buzon.json.",
        "mensajes": cuentas.leer_buzon_publico(),
    })


# --------------------------------------------------------------------------
# Panel de óptica
# --------------------------------------------------------------------------

@app.get("/api/optica/monturas")
@requiere_rol("optica", "admin")
def api_optica_monturas(cuenta, datos):
    optica_id = _optica_de(cuenta, datos, request.args.get("optica_id"))
    umbral = datos["configuracion"]["umbral_baja_rotacion_dias"]
    monturas = [
        _montura_admin(m, umbral) for m in datos["monturas"]
        if m["optica_id"] == optica_id
    ]
    optica = almacenamiento.buscar_optica(datos, optica_id)
    return jsonify({"optica": optica, "monturas": monturas,
                    "umbral_dias": umbral})


@app.post("/api/optica/monturas")
@requiere_rol("optica", "admin")
def api_optica_crear(cuenta, datos):
    optica_id = _optica_de(cuenta, datos, _json().get("optica_id"))
    payload = _json()
    normalizada = validaciones.validar_montura(payload)

    def operacion(estado):
        existentes = [m for m in estado["monturas"] if m["optica_id"] == optica_id]
        if len(existentes) >= 300:
            raise ErrorValidacion({"general": "límite de 300 monturas por óptica"})
        montura = dict(normalizada)
        montura.update({
            "id": payload.get("id") or almacenamiento.nuevo_id("mnt"),
            "optica_id": optica_id,
            "fecha_alta": almacenamiento.ahora_iso(),
            "ultima_venta": None,
        })
        if any(m["id"] == montura["id"] and m["optica_id"] == optica_id
               for m in estado["monturas"]):
            raise ErrorValidacion({"id": "ya existe en esta óptica"})
        estado["monturas"].append(montura)
        return montura

    return jsonify({"montura": almacenamiento.transaccion(operacion)}), 201


@app.patch("/api/optica/monturas/<montura_id>")
@requiere_rol("optica", "admin")
def api_optica_actualizar(cuenta, datos, montura_id):
    payload = _json()
    optica_id = _optica_de(cuenta, datos, payload.get("optica_id"))

    def operacion(estado):
        montura = inventario.montura_por_id(estado, montura_id)
        if montura is None or montura["optica_id"] != optica_id:
            raise LookupError("montura no encontrada en esta óptica")
        normalizada = validaciones.validar_montura(payload, existente=montura)
        montura.update(normalizada)
        return montura

    return jsonify({"montura": almacenamiento.transaccion(operacion)})


@app.post("/api/optica/importar")
@requiere_rol("optica", "admin")
def api_optica_importar(cuenta, datos):
    if "archivo" not in request.files:
        raise ErrorValidacion({"archivo": "adjunta un archivo CSV o XLSX"})
    archivo = request.files["archivo"]
    nombre = archivo.filename or ""
    extension = os.path.splitext(nombre)[1].lower()
    if extension not in (".csv", ".xlsx"):
        raise ErrorValidacion({"archivo": "solo se aceptan .csv o .xlsx"})
    contenido = archivo.read()
    if len(contenido) > MAX_IMPORTACION:
        raise ErrorValidacion({"archivo": "máximo 2 MB"})
    filas = _leer_importacion(contenido, extension)
    if len(filas) > 200:
        raise ErrorValidacion({"archivo": "máximo 200 filas por importación"})

    optica_id = _optica_de(cuenta, datos, request.form.get("optica_id"))

    def operacion(estado):
        reporte = {"importadas": 0, "errores": [], "total_filas": len(filas)}
        for numero, fila in enumerate(filas, start=2):
            try:
                normalizada = validaciones.validar_montura(fila)
                montura = dict(normalizada)
                montura.update({
                    "id": str(fila.get("id") or almacenamiento.nuevo_id("mnt")),
                    "optica_id": optica_id,
                    "fecha_alta": almacenamiento.ahora_iso(),
                    "ultima_venta": None,
                })
                if any(m["id"] == montura["id"] and m["optica_id"] == optica_id
                       for m in estado["monturas"]):
                    raise ErrorValidacion({"id": "ID duplicado"})
                estado["monturas"].append(montura)
                reporte["importadas"] += 1
            except ErrorValidacion as exc:
                reporte["errores"].append({"fila": numero, "errores": exc.errores})
        return reporte

    return jsonify(almacenamiento.transaccion(operacion)), 201


def _leer_importacion(contenido, extension):
    if extension == ".csv":
        try:
            texto = contenido.decode("utf-8-sig")
        except UnicodeDecodeError:
            texto = contenido.decode("latin-1")
        lector = csv.DictReader(io.StringIO(texto))
        return [dict(fila) for fila in lector]
    from openpyxl import load_workbook

    libro = load_workbook(io.BytesIO(contenido), read_only=True, data_only=True)
    hoja = libro.active
    filas = list(hoja.iter_rows(values_only=True))
    if not filas:
        raise ErrorValidacion({"archivo": "el archivo está vacío"})
    encabezados = [str(c).strip() if c is not None else "" for c in filas[0]]
    resultado = []
    for fila in filas[1:]:
        if all(c is None or str(c).strip() == "" for c in fila):
            continue
        resultado.append({
            encabezados[i]: fila[i] for i in range(len(encabezados))
            if i < len(fila) and encabezados[i]
        })
    return resultado


@app.post("/api/optica/ventas")
@requiere_rol("optica", "admin")
def api_optica_venta(cuenta, datos):
    payload = _json()
    optica_id = _optica_de(cuenta, datos, payload.get("optica_id"))

    def operacion(estado):
        evento, creada = inventario.registrar_venta(estado, optica_id, payload)
        montura = inventario.montura_por_id(estado, evento["montura_id"])
        return {"evento": evento, "creada": creada,
                "stock_restante": montura["stock"]}

    return jsonify(almacenamiento.transaccion(operacion)), 201


@app.get("/api/optica/dashboard")
@requiere_rol("optica", "admin")
def api_optica_dashboard(cuenta, datos):
    optica_id = _optica_de(cuenta, datos, request.args.get("optica_id"))
    try:
        dias = validaciones.entero(request.args.get("dias", 30), "dias", 1, 365)
        umbral = validaciones.entero(
            request.args.get("umbral", datos["configuracion"]["umbral_baja_rotacion_dias"]),
            "umbral", 1, 3650,
        )
    except ErrorValidacion:
        dias, umbral = 30, datos["configuracion"]["umbral_baja_rotacion_dias"]
    metricas = inventario.metricas(
        datos, optica_id, request.args.get("desde"), request.args.get("hasta"),
        dias=dias, umbral=umbral,
    )
    return jsonify({
        "optica": almacenamiento.buscar_optica(datos, optica_id),
        "metricas": metricas,
        "sugerencias": inventario.sugerencias_reposicion(datos, optica_id, umbral),
        "umbral_dias": umbral,
    })


@app.get("/api/optica/plantilla.csv")
@requiere_rol("optica", "admin")
def api_plantilla(cuenta, datos):
    encabezados = [
        "marca", "modelo", "forma", "estilo", "material", "color",
        "familia_color", "formas_comp", "ancho_tot_mm", "ancho_lente_mm",
        "alto_lente_mm", "puente_mm", "precio", "precio_compra", "stock",
    ]
    contenido = reportes.csv_bytes([], encabezados)
    return send_file(
        io.BytesIO(contenido), mimetype="text/csv", as_attachment=True,
        download_name="plantilla-monturas.csv",
    )


@app.get("/api/optica/qr")
@requiere_rol("optica", "admin")
def api_optica_qr(cuenta, datos):
    optica_id = _optica_de(cuenta, datos, request.args.get("optica_id"))
    enlace = request.url_root.rstrip("/") + url_for(
        "cliente", optica_id=optica_id
    )
    imagen = reportes.qr_png(enlace)
    respuesta = send_file(io.BytesIO(imagen), mimetype="image/png")
    respuesta.headers["X-Enlace-Optica"] = enlace
    respuesta.headers["Cache-Control"] = "no-store"
    return respuesta


@app.get("/api/optica/enlace")
@requiere_rol("optica", "admin")
def api_optica_enlace(cuenta, datos):
    optica_id = _optica_de(cuenta, datos, request.args.get("optica_id"))
    return jsonify({
        "enlace": request.url_root.rstrip("/") + url_for("cliente", optica_id=optica_id),
        "aviso": "localhost solo abre en este equipo; no es un enlace público.",
    })


def _parametros_reporte(datos):
    try:
        dias = validaciones.entero(request.args.get("dias", 30), "dias", 1, 365)
    except ErrorValidacion:
        dias = 30
    try:
        umbral = validaciones.entero(
            request.args.get("umbral", datos["configuracion"]["umbral_baja_rotacion_dias"]),
            "umbral", 1, 3650,
        )
    except ErrorValidacion:
        umbral = int(datos["configuracion"]["umbral_baja_rotacion_dias"])
    return dias, umbral


@app.get("/api/optica/reporte.pdf")
@requiere_rol("optica", "admin")
def api_reporte_pdf(cuenta, datos):
    optica_id = _optica_de(cuenta, datos, request.args.get("optica_id"))
    dias, umbral = _parametros_reporte(datos)
    metricas = inventario.metricas(
        datos, optica_id, request.args.get("desde"), request.args.get("hasta"),
        dias=dias, umbral=umbral,
    )
    sugerencias = inventario.sugerencias_reposicion(datos, optica_id, umbral)
    optica = almacenamiento.buscar_optica(datos, optica_id)
    contenido = reportes.pdf_sugerencias(optica["nombre_comercial"], metricas,
                                        sugerencias, umbral)
    return send_file(
        io.BytesIO(contenido), mimetype="application/pdf", as_attachment=True,
        download_name="sugerencias-{}.pdf".format(optica_id),
    )


@app.get("/api/optica/reporte.csv")
@requiere_rol("optica", "admin")
def api_reporte_csv(cuenta, datos):
    optica_id = _optica_de(cuenta, datos, request.args.get("optica_id"))
    dias, umbral = _parametros_reporte(datos)
    metricas = inventario.metricas(
        datos, optica_id, request.args.get("desde"), request.args.get("hasta"),
        dias=dias, umbral=umbral,
    )
    optica = almacenamiento.buscar_optica(datos, optica_id)
    contenido = reportes.csv_dashboard(metricas, optica["nombre_comercial"])
    return send_file(
        io.BytesIO(contenido), mimetype="text/csv", as_attachment=True,
        download_name="panel-{}.csv".format(optica_id),
    )


# --------------------------------------------------------------------------
# Administración
# --------------------------------------------------------------------------

@app.get("/api/admin/opticas")
@requiere_rol("admin")
def api_admin_opticas(cuenta, datos):
    resultado = []
    for optica in datos["opticas"]:
        monturas = [m for m in datos["monturas"] if m["optica_id"] == optica["id"]]
        ventas = [e for e in datos["eventos"]
                  if e["optica_id"] == optica["id"] and e["tipo"] == "venta"]
        resultado.append(dict(optica, monturas=len(monturas),
                              ventas=len(ventas)))
    return jsonify({"opticas": resultado})


@app.patch("/api/admin/opticas/<optica_id>")
@requiere_rol("admin")
def api_admin_estado(cuenta, datos, optica_id):
    payload = _json()
    estado = str(payload.get("estado") or "")
    if estado not in ("activa", "suspendida"):
        raise ErrorValidacion({"estado": "usa 'activa' o 'suspendida'"})

    def operacion(datos_estado):
        optica = almacenamiento.buscar_optica(datos_estado, optica_id)
        if optica is None:
            raise LookupError("óptica no encontrada")
        optica["estado"] = estado
        return optica

    return jsonify({"optica": almacenamiento.transaccion(operacion)})


@app.get("/api/admin/monitoreo")
@requiere_rol("admin")
def api_admin_monitoreo(cuenta, datos):
    dias = request.args.get("dias", 30)
    try:
        dias = int(dias)
    except (TypeError, ValueError):
        dias = 30
    resultado = []
    for optica in datos["opticas"]:
        metricas = inventario.metricas(datos, optica["id"], dias=dias)
        eventos = [
            e for e in datos["eventos"]
            if e["optica_id"] == optica["id"] and e["tipo"] in ("analisis", "fallo")
        ]
        total = len(eventos)
        fallos = [e for e in eventos if e["tipo"] == "fallo"]
        motivos = {}
        for fallo in fallos:
            clave = fallo.get("motivo_fallo") or "sin motivo"
            motivos[clave] = motivos.get(clave, 0) + 1
        porcentaje = round(len(fallos) * 100.0 / total, 1) if total else 0.0
        resultado.append({
            "optica_id": optica["id"],
            "nombre": optica["nombre_comercial"],
            "estado": optica["estado"],
            "analisis_totales": total,
            "fallidos": len(fallos),
            "porcentaje_fallido": porcentaje,
            "alerta": porcentaje > 15,
            "motivo_frecuente": (
                max(motivos.items(), key=lambda kv: kv[1])[0] if motivos else None
            ),
            "motivos": motivos,
            "periodo_dias": dias,
            "recomendaciones": metricas["tarjetas"]["recomendaciones"],
            "pruebas": metricas["tarjetas"]["pruebas"],
            "ventas": metricas["tarjetas"]["ventas"],
        })
    return jsonify({
        "monitoreo": resultado,
        "nota": "Solo se registran eventos anónimos; nunca imágenes ni datos biométricos.",
    })


@app.post("/api/admin/reset")
@requiere_rol("admin")
def api_admin_reset(cuenta, datos):
    payload = _json()
    if payload.get("confirmar") is not True:
        raise ErrorValidacion({"confirmar": "debes confirmar el reset de la demo"})
    almacenamiento.restaurar_desde_seed()
    return jsonify({"ok": True, "mensaje": "Datos de demo restaurados desde seed."})


@app.get("/api/health")
def api_health():
    try:
        datos = almacenamiento.cargar_datos()
    except almacenamiento.ErrorAlmacenamiento as exc:
        return jsonify({"estado": "error", "detalle": str(exc)}), 500
    return jsonify({
        "estado": "ok",
        "monturas": len(datos["monturas"]),
        "opticas": len(datos["opticas"]),
        "version_estado": datos.get("version"),
        "hora": datetime.now(timezone.utc).isoformat(timespec="seconds"),
    })


@app.after_request
def _cabeceras(respuesta):
    respuesta.headers.setdefault("X-Content-Type-Options", "nosniff")
    respuesta.headers.setdefault("Referrer-Policy", "no-referrer")
    if request.path.startswith("/api/"):
        respuesta.headers.setdefault("Cache-Control", "no-store")
    return respuesta


if __name__ == "__main__":
    print("OptiVision IA · http://127.0.0.1:5000")
    app.run(host="127.0.0.1", port=5000, debug=False)
