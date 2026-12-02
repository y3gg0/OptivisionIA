"""Lanzador de OptiVision IA para ejecutar con el botón  de VS Code.
Hace tres cosas:
1. Si VS Code usa otro Python, se re-ejecuta con el intérprete de .venv
2. Busca un puerto libre el 5000 suele estar ocupado por AirPlay en macOS.
3. Arranca Flask y abre Chrome cuando el servidor ya responde.
"""
from __future__ import annotations

import json
import os
import shutil
import socket
import subprocess
import sys
import threading
import time
import urllib.request
import webbrowser
from pathlib import Path

RAIZ = Path(__file__).resolve().parent
HOST = "127.0.0.1"
PUERTO_PREFERIDO = 5000
RANGO_PUERTOS = 20


def _python_del_venv() -> Path | None:
    candidatos = (
        RAIZ / ".venv" / "bin" / "python",
        RAIZ / ".venv" / "Scripts" / "python.exe",
    )
    for ruta in candidatos:
        if ruta.exists():
            return ruta
    return None


def _usar_venv_si_hace_falta() -> None:
    """Si el ▶ usó el Python del sistema, cambia al del proyecto."""
    venv = _python_del_venv()
    if venv is None:
        return
    try:
        ya_es_venv = Path(sys.executable).resolve() == venv.resolve()
    except OSError:
        ya_es_venv = False
    if ya_es_venv:
        return
    try:
        import flask  # noqa: F401
    except ImportError:
        os.execv(str(venv), [str(venv), str(Path(__file__).resolve()), *sys.argv[1:]])


def _es_optivision(url: str) -> bool:
    """True si en esa URL ya corre esta misma app (no otro servicio)."""
    try:
        with urllib.request.urlopen(url + "/api/health", timeout=0.6) as respuesta:
            if respuesta.status != 200:
                return False
            datos = json.loads(respuesta.read().decode("utf-8"))
            return datos.get("estado") == "ok" and "monturas" in datos
    except Exception:
        return False


def _puerto_libre(puerto: int) -> bool:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sock:
        try:
            sock.bind((HOST, puerto))
        except OSError:
            return False
    return True


def elegir_puerto() -> tuple[int, bool]:
    """Devuelve (puerto, ya_estaba_corriendo)."""
    for puerto in range(PUERTO_PREFERIDO, PUERTO_PREFERIDO + RANGO_PUERTOS):
        url = "http://{}:{}".format(HOST, puerto)
        if _es_optivision(url):
            return puerto, True
        if _puerto_libre(puerto):
            return puerto, False
    raise SystemExit(
        "No hay puerto libre entre {} y {}.".format(
            PUERTO_PREFERIDO, PUERTO_PREFERIDO + RANGO_PUERTOS - 1
        )
    )


def abrir_navegador(url: str) -> str:
    """Abre Chrome; si no existe, usa el navegador predeterminado."""
    if sys.platform == "darwin":
        try:
            subprocess.run(
                ["open", "-a", "Google Chrome", url],
                check=True,
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
            )
            return "Chrome"
        except (subprocess.CalledProcessError, FileNotFoundError):
            pass
    else:
        for nombre in ("google-chrome", "google-chrome-stable", "chromium", "chrome"):
            ruta = shutil.which(nombre)
            if ruta:
                subprocess.Popen(
                    [ruta, url],
                    stdout=subprocess.DEVNULL,
                    stderr=subprocess.DEVNULL,
                )
                return nombre
    webbrowser.open(url)
    return "navegador predeterminado"


def _abrir_cuando_responda(url: str) -> None:
    for _ in range(120):  # ~24 s como máximo
        if _es_optivision(url):
            abrir_navegador(url)
            return
        time.sleep(0.2)
    print("El servidor tardó en responder; abre {} manualmente.".format(url))


def main() -> None:
    os.chdir(RAIZ)
    sys.path.insert(0, str(RAIZ))
    _usar_venv_si_hace_falta()

    import app  # se importa después de asegurar el venv

    puerto, ya_corria = elegir_puerto()
    url = "http://{}:{}".format(HOST, puerto)

    if ya_corria:
        print("OptiVision IA ya estaba corriendo en {}.".format(url))
        print("Abriendo {} …".format(abrir_navegador(url)))
        return

    print("OptiVision IA · {}".format(url))
    if puerto != PUERTO_PREFERIDO:
        print(
            "El puerto {} está ocupado (AirPlay en macOS); se usa {}.".format(
                PUERTO_PREFERIDO, puerto
            )
        )
    print("Ctrl + C para detener el servidor.")

    hilo = threading.Thread(target=_abrir_cuando_responda, args=(url,), daemon=True)
    hilo.start()

    try:
        app.app.run(host=HOST, port=puerto, debug=False, use_reloader=False)
    except KeyboardInterrupt:
        print("\nServidor detenido.")


main()
    