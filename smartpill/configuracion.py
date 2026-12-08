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

# Servicios del flujo de datos para la demostración local.
TOPICO_MQTT = "smartpill/conteos"
PUBLICAR_MQTT = os.getenv("SMARTPILL_MQTT_PUBLICAR", "").strip().lower() in {
    "1", "true", "yes", "si", "sí",
}
DISPOSITIVO_ID = os.getenv("SMARTPILL_DISPOSITIVO_ID", "").strip() or "smartpill-raspberry"
MQTT_HOST = os.getenv("SMARTPILL_MQTT_HOST", "127.0.0.1")
MQTT_PUERTO = os.getenv("SMARTPILL_MQTT_PORT", "1883")
KAFKA_SERVIDORES = os.getenv("SMARTPILL_KAFKA_SERVERS", "127.0.0.1:9092")
MONGO_URI = os.getenv("SMARTPILL_MONGO_URI", "mongodb://127.0.0.1:27018")
POSTGRES_DSN = os.getenv(
    "SMARTPILL_POSTGRES_DSN", "host=127.0.0.1 port=5432 dbname=smartpill user=smartpill",
)
POSTGRES_PASSWORD = os.getenv("SMARTPILL_POSTGRES_PASSWORD", "smartpill_dev")

# Calibración de la cámara y del conteo.
RESOLUCION = (640, 480)
ROI = None                  # (x, y, ancho, alto) en píxeles de RESOLUCION.
MARGEN_BORDE = 0.06          # Ignora el 6% de los bordes si ROI es None.
NEGRO_BRILLO_MAX = 65        # Valor máximo de V (HSV) para la base negra.
BLANCO_SATURACION_MAX = 40
BLANCO_BRILLO_MIN = 18       # Piso para descartar píxeles casi negros.
BLANCO_CONTRASTE_MIN = 24    # Diferencia mínima de V respecto al fondo local.
AREA_MIN_BASE = 180          # Se escala a la resolución de la cámara.
AREA_MAX_BASE = 12000        # Área máxima de un grupo de pastillas a 640x480.
SEPARACION_WATERSHED = 0.55   # Un valor mayor separa más las pastillas pegadas.
LECTURAS_ESTABLES = 5        # Mediana de N cuadros para estabilizar el conteo.


def roi_valida(roi):
    if not isinstance(roi, (list, tuple)) or len(roi) != 4:
        return False
    if any(type(valor) is not int for valor in roi):
        return False
    x, y, ancho, alto = roi
    ancho_img, alto_img = RESOLUCION
    return (x >= 0 and y >= 0 and ancho > 0 and alto > 0
            and x + ancho <= ancho_img and y + alto <= alto_img)


def roi_predeterminada():
    if ROI is not None:
        if not roi_valida(ROI):
            raise ValueError("ROI debe ser un rectángulo válido dentro de RESOLUCION.")
        return tuple(ROI)
    ancho, alto = RESOLUCION
    x = int(ancho * MARGEN_BORDE)
    y = int(alto * MARGEN_BORDE)
    return x, y, ancho - 2 * x, alto - 2 * y


# Ventana HDMI.
MOSTRAR_EN_MONITOR = True
ANCHO_VENTANA = 800
ALTO_VENTANA = 600

# Servos de la bandeja.
PINES_SERVO = [18, 13]       # GPIO 18 (pin físico 12) y GPIO 13 (pin físico 33).
CICLOS_VIBRACION = 3
AMPLITUD_VIBRACION = 15      # Grados a cada lado.
PAUSA_VIBRACION = 0.12       # Segundos en cada extremo.
