"""Simulación, transferencia en tiempo real y carga por lotes de SmartPill."""

import argparse
import json
from contextlib import contextmanager
from datetime import datetime, timezone
from queue import Empty, SimpleQueue
from threading import Event

from . import configuracion as config
from .simulador import generar_eventos


TOPICO_KAFKA = "smartpill.conteos"


@contextmanager
def sesion_mqtt(cliente):
    cliente.connect(config.MQTT_HOST, int(config.MQTT_PUERTO), keepalive=30)
    cliente.loop_start()
    try:
        yield
    finally:
        cliente.disconnect()
        cliente.loop_stop()


def simular(args):
    from paho.mqtt import client as mqtt

    conexion = Event()
    rechazos = []
    cliente = mqtt.Client(mqtt.CallbackAPIVersion.VERSION2)

    def al_conectar(_cliente, _datos, _banderas, codigo, _propiedades):
        if codigo.is_failure:
            rechazos.append(str(codigo))
        conexion.set()

    cliente.on_connect = al_conectar
    enviados = 0
    with sesion_mqtt(cliente):
        if not conexion.wait(10):
            raise RuntimeError("MQTT no respondió al intento de conexión.")
        if rechazos:
            raise RuntimeError(f"MQTT rechazó la conexión: {rechazos[-1]}")
        for evento in generar_eventos(args.dias, args.conteos_por_dia, args.semilla):
            envio = cliente.publish(config.TOPICO_MQTT, json.dumps(evento), qos=1)
            envio.wait_for_publish(timeout=10)
            if not envio.is_published():
                raise RuntimeError("MQTT no confirmó la publicación del conteo.")
            enviados += 1
    print(f"Mensajes publicados en MQTT: {enviados}.", flush=True)


def preparar_topico():
    from confluent_kafka import KafkaError, KafkaException
    from confluent_kafka.admin import AdminClient, NewTopic

    admin = AdminClient({"bootstrap.servers": config.KAFKA_SERVIDORES})
    solicitudes = admin.create_topics([NewTopic(TOPICO_KAFKA, 1, 1)], request_timeout=10)
    try:
        solicitudes[TOPICO_KAFKA].result(timeout=12)
    except KafkaException as error:
        if error.args[0].code() != KafkaError.TOPIC_ALREADY_EXISTS:
            raise


def preparar_puente(productor, suscrito, fallos):
    from paho.mqtt import client as mqtt

    cliente = mqtt.Client(
        mqtt.CallbackAPIVersion.VERSION2,
        client_id="smartpill-mqtt-kafka",
        clean_session=False,
        manual_ack=True,
    )

    def al_conectar(conectado, _datos, _banderas, codigo, _propiedades):
        if codigo.is_failure:
            fallos.put(f"MQTT rechazó la conexión: {codigo}")
            suscrito.set()
            return
        resultado, _ = conectado.subscribe(config.TOPICO_MQTT, qos=1)
        if resultado != mqtt.MQTT_ERR_SUCCESS:
            fallos.put(f"No se pudo suscribir al tópico {config.TOPICO_MQTT}.")
            suscrito.set()

    def al_suscribir(_cliente, _datos, _id, codigos, _propiedades):
        if any(codigo.is_failure for codigo in codigos):
            fallos.put(f"MQTT rechazó la suscripción a {config.TOPICO_MQTT}.")
        suscrito.set()

    def al_recibir(conectado, _datos, mensaje):
        def al_entregar(error, _registro):
            if error is None:
                conectado.ack(mensaje.mid, mensaje.qos)
            else:
                fallos.put(f"Kafka no confirmó el mensaje: {error}")

        try:
            productor.produce(TOPICO_KAFKA, value=mensaje.payload, on_delivery=al_entregar)
        except Exception as error:
            fallos.put(f"No se pudo reenviar el mensaje a Kafka: {error}")

    cliente.on_connect = al_conectar
    cliente.on_subscribe = al_suscribir
    cliente.on_message = al_recibir
    return cliente


def comprobar_puente(fallos):
    try:
        fallo = fallos.get_nowait()
    except Empty:
        return
    raise RuntimeError(fallo)


