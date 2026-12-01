import sqlite3
from contextlib import closing
from datetime import datetime

from . import configuracion as config
from .almacenamiento_s3 import encolar_envio, inicializar_envios


def init_db():
    config.DB.parent.mkdir(parents=True, exist_ok=True)
    with closing(sqlite3.connect(config.DB)) as con, con:
        con.execute("""CREATE TABLE IF NOT EXISTS conteos(
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            fecha TEXT, objetivo INTEGER, detectadas INTEGER,
            diferencia INTEGER, estado TEXT)""")
        if config.BUCKET_S3:
            inicializar_envios(con)


def guardar_registro(objetivo, detectadas, estado, jpeg=None):
    ahora = datetime.now().astimezone()
    with closing(sqlite3.connect(config.DB)) as con, con:
        con.execute("INSERT INTO conteos(fecha, objetivo, detectadas, diferencia, estado) "
                    "VALUES (?,?,?,?,?)",
                    (ahora.replace(tzinfo=None).isoformat(timespec="seconds"), objetivo, detectadas,
                     detectadas - objetivo, estado))
        if config.BUCKET_S3:
            encolar_envio(con, config.BUCKET_S3, ahora, objetivo, detectadas, estado, jpeg)


def ultimos_registros(n=20):
    with closing(sqlite3.connect(config.DB)) as con:
        return con.execute("SELECT fecha, objetivo, detectadas, diferencia, estado FROM conteos "
                           "ORDER BY id DESC LIMIT ?", (n,)).fetchall()
