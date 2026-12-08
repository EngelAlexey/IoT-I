from datetime import timezone
from uuid import uuid4


def crear_evento_conteo(fecha, objetivo, detectadas, estado):
    return {
        "id": uuid4().hex,
        "fecha": fecha.astimezone(timezone.utc).isoformat(timespec="seconds"),
        "objetivo": objetivo,
        "detectadas": detectadas,
        "diferencia": detectadas - objetivo,
        "estado": estado,
        "imagen_s3": None,
    }
