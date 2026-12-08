import sqlite3
from contextlib import closing
from datetime import datetime, timezone
from math import isfinite
from uuid import uuid4

from . import configuracion as config
from .almacenamiento_mqtt import encolar_envio_mqtt, inicializar_envios_mqtt
from .almacenamiento_s3 import encolar_envio, inicializar_envios
from .eventos import crear_evento_conteo


def _encolar_conteo_mqtt(con, id_conteo, evento):
    encolar_envio_mqtt(con, id_conteo, evento | {
        "origen": "real", "dispositivo_id": config.DISPOSITIVO_ID,
    })


def _encolar_historial_mqtt(con):
    pendientes = con.execute("""SELECT c.id, c.fecha, c.objetivo, c.detectadas, c.diferencia, c.estado
                             FROM conteos c LEFT JOIN envios_mqtt e ON e.id_conteo = c.id
                             WHERE e.id_conteo IS NULL ORDER BY c.id""")
    pendientes.row_factory = sqlite3.Row
    for fila in pendientes.fetchall():
        evento = dict(fila)
        id_conteo = evento.pop("id")
        evento["id"] = uuid4().hex
        evento["imagen_s3"] = None
        try:
            # Los conteos existentes guardan la hora local de la Raspberry Pi.
            fecha = datetime.fromisoformat(evento["fecha"].replace("Z", "+00:00"))
            evento["fecha"] = fecha.astimezone(timezone.utc).isoformat(timespec="seconds")
        except (AttributeError, TypeError, ValueError, OSError, OverflowError):
            pass
        for campo, valor in evento.items():
            if isinstance(valor, bytes) or (isinstance(valor, float) and not isfinite(valor)):
                evento[campo] = str(valor)
        _encolar_conteo_mqtt(con, id_conteo, evento)


def init_db():
    config.DB.parent.mkdir(parents=True, exist_ok=True)
    with closing(sqlite3.connect(config.DB)) as con, con:
        if config.PUBLICAR_MQTT:
            con.execute("BEGIN IMMEDIATE")
        con.execute("""CREATE TABLE IF NOT EXISTS conteos(
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            fecha TEXT, objetivo INTEGER, detectadas INTEGER,
            diferencia INTEGER, estado TEXT)""")
        if config.BUCKET_S3:
            inicializar_envios(con)
        if config.PUBLICAR_MQTT:
            inicializar_envios_mqtt(con)
            _encolar_historial_mqtt(con)


def guardar_registro(objetivo, detectadas, estado, jpeg=None):
    ahora = datetime.now().astimezone()
    with closing(sqlite3.connect(config.DB)) as con, con:
        conteo = con.execute("INSERT INTO conteos(fecha, objetivo, detectadas, diferencia, estado) "
                             "VALUES (?,?,?,?,?)",
                             (ahora.replace(tzinfo=None).isoformat(timespec="seconds"), objetivo,
                              detectadas, detectadas - objetivo, estado))
        evento = None
        if config.BUCKET_S3:
            evento = encolar_envio(con, config.BUCKET_S3, ahora, objetivo, detectadas, estado, jpeg)
        if config.PUBLICAR_MQTT:
            if evento is None:
                evento = crear_evento_conteo(ahora, objetivo, detectadas, estado)
            _encolar_conteo_mqtt(con, conteo.lastrowid, evento)


def ultimos_registros(n=20):
    with closing(sqlite3.connect(config.DB)) as con:
        return con.execute("SELECT fecha, objetivo, detectadas, diferencia, estado FROM conteos "
                           "ORDER BY id DESC LIMIT ?", (n,)).fetchall()
