import os
from pathlib import Path


RAIZ_PROYECTO = Path(__file__).resolve().parents[1]
ARCHIVO_ENV = RAIZ_PROYECTO / ".env"
if ARCHIVO_ENV.is_file():
    from dotenv import load_dotenv

    load_dotenv(ARCHIVO_ENV, override=False)


def _ruta_db():
    ruta_configurada = os.getenv("SMARTPILL_DB_PATH", "").strip()
    if ruta_configurada:
        return RAIZ_PROYECTO / Path(ruta_configurada).expanduser()

    ruta_actual = RAIZ_PROYECTO / "data" / "smartpill.db"
    ruta_anterior = RAIZ_PROYECTO / "smartpill.db"
    if not ruta_actual.exists() and ruta_anterior.is_file():
        return ruta_anterior
    return ruta_actual


DB = _ruta_db()
BUCKET_S3 = os.getenv("SMARTPILL_S3_BUCKET", "").strip()

# Calibración de la cámara y del conteo.
RESOLUCION = (640, 480)
ROI = None                  # (x, y, ancho, alto). None usa MARGEN_BORDE.
MARGEN_BORDE = 0.06          # Ignora el 6% de los bordes si ROI es None.
FONDO_OSCURO = True          # Pastillas claras sobre fondo oscuro.
AREA_MIN_BASE = 180          # Se escala a la resolución de la cámara.
AREA_MAX_BASE = 12000        # Área máxima de un grupo de pastillas a 640x480.
SEPARACION_WATERSHED = 0.55   # Un valor mayor separa más las pastillas pegadas.
LECTURAS_ESTABLES = 5        # Mediana de N cuadros para estabilizar el conteo.

# Ventana HDMI.
MOSTRAR_EN_MONITOR = True
ANCHO_VENTANA = 800
ALTO_VENTANA = 600

# Servos de la bandeja.
PINES_SERVO = [18, 13]       # GPIO 18 (pin físico 12) y GPIO 13 (pin físico 33).
CICLOS_VIBRACION = 3
AMPLITUD_VIBRACION = 15      # Grados a cada lado.
PAUSA_VIBRACION = 0.12       # Segundos en cada extremo.
