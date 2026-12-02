"""Eventos, ventas atómicas, rotación, capital inmovilizado y sugerencias."""
from __future__ import annotations

from datetime import datetime, timedelta, timezone

from . import almacenamiento
from .almacenamiento import ahora_iso, nuevo_id, parsear_fecha

TIPOS_EVENTO = ("recomendacion", "prueba", "venta", "analisis", "fallo")
UMBRAL_BAJA_ROTACION = 90


def montura_por_id(datos, montura_id):
    for montura in datos["monturas"]:
        if montura["id"] == montura_id:
            return montura
    return None


def registrar_evento(datos, payload, optica_id):
    """Idempotente por `id`: repetir el mismo ID no duplica ni descuenta de nuevo."""
    tipo = (payload.get("tipo") or "").strip().lower()
    if tipo not in ("recomendacion", "prueba"):
        raise ValueError("tipo de evento no permitido: {}".format(tipo))

    evento_id = (payload.get("id") or "").strip() or nuevo_id("ev")
    for existente in datos["eventos"]:
        if existente["id"] == evento_id:
            return existente

    montura_id = payload.get("montura_id")
    if tipo == "prueba" and montura_id:
        montura = montura_por_id(datos, montura_id)
        if montura is None or montura.get("optica_id") != optica_id:
            raise ValueError("montura no encontrada en esta óptica")

    evento = {
        "id": evento_id,
        "optica_id": optica_id,
        "montura_id": montura_id,
        "montura_ids": payload.get("montura_ids") or ([montura_id] if montura_id else []),
        "sesion_id": (payload.get("sesion_id") or "")[:64],
        "tipo": tipo,
        "fecha": ahora_iso(),
        "recomendacion_id": payload.get("recomendacion_id"),
        "precio_venta": None,
    }
    datos["eventos"].append(evento)
    return evento


def registrar_venta(datos, optica_id, payload):
    """Venta atómica: valida stock, descuenta una unidad y marca última venta."""
    montura_id = (payload.get("montura_id") or "").strip()
    if not montura_id:
        raise ValueError("montura_id es obligatorio")
    evento_id = (payload.get("id") or "").strip() or nuevo_id("venta")
    for existente in datos["eventos"]:
        if existente["id"] == evento_id:
            return existente, False

    montura = montura_por_id(datos, montura_id)
    if montura is None or montura.get("optica_id") != optica_id:
        raise LookupError("montura no encontrada en esta óptica")
    if not montura.get("activa"):
        raise ValueError("la montura está desactivada; reactívala antes de vender")
    stock = int(montura.get("stock", 0))
    if stock <= 0:
        raise ValueError("sin stock: no se puede registrar la venta")

    precio = montura.get("precio", 0)
    if payload.get("precio_venta") not in (None, ""):
        precio = int(payload["precio_venta"])

    montura["stock"] = stock - 1
    montura["ultima_venta"] = ahora_iso()
    evento = {
        "id": evento_id,
        "optica_id": optica_id,
        "montura_id": montura_id,
        "montura_ids": [montura_id],
        "sesion_id": (payload.get("sesion_id") or "")[:64],
        "tipo": "venta",
        "fecha": ahora_iso(),
        "recomendacion_id": payload.get("recomendacion_id"),
        "precio_venta": precio,
    }
    datos["eventos"].append(evento)
    return evento, True


def dias_sin_venta(montura, ahora=None):
    ahora = ahora or datetime.now(timezone.utc)
    referencia = parsear_fecha(montura.get("ultima_venta")) or parsear_fecha(
        montura.get("fecha_alta")
    )
    if referencia is None:
        return 0
    if referencia.tzinfo is None:
        referencia = referencia.replace(tzinfo=timezone.utc)
    return max(0, (ahora - referencia).days)


def es_baja_rotacion(montura, umbral, ahora=None):
    """El criterio es estricto: 90 días exactos NO marcan, 91 sí."""
    return dias_sin_venta(montura, ahora) > int(umbral)


