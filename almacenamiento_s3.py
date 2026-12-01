import json
import sqlite3
from contextlib import closing
from datetime import timezone
from uuid import uuid4


def inicializar_envios(con):
    con.execute("""CREATE TABLE IF NOT EXISTS envios_s3(
        clave TEXT PRIMARY KEY, bucket TEXT NOT NULL, datos TEXT NOT NULL, jpeg BLOB)""")


def encolar_envio(con, bucket, fecha, objetivo, detectadas, estado, jpeg):
    fecha_utc = fecha.astimezone(timezone.utc)
    id_evento = uuid4().hex
    clave = f"smartpill/conteos/{fecha_utc:%Y/%m/%d}/{id_evento}"
    datos = {
        "id": id_evento,
        "fecha": fecha_utc.isoformat(timespec="seconds"),
        "objetivo": objetivo,
        "detectadas": detectadas,
        "diferencia": detectadas - objetivo,
        "estado": estado,
        "imagen_s3": f"{clave}.jpg" if jpeg is not None else None,
    }
    con.execute("INSERT INTO envios_s3(clave, bucket, datos, jpeg) VALUES (?,?,?,?)",
                (clave, bucket, json.dumps(datos), jpeg))


def subir_objeto(cliente, bucket, clave, datos, tipo):
    from botocore.exceptions import ClientError

    try:
        cliente.put_object(Bucket=bucket, Key=clave, Body=datos, ContentType=tipo,
                           IfNoneMatch="*")
    except ClientError as error:
        if error.response.get("ResponseMetadata", {}).get("HTTPStatusCode") != 412:
            raise
        # La clave se generó al guardar el conteo. Un reintento puede encontrarlo ya subido.


def enviar_pendiente(db, cliente, bucket):
    with closing(sqlite3.connect(db)) as con:
        pendiente = con.execute("SELECT clave, datos, jpeg FROM envios_s3 "
                                "WHERE bucket = ? ORDER BY rowid LIMIT 1", (bucket,)).fetchone()
    if pendiente is None:
        return False

    clave, datos, jpeg = pendiente
    if jpeg is not None:
        subir_objeto(cliente, bucket, f"{clave}.jpg", jpeg, "image/jpeg")
    subir_objeto(cliente, bucket, f"{clave}.json", datos.encode("utf-8"), "application/json")

    with closing(sqlite3.connect(db)) as con, con:
        con.execute("DELETE FROM envios_s3 WHERE clave = ?", (clave,))
    print(f"[AWS S3] Guardado s3://{bucket}/{clave}.json", flush=True)
    return True


def sincronizar_s3(db, bucket, detener):
    try:
        import boto3
        from botocore.config import Config
        from botocore.exceptions import BotoCoreError, ClientError
    except ImportError as error:
        print(f"[AWS S3] Instala boto3 para sincronizar los registros pendientes: {error}",
              flush=True)
        return

    cliente = None
    while not detener.is_set():
        try:
            if cliente is None:
                cliente = boto3.client("s3", config=Config(
                    signature_version="s3v4", connect_timeout=5, read_timeout=10,
                    retries={"mode": "standard", "total_max_attempts": 2},
                ))
            if not enviar_pendiente(db, cliente, bucket):
                detener.wait(2)
        except (BotoCoreError, ClientError, sqlite3.Error) as error:
            print(f"[AWS S3] Envío pendiente. Se reintentará: {error}", flush=True)
            detener.wait(10)
