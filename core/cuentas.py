"""Cuentas locales de demo: hash PBKDF2, sesión y buzón simulado."""
from __future__ import annotations

import hashlib
import hmac
import json
import secrets
from datetime import datetime, timedelta, timezone
from pathlib import Path

from . import almacenamiento

ARCHIVO_BUZON = almacenamiento.DATA_DIR / "buzon.json"
ITERACIONES = 120_000


def hashear(clave, sal=None):
    sal = sal or secrets.token_hex(16)
    digesto = hashlib.pbkdf2_hmac("sha256", clave.encode("utf-8"),
                                  bytes.fromhex(sal), ITERACIONES)
    return "pbkdf2_sha256${}${}".format(sal, digesto.hex())


def verificar(clave, hash_guardado):
    try:
        algoritmo, sal, esperado = str(hash_guardado).split("$", 2)
    except ValueError:
        return False
    if algoritmo != "pbkdf2_sha256":
        return False
    calculado = hashlib.pbkdf2_hmac("sha256", clave.encode("utf-8"),
                                    bytes.fromhex(sal), ITERACIONES).hex()
    return hmac.compare_digest(calculado, esperado)


def cuenta_por_correo(datos, correo):
    correo = (correo or "").strip().lower()
    for cuenta in datos["cuentas"]:
        if cuenta["correo"] == correo:
            return cuenta
    return None


def validar_credenciales(datos, correo, clave):
    """Devuelve la cuenta o None. El mensaje de error externo es siempre genérico."""
    cuenta = cuenta_por_correo(datos, correo)
    if cuenta is None or not cuenta.get("clave_hash"):
        return None
    if not verificar(clave, cuenta["clave_hash"]):
        return None
    if cuenta.get("estado") != "activo":
        return None
    return cuenta


def crear_cuenta(datos, nombre, correo, clave, rol, optica_id=None, ruc=None):
    if cuenta_por_correo(datos, correo):
        raise ValueError("El correo ya está registrado.")
    if len(clave) < 8:
        raise ValueError("La contraseña debe tener al menos 8 caracteres.")
    cuenta = {
        "id": almacenamiento.nuevo_id("cta"),
        "nombre": nombre,
        "correo": correo.lower(),
        "ruc": ruc,
        "clave_hash": hashear(clave),
        "rol": rol,
        "estado": "activo",
        "optica_id": optica_id,
        "fecha_alta": almacenamiento.ahora_iso(),
    }
    datos["cuentas"].append(cuenta)
    return cuenta


def _leer_buzon():
    if not ARCHIVO_BUZON.exists():
        return []
    try:
        return json.loads(ARCHIVO_BUZON.read_text(encoding="utf-8"))
    except (json.JSONDecodeError, OSError):
        return []


def _guardar_buzon(mensajes):
    try:
        ARCHIVO_BUZON.parent.mkdir(parents=True, exist_ok=True)
        ARCHIVO_BUZON.write_text(
            json.dumps(mensajes, ensure_ascii=False, indent=2), encoding="utf-8"
        )
        ARCHIVO_BUZON.chmod(0o600)
    except OSError:
        pass


def enviar_buzon(destinatario, asunto, cuerpo, enlace=None):
    """Buzón simulado local: no envía correo real. Queda en data/buzon.json."""
    mensajes = _leer_buzon()
    mensaje = {
        "id": almacenamiento.nuevo_id("msg"),
        "para": destinatario,
        "asunto": asunto,
        "cuerpo": cuerpo,
        "enlace": enlace,
        "fecha": almacenamiento.ahora_iso(),
        "simulado": True,
    }
    mensajes.append(mensaje)
    _guardar_buzon(mensajes[-40:])
    return mensaje


def crear_token_recuperacion(datos, cuenta):
    token = secrets.token_urlsafe(24)
    cuenta["recuperacion"] = {
        "token": token,
        "vence": (datetime.now(timezone.utc) + timedelta(hours=2)).isoformat(
            timespec="seconds"
        ),
    }
    return token


def consumir_token_recuperacion(datos, token, nueva_clave):
    for cuenta in datos["cuentas"]:
        datos_token = cuenta.get("recuperacion") or {}
        if datos_token.get("token") != token:
            continue
        vence = almacenamiento.parsear_fecha(datos_token.get("vence"))
        if vence is None or vence < datetime.now(timezone.utc):
            raise ValueError("El enlace de recuperación venció.")
        if len(nueva_clave) < 8:
            raise ValueError("La contraseña debe tener al menos 8 caracteres.")
        cuenta["clave_hash"] = hashear(nueva_clave)
        cuenta.pop("recuperacion", None)
        return cuenta
    raise ValueError("Enlace de recuperación no válido.")


def leer_buzon_publico(limite=10):
    mensajes = _leer_buzon()
    return mensajes[-limite:]