def capital_inmovilizado(monturas, umbral, ahora=None):
    total = 0
    desglose = []
    faltan_costos = []
    for montura in monturas:
        stock = int(montura.get("stock", 0))
        if stock <= 0 or not es_baja_rotacion(montura, umbral, ahora):
            continue
        costo = montura.get("precio_compra")
        if costo in (None, ""):
            faltan_costos.append(montura["id"])
            continue
        subtotal = int(costo) * stock
        total += subtotal
        desglose.append({
            "montura_id": montura["id"],
            "marca": montura.get("marca"),
            "modelo": montura.get("modelo"),
            "stock": stock,
            "precio_compra": int(costo),
            "subtotal": subtotal,
            "dias": dias_sin_venta(montura, ahora),
        })
    desglose.sort(key=lambda d: -d["subtotal"])
    return {
        "total": total,
        "desglose": desglose,
        "faltan_costos": faltan_costos,
        "aviso": (
            "Faltan precios de compra en {} montura(s) de baja rotación; "
            "no se reemplazan por el precio de venta.".format(len(faltan_costos))
            if faltan_costos else ""
        ),
    }


def _rango(desde=None, hasta=None, dias=30):
    ahora = datetime.now(timezone.utc)
    fin = parsear_fecha(hasta) if hasta else ahora
    if fin is None:
        fin = ahora
    if fin.tzinfo is None:
        fin = fin.replace(tzinfo=timezone.utc)
    inicio = parsear_fecha(desde) if desde else fin - timedelta(days=int(dias))
    if inicio is None:
        inicio = fin - timedelta(days=int(dias))
    if inicio.tzinfo is None:
        inicio = inicio.replace(tzinfo=timezone.utc)
    return inicio, fin


def metricas(datos, optica_id, desde=None, hasta=None, dias=30, umbral=None):
    if umbral is None:
        umbral = datos.get("configuracion", {}).get(
            "umbral_baja_rotacion_dias", UMBRAL_BAJA_ROTACION
        )
    inicio, fin = _rango(desde, hasta, dias)
    monturas = [m for m in datos["monturas"] if m.get("optica_id") == optica_id]
    por_id = {m["id"]: m for m in monturas}

    eventos = []
    for evento in datos["eventos"]:
        if evento.get("optica_id") != optica_id:
            continue
        fecha = parsear_fecha(evento.get("fecha"))
        if fecha is None:
            continue
        if fecha.tzinfo is None:
            fecha = fecha.replace(tzinfo=timezone.utc)
        if inicio <= fecha <= fin:
            eventos.append((fecha, evento))

    conteo = {"recomendacion": 0, "prueba": 0, "venta": 0}
    ranking = {"recomendacion": {}, "prueba": {}, "venta": {}}
    ingresos = 0
    serie = {}
    ventas_recientes = []

    for fecha, evento in eventos:
        tipo = evento.get("tipo")
        if tipo in conteo:
            conteo[tipo] += 1
        if tipo == "venta":
            ingresos += int(evento.get("precio_venta") or 0)
            montura_venta = por_id.get(evento.get("montura_id"))
            ventas_recientes.append({
                "fecha": evento.get("fecha"),
                "montura_id": evento.get("montura_id"),
                "marca": montura_venta.get("marca") if montura_venta else "",
                "modelo": montura_venta.get("modelo") if montura_venta else "",
                "precio_venta": int(evento.get("precio_venta") or 0),
            })
        for montura_id in evento.get("montura_ids") or [evento.get("montura_id")]:
            if not montura_id in por_id:
                continue
            cubeta = ranking.setdefault(tipo, {})
            cubeta[montura_id] = cubeta.get(montura_id, 0) + 1
        clave = fecha.astimezone().strftime("%Y-%m-%d")
        serie.setdefault(clave, {"fecha": clave, "recomendacion": 0, "prueba": 0, "venta": 0})
        if tipo in serie[clave]:
            serie[clave][tipo] += 1

    def listar_ranking(tipo):
        filas = []
        for montura_id, total in ranking.get(tipo, {}).items():
            montura = por_id[montura_id]
            filas.append({
                "montura_id": montura_id,
                "marca": montura.get("marca"),
                "modelo": montura.get("modelo"),
                "total": total,
                "stock": montura.get("stock"),
                "impulsar": bool(montura.get("impulsar")),
            })
        filas.sort(key=lambda f: (-f["total"], f["modelo"] or ""))
        return filas

    baja = []
    for montura in monturas:
        if int(montura.get("stock", 0)) <= 0:
            continue
        if es_baja_rotacion(montura, umbral):
            baja.append({
                "montura_id": montura["id"],
                "marca": montura.get("marca"),
                "modelo": montura.get("modelo"),
                "stock": montura.get("stock"),
                "dias": dias_sin_venta(montura),
                "forma": montura.get("forma"),
                "estilo": montura.get("estilo"),
                "color_nombre": montura.get("color_nombre"),
            })
    baja.sort(key=lambda f: -f["dias"])

    return {
        "periodo": {
            "desde": inicio.astimezone().isoformat(timespec="seconds"),
            "hasta": fin.astimezone().isoformat(timespec="seconds"),
            "dias": int(dias),
        },
        "umbral_dias": int(umbral),
        "tarjetas": {
            "recomendaciones": conteo["recomendacion"],
            "pruebas": conteo["prueba"],
            "ventas": conteo["venta"],
            "unidades_stock": sum(int(m.get("stock", 0)) for m in monturas),
            "capital_inmovilizado": capital_inmovilizado(monturas, umbral)["total"],
            "ingresos": ingresos,
        },
        "ranking": {tipo: listar_ranking(tipo) for tipo in ranking},
        "serie": [serie[clave] for clave in sorted(serie.keys())],
        "ventas_recientes": sorted(
            ventas_recientes, key=lambda v: v["fecha"], reverse=True)[:10],
        "baja_rotacion": baja,
        "capital": capital_inmovilizado(monturas, umbral),
    }


