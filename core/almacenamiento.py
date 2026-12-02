"""Persistencia local en JSON con escritura atómica y bloqueo de proceso.

Reglas de la especificación:
- Un único `data/estado.json` editable; `data/seed.json` es la semilla inmutable.
- Escritura temporal + reemplazo atómico (os.replace) con fsync.
- Si el JSON está dañado se lanza EstadoCorrupto: nunca se sobrescribe en silencio.
"""
from __future__ import annotations

import json
import os
import secrets
import shutil
import tempfile
import threading
from datetime import datetime, timedelta, timezone
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent.parent
DATA_DIR = BASE_DIR / "data"
ARCHIVO_ESTADO = DATA_DIR / "estado.json"
ARCHIVO_SEED = DATA_DIR / "seed.json"
ARCHIVO_BACKUP = DATA_DIR / "estado.json.bak"

_lock = threading.RLock()


class ErrorAlmacenamiento(Exception):
    """Error genérico de lectura/escritura del estado."""


class EstadoCorrupto(ErrorAlmacenamiento):
    """El estado en disco no es JSON válido. No se sobrescribe automáticamente."""


class EstadoInvalido(ErrorAlmacenamiento):
    """El estado no cumple la estructura mínima esperada."""


def ahora_iso() -> str:
    """Timestamp ISO 8601 con zona horaria local (America/Lima en este equipo)."""
    return datetime.now(timezone.utc).astimezone().isoformat(timespec="seconds")


def parsear_fecha(valor):
    if not valor:
        return None
    try:
        return datetime.fromisoformat(str(valor).replace("Z", "+00:00"))
    except ValueError:
        return None


def nuevo_id(prefijo: str) -> str:
    return "{}-{}".format(prefijo, secrets.token_hex(4))


def _leer_json(ruta: Path):
    try:
        texto = ruta.read_text(encoding="utf-8")
    except FileNotFoundError:
        raise ErrorAlmacenamiento("No existe el archivo {}".format(ruta.name))
    try:
        return json.loads(texto)
    except json.JSONDecodeError as exc:
        destino = ruta.with_name(
            "{}.danado-{}".format(ruta.name, datetime.now().strftime("%Y%m%d%H%M%S"))
        )
        raise EstadoCorrupto(
            "El archivo {} no es JSON válido (línea {}, columna {}). "
            "No se ha sobrescrito. Copia de seguridad sugerida: {}".format(
                ruta, exc.lineno, exc.colno, destino.name
            )
        )


def validar_estructura(datos) -> None:
    if not isinstance(datos, dict):
        raise EstadoInvalido("El estado debe ser un objeto JSON.")
    for clave in ("opticas", "cuentas", "monturas", "eventos", "consentimientos",
                  "selecciones", "incidencias", "configuracion"):
        if clave not in datos:
            raise EstadoInvalido("Falta la clave obligatoria '{}' en el estado.".format(clave))
    if not isinstance(datos["monturas"], list):
        raise EstadoInvalido("'monturas' debe ser una lista.")


def cargar_datos():
    """Devuelve una copia independiente del estado actual."""
    with _lock:
        if not ARCHIVO_ESTADO.exists():
            raise ErrorAlmacenamiento(
                "No existe data/estado.json. Ejecuta: python scripts/seed_demo.py"
            )
        datos = _leer_json(ARCHIVO_ESTADO)
        validar_estructura(datos)
        return datos


def guardar_datos(datos) -> None:
    """Escribe el estado completo de forma atómica conservando un respaldo previo."""
    validar_estructura(datos)
    with _lock:
        DATA_DIR.mkdir(parents=True, exist_ok=True)
        if ARCHIVO_ESTADO.exists():
            try:
                shutil.copy2(ARCHIVO_ESTADO, ARCHIVO_BACKUP)
            except OSError:
                pass
        descriptor, ruta_temporal = tempfile.mkstemp(
            prefix="estado-", suffix=".tmp", dir=str(DATA_DIR)
        )
        try:
            with os.fdopen(descriptor, "w", encoding="utf-8") as manejador:
                json.dump(datos, manejador, ensure_ascii=False, indent=2)
                manejador.flush()
                os.fsync(manejador.fileno())
            os.replace(ruta_temporal, ARCHIVO_ESTADO)
        except Exception:
            try:
                os.unlink(ruta_temporal)
            except OSError:
                pass
            raise


def transaccion(funcion):
    """Ejecuta funcion(datos) bajo bloqueo y persiste solo si no lanza excepción."""
    with _lock:
        datos = cargar_datos()
        resultado = funcion(datos)
        guardar_datos(datos)
        return resultado


def restaurar_desde_seed() -> None:
    """Reset explícito de la demo. Solo se invoca con confirmación desde el panel admin."""
    if not ARCHIVO_SEED.exists():
        raise ErrorAlmacenamiento("No existe data/seed.json.")
    with _lock:
        base = _leer_json(ARCHIVO_SEED)
        validar_estructura(base)
        guardar_datos(base)


def buscar_optica(datos, optica_id):
    for optica in datos["opticas"]:
        if optica["id"] == optica_id:
            return optica
    return None


def opca_habilitada(datos, optica_id) -> bool:
    optica = buscar_optica(datos, optica_id)
    return bool(optica) and optica.get("estado") == "activa"


def expirar_selecciones(datos) -> None:
    """Marca/elimina selecciones vencidas (7 días)."""
    ahora = datetime.now(timezone.utc)
    vigentes = []
    for seleccion in datos["selecciones"]:
        vence = parsear_fecha(seleccion.get("vence"))
        if vence is None or vence > ahora:
            vigentes.append(seleccion)
    datos["selecciones"] = vigentes


def crear_seleccion(datos, optica_id, montura_ids, dias=7):
    token = secrets.token_urlsafe(18)
    creada = datetime.now(timezone.utc)
    registro = {
        "token": token,
        "optica_id": optica_id,
        "montura_ids": list(montura_ids),
        "creada": creada.isoformat(timespec="seconds"),
        "vence": (creada + timedelta(days=dias)).isoformat(timespec="seconds"),
    }
    datos["selecciones"].append(registro)
    return registro