def guardar_en_staging(coleccion, mensaje):
    identificador = f"{mensaje.topic()}:{mensaje.partition()}:{mensaje.offset()}"
    valor = mensaje.value() or b""
    try:
        valor = valor.decode("utf-8")
    except UnicodeDecodeError:
        pass
    coleccion.update_one(
        {"_id": identificador},
        {"$setOnInsert": {
            "payload": valor,
            "recibido_en": datetime.now(timezone.utc),
            "estado_lote": "pendiente",
        }},
        upsert=True,
    )
    return identificador


def stream(args):
    from confluent_kafka import Consumer, KafkaException, Producer
    from pymongo import MongoClient

    preparar_topico()
    productor = Producer({
        "bootstrap.servers": config.KAFKA_SERVIDORES,
        "enable.idempotence": True,
        "delivery.timeout.ms": 30000,
    })
    consumidor = Consumer({
        "bootstrap.servers": config.KAFKA_SERVIDORES,
        "group.id": "smartpill-kafka-mongo",
        "auto.offset.reset": "earliest",
        "enable.auto.commit": False,
    })
    suscrito = Event()
    fallos = SimpleQueue()
    puente = preparar_puente(productor, suscrito, fallos)
    guardados = 0
    try:
        with MongoClient(config.MONGO_URI, serverSelectionTimeoutMS=5000) as mongo:
            mongo.admin.command("ping")
            staging = mongo.smartpill.staging
            consumidor.subscribe([TOPICO_KAFKA])
            with sesion_mqtt(puente):
                if not suscrito.wait(10):
                    raise RuntimeError("MQTT no confirmó la suscripción del puente.")
                comprobar_puente(fallos)
                print("Streaming listo (MQTT, Kafka y MongoDB).", flush=True)
                try:
                    while True:
                        productor.poll(0)
                        comprobar_puente(fallos)
                        mensaje = consumidor.poll(0.05)
                        if mensaje is None:
                            continue
                        if mensaje.error():
                            raise KafkaException(mensaje.error())
                        identificador = guardar_en_staging(staging, mensaje)
                        consumidor.commit(message=mensaje, asynchronous=False)
                        guardados += 1
                        if args.ver_mensajes:
                            print(f"Recibido en MongoDB {identificador}.", flush=True)
                        elif guardados % 25 == 0:
                            print(f"Mensajes procesados en staging: {guardados}.", flush=True)
                finally:
                    productor.flush(5)
    finally:
        consumidor.close()
        print(f"Total de mensajes procesados en staging: {guardados}.", flush=True)


def cargar(args):
    import psycopg
    from pymongo import MongoClient

    from .carga import cargar_pendientes

    with (
        MongoClient(config.MONGO_URI, serverSelectionTimeoutMS=5000) as mongo,
        psycopg.connect(
            config.POSTGRES_DSN, password=config.POSTGRES_PASSWORD, connect_timeout=5,
        ) as postgres,
    ):
        totales = cargar_pendientes(mongo.smartpill.staging, postgres, args.tamano_lote)
    print(
        f"Carga finalizada. Cargados: {totales['cargado']}. "
        f"Duplicados: {totales['duplicado']}. Rechazados: {totales['rechazado']}.",
        flush=True,
    )


def entero_positivo(texto):
    valor = int(texto)
    if valor <= 0:
        raise argparse.ArgumentTypeError("Indica un entero mayor que cero.")
    return valor


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    comandos = parser.add_subparsers(dest="comando", required=True)
    modo_simular = comandos.add_parser("simular", help="Publica conteos sintéticos en MQTT.")
    modo_simular.add_argument("--dias", type=entero_positivo, default=35)
    modo_simular.add_argument("--conteos-por-dia", type=entero_positivo, default=10)
    modo_simular.add_argument("--semilla", type=int, default=11)
    modo_simular.set_defaults(ejecutar=simular)
    modo_stream = comandos.add_parser("stream", help="Transfiere mensajes de MQTT a Kafka y MongoDB.")
    modo_stream.add_argument(
        "--ver-mensajes", action="store_true", help="Muestra cada mensaje recibido en MongoDB.",
    )
    modo_stream.set_defaults(ejecutar=stream)
    modo_cargar = comandos.add_parser("cargar", help="Transforma y carga los pendientes a PostgreSQL.")
    modo_cargar.add_argument("--tamano-lote", type=entero_positivo, default=500)
    modo_cargar.set_defaults(ejecutar=cargar)
    args = parser.parse_args()
    try:
        args.ejecutar(args)
    except KeyboardInterrupt:
        return 0
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
