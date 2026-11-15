"""PatiCare - operación confiable: registro de errores, copia diaria de la base y avisos al dueño.

Todo aquí funciona sin WhatsApp (main.py solo lo conecta), para poder probarlo.
  - pati.log: copia de todo lo que Pati imprime (errores incluidos), con rotación para no llenar el disco.
  - copias diarias de pati.db en datos/copias (se guardan las últimas 7).
  - aviso si Pati se cerró sin avisar (se detecta al volver a encender) o si Gemini llega al 80 % del cupo.
"""
import os
import sqlite3
import sys
import threading
from datetime import datetime

AQUI = os.path.dirname(os.path.abspath(__file__))
CARPETA = os.path.join(AQUI, "datos")  # ignorada por git
RUTA_LOG = os.path.join(AQUI, "pati.log")  # *.log está ignorado por git
RUTA_MARCA = os.path.join(CARPETA, "pati_corriendo.txt")
COPIAS_A_GUARDAR = 7
LOG_MAX_BYTES = 2_000_000


# ── Registro de errores en archivo ────────────────────────────────────────────

class _Duplicado:
    """Escribe en la ventana y también en el archivo. Si el archivo falla (disco lleno), la ventana sigue igual."""

    def __init__(self, original, ruta):
        self.original = original
        self.ruta = ruta
        self.lock = threading.Lock()

    def write(self, texto):
        n = self.original.write(texto)
        try:
            with self.lock:
                if os.path.exists(self.ruta) and os.path.getsize(self.ruta) > LOG_MAX_BYTES:
                    os.replace(self.ruta, self.ruta + ".1")
                with open(self.ruta, "a", encoding="utf-8", errors="replace") as f:
                    f.write(texto)
        except Exception:
            pass
        return n

    def flush(self):
        self.original.flush()

    def __getattr__(self, nombre):
        return getattr(self.original, nombre)


def activar_log(ruta=RUTA_LOG):
    """Desde aquí todo lo que se imprime (y los errores sin atrapar) también queda en pati.log."""
    sys.stdout = _Duplicado(sys.stdout, ruta)
    sys.stderr = _Duplicado(sys.stderr, ruta)


# ── Copia diaria de la base ───────────────────────────────────────────────────

def copia_diaria(base, carpeta=None, hoy=None, guardar=COPIAS_A_GUARDAR):
    """Copia `base` a carpeta/pati_AAAA-MM-DD.db (una por día) y borra las más viejas. Devuelve la ruta, o None si falló."""
    carpeta = carpeta or os.path.join(CARPETA, "copias")
    hoy = hoy or datetime.now().strftime("%Y-%m-%d")
    try:
        os.makedirs(carpeta, exist_ok=True)
        destino = os.path.join(carpeta, f"pati_{hoy}.db")
        origen = sqlite3.connect(base, timeout=10)
        try:
            copia = sqlite3.connect(destino + ".tmp")
            try:
                origen.backup(copia)  # copia consistente aunque Pati esté escribiendo
            finally:
                copia.close()
        finally:
            origen.close()
        os.replace(destino + ".tmp", destino)
        viejas = sorted(f for f in os.listdir(carpeta) if f.startswith("pati_") and f.endswith(".db"))
        for f in viejas[:-guardar]:
            os.remove(os.path.join(carpeta, f))
        return destino
    except Exception as e:
        print(f"[ERROR copia] {type(e).__name__}: {e}")
        return None


def hay_copia_de_hoy(carpeta=None, hoy=None):
    carpeta = carpeta or os.path.join(CARPETA, "copias")
    hoy = hoy or datetime.now().strftime("%Y-%m-%d")
    return os.path.exists(os.path.join(carpeta, f"pati_{hoy}.db"))


# ── ¿Pati se cerró sin avisar? ────────────────────────────────────────────────

def marcar_inicio(ruta=RUTA_MARCA):
    """Anota que Pati está encendida. Devuelve True si la vez anterior no se cerró bien (caída o ventana cerrada)."""
    hubo_caida = os.path.exists(ruta)
    try:
        os.makedirs(os.path.dirname(ruta), exist_ok=True)
        with open(ruta, "w", encoding="utf-8") as f:
            f.write(datetime.now().strftime("%Y-%m-%d %H:%M:%S"))
    except OSError as e:
        print(f"[AVISO] no pude anotar el inicio: {e}")
    return hubo_caida


def marcar_cierre(ruta=RUTA_MARCA):
    """Pati se apagó a propósito (Ctrl+C): borra la marca para que el próximo arranque no avise."""
    try:
        os.remove(ruta)
    except OSError:
        pass


# ── Cupo de Gemini ────────────────────────────────────────────────────────────

def modelos_al_80(uso, limites, otros, ya_avisados):
    """Textos de aviso para los modelos que pasaron el 80 % de su cupo de hoy y aún no se avisaron.

    `uso` = {"dia": ..., "modelos": {modelo: n}}; `ya_avisados` es un set que se completa aquí (un aviso por modelo y día).
    """
    avisos = []
    for modelo, n in uso.get("modelos", {}).items():
        limite = limites.get(modelo, otros)
        clave = (uso.get("dia"), modelo)
        if n >= limite * 0.8 and clave not in ya_avisados:
            ya_avisados.add(clave)
            avisos.append(f"Gemini ({modelo}) lleva {n} de {limite} peticiones de hoy ({100 * n // limite}%). "
                          "Si se acaba, Pati sigue con lo básico pero no entiende frases libres hasta mañana.")
    return avisos