def sugerencias_reposicion(datos, optica_id, umbral=None):
    """Reglas explicadas: repone lo que vende/prueba y tiene stock bajo."""
    if umbral is None:
        umbral = datos.get("configuracion", {}).get(
            "umbral_baja_rotacion_dias", UMBRAL_BAJA_ROTACION
        )
    monturas = [m for m in datos["monturas"] if m.get("optica_id") == optica_id]
    acumulado = {"forma": {}, "estilo": {}, "color": {}}
    for evento in datos["eventos"]:
        if evento.get("optica_id") != optica_id or evento.get("tipo") not in ("venta", "prueba"):
            continue
        montura = montura_por_id(datos, evento.get("montura_id"))
        if montura is None:
            continue
        peso = 2 if evento.get("tipo") == "venta" else 1
        for dimension in ("forma", "estilo", "color_nombre"):
            valor = montura.get(dimension)
            clave = "color" if dimension == "color_nombre" else dimension
            if valor:
                acumulado[clave][valor] = acumulado[clave].get(valor, 0) + peso

    reponer = []
    evitar = []
    for forma, peso in sorted(acumulado["forma"].items(), key=lambda kv: -kv[1]):
        en_stock = [m for m in monturas if m.get("forma") == forma and m.get("stock", 0) > 0]
        stock_total = sum(int(m.get("stock", 0)) for m in en_stock)
        if stock_total <= 2:
            reponer.append({
                "dimension": "forma",
                "valor": forma,
                "demanda": peso,
                "stock_actual": stock_total,
                "regla": "demanda ponderada (venta=2, prueba=1) con stock total <= 2",
            })
    for forma, peso in sorted(acumulado["estilo"].items(), key=lambda kv: -kv[1])[:3]:
        reponer.append({
            "dimension": "estilo",
            "valor": forma,
            "demanda": peso,
            "regla": "estilo con mayor demanda del periodo (top 3)",
        })
    for color, peso in sorted(acumulado["color"].items(), key=lambda kv: -kv[1])[:3]:
        reponer.append({
            "dimension": "color",
            "valor": color,
            "demanda": peso,
            "regla": "color con mayor demanda del periodo (top 3)",
        })
    for montura in monturas:
        if int(montura.get("stock", 0)) > 0 and es_baja_rotacion(montura, umbral):
            evitar.append({
                "montura_id": montura["id"],
                "marca": montura.get("marca"),
                "modelo": montura.get("modelo"),
                "forma": montura.get("forma"),
                "dias": dias_sin_venta(montura),
                "stock": montura.get("stock"),
                "regla": "más de {} días sin venta con stock disponible".format(umbral),
            })
    if not reponer and not evitar:
        return {
            "reponer": [],
            "evitar": [],
            "nota": "Sin datos suficientes en el periodo; registra pruebas o ventas.",
        }
    return {"reponer": reponer, "evitar": evitar, "nota": ""}
