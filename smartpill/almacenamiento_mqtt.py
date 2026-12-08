import json
import sqlite3
from contextlib import closing

from . import configuracion as config


def inicializar_envios_mqtt(con):
    con.execute("""CREATE TABLE IF NOT EXISTS envios_mqtt(
        id_conteo INTEGER PRIMARY KEY, id TEXT NOT NULL UNIQUE,
        datos TEXT NOT NULL, enviado INTEGER NOT NULL DEFAULT 0)""")
    con.execute("""CREATE INDEX IF NOT EXISTS envios_mqtt_pendientes
                ON envios_mqtt(id_conteo) WHERE enviado = 0""")


def encolar_envio_mqtt(con, id_conteo, evento):
    con.execute("INSERT INTO envios_mqtt(id_conteo, id, datos) VALUES (?, ?, ?)",
                (id_conteo, evento["id"], json.dumps(evento, allow_nan=False)))


def enviar_pendiente_mqtt(db, cliente):
    with closing(sqlite3.connect(db)) as con:
        pendiente = con.execute("SELECT id, datos FROM envios_mqtt "
                                "WHERE enviado = 0 ORDER BY id_conteo LIMIT 1").fetchone()
    if pendiente is None:
        return False

    id_evento, datos = pendiente
    envio = cliente.publish(config.TOPICO_MQTT, datos, qos=1)
    envio.wait_for_publish(timeout=5)
    if not envio.is_published():
        raise TimeoutError("El broker no confirmó la publicación.")

    with closing(sqlite3.connect(db)) as con, con:
        con.execute("UPDATE envios_mqtt SET enviado = 1 WHERE id = ?", (id_evento,))
    print(f"[MQTT] Conteo {id_evento} confirmado por el broker.", flush=True)
    return True


def sincronizar_mqtt(db, host, puerto, detener):
    try:
        from paho.mqtt import client as mqtt
    except ImportError:
        print("[MQTT] Instala paho-mqtt para enviar los conteos pendientes.", flush=True)
        return

    try:
        puerto = int(puerto)
        if not 1 <= puerto <= 65535:
            raise ValueError
    except ValueError:
        print("[MQTT] SMARTPILL_MQTT_PORT debe ser un entero entre 1 y 65535.", flush=True)
        return

    cliente = mqtt.Client(mqtt.CallbackAPIVersion.VERSION2)
    cliente.connect_timeout = 5
    cliente.max_queued_messages_set(1)
    cliente.reconnect_delay_set(min_delay=1, max_delay=10)

    def al_conectar(_cliente, _datos, _banderas, codigo, _propiedades):
        if codigo.is_failure:
            print(f"[MQTT] El broker rechazó la conexión ({codigo}).", flush=True)
        else:
            print(f"[MQTT] Conectado a {host}:{puerto}.", flush=True)

    def al_fallar_conexion(_cliente, _datos):
        print(f"[MQTT] Esperando al broker en {host}:{puerto}.", flush=True)

    cliente.on_connect = al_conectar
    cliente.on_connect_fail = al_fallar_conexion
    cliente.connect_async(host, puerto, keepalive=30)
    cliente.loop_start()
    try:
        while not detener.is_set():
            try:
                if not cliente.is_connected() or not enviar_pendiente_mqtt(db, cliente):
                    detener.wait(1)
            except (OSError, RuntimeError, ValueError, sqlite3.Error) as error:
                print(f"[MQTT] Envío pendiente ({error}). Se reintentará.", flush=True)
                detener.wait(5)
    finally:
        cliente.disconnect()
        cliente.loop_stop()
