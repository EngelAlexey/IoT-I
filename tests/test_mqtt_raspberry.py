import json
import sqlite3
import unittest
from contextlib import closing
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import Mock, patch

from smartpill import configuracion as config, registros
from smartpill.almacenamiento_mqtt import enviar_pendiente_mqtt
from smartpill.carga import transformar


class PruebasMQTTRaspberry(unittest.TestCase):
    def setUp(self):
        temporal = TemporaryDirectory()
        self.addCleanup(temporal.cleanup)
        self.db = Path(temporal.name) / "smartpill.db"
        configuracion = patch.multiple(
            config, DB=self.db, BUCKET_S3="", PUBLICAR_MQTT=True, DISPOSITIVO_ID="raspberry-prueba",
        )
        configuracion.start()
        self.addCleanup(configuracion.stop)

    def leer_cola(self):
        with closing(sqlite3.connect(self.db)) as con:
            return con.execute("SELECT datos, enviado FROM envios_mqtt ORDER BY id_conteo").fetchall()

    def test_envia_historial_unica_vez_y_conserva_pendientes_sin_confirmar(self):
        with patch.object(config, "PUBLICAR_MQTT", False):
            registros.init_db()
            registros.guardar_registro(30, 27, "INCOMPLETO")

        registros.init_db()
        [(payload, enviado)] = self.leer_cola()
        evento = transformar(payload)
        self.assertEqual((evento["objetivo"], evento["detectadas"]), (30, 27))
        self.assertEqual(evento["origen"], "real")
        self.assertEqual(evento["dispositivo_id"], "raspberry-prueba")
        self.assertFalse(enviado)

        cliente = Mock()
        cliente.publish.return_value.is_published.return_value = False
        with self.assertRaises(TimeoutError):
            enviar_pendiente_mqtt(self.db, cliente)
        self.assertEqual(self.leer_cola(), [(payload, 0)])

        cliente.publish.return_value.is_published.return_value = True
        self.assertTrue(enviar_pendiente_mqtt(self.db, cliente))
        cliente.publish.assert_called_with(config.TOPICO_MQTT, payload, qos=1)
        registros.init_db()
        self.assertEqual(self.leer_cola(), [(payload, 1)])
        self.assertFalse(enviar_pendiente_mqtt(self.db, cliente))

    def test_el_guardado_nuevo_comparte_id_con_s3(self):
        with patch.object(config, "BUCKET_S3", "bucket-de-prueba"):
            registros.init_db()
            registros.guardar_registro(25, 26, "EXCEDIDO", b"jpeg de prueba")

        [(payload, enviado)] = self.leer_cola()
        mqtt = json.loads(payload)
        with closing(sqlite3.connect(self.db)) as con:
            s3 = json.loads(con.execute("SELECT datos FROM envios_s3").fetchone()[0])
        self.assertEqual(mqtt["id"], s3["id"])
        self.assertEqual(mqtt["imagen_s3"], s3["imagen_s3"])
        self.assertEqual((mqtt["origen"], mqtt["estado"], enviado), ("real", "EXCEDIDO", 0))
