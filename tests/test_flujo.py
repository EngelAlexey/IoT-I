import json
import sqlite3
import unittest
from contextlib import closing
from datetime import datetime, timedelta, timezone

from smartpill.almacenamiento_s3 import encolar_envio, inicializar_envios
from smartpill.carga import transformar
from smartpill.simulador import generar_eventos


class PruebasFlujo(unittest.TestCase):
    def test_el_simulador_emite_los_casos_de_la_demostracion(self):
        fin = datetime(2026, 9, 20, 12, tzinfo=timezone.utc)
        eventos = list(generar_eventos(35, 10, 11, fin))
        self.assertEqual(eventos, list(generar_eventos(35, 10, 11, fin)))
        self.assertEqual(eventos[0], eventos[1])

        estados = set()
        dias = set()
        rechazados = 0
        for evento in eventos:
            try:
                limpio = transformar(json.dumps(evento))
            except ValueError:
                rechazados += 1
                continue
            dias.add(limpio["fecha"].date())
            estados.add(limpio["estado"])
            self.assertEqual(limpio["origen"], "simulado")
        self.assertEqual(estados, {"COINCIDENTE", "INCOMPLETO", "EXCEDIDO"})
        self.assertEqual(len(dias), 35)
        self.assertGreaterEqual(rechazados, 2)

    def test_la_carga_acepta_el_json_que_genera_s3(self):
        hora_local = timezone(timedelta(hours=-6))
        fecha = datetime(2026, 9, 20, 23, 40, tzinfo=hora_local)
        with closing(sqlite3.connect(":memory:")) as sqlite:
            inicializar_envios(sqlite)
            encolar_envio(sqlite, "bucket-de-prueba", fecha, 30, 27, "INCOMPLETO", None)
            payload = sqlite.execute("SELECT datos FROM envios_s3").fetchone()[0]

        evento = transformar(payload)
        self.assertEqual(evento["origen"], "real")
        self.assertEqual(evento["fecha"], datetime(2026, 9, 21, 5, 40, tzinfo=timezone.utc))
        self.assertEqual(evento["diferencia"], -3)
        self.assertEqual(evento["estado"], "INCOMPLETO")

    def test_la_carga_corrige_tipos_y_rechaza_faltantes(self):
        evento = {
            "id": "fbac1ec5-afef-4bfd-8d39-8b37619a42b4",
            "fecha": "2026-09-20T14:00:00Z",
            "objetivo": "30",
            "detectadas": "32",
            "estado": "COINCIDENTE",
        }
        limpio = transformar(json.dumps(evento))
        self.assertEqual(limpio["id"], "fbac1ec5afef4bfd8d398b37619a42b4")
        self.assertEqual(limpio["estado"], "EXCEDIDO")
        self.assertEqual(limpio["diferencia"], 2)

        for invalido in (None, "sin lectura", True, -1):
            with self.subTest(invalido=invalido):
                evento["detectadas"] = invalido
                with self.assertRaisesRegex(ValueError, "detectadas"):
                    transformar(json.dumps(evento))

        del evento["detectadas"]
        with self.assertRaisesRegex(ValueError, "detectadas"):
            transformar(json.dumps(evento))
        with self.assertRaisesRegex(ValueError, "JSON válido"):
            transformar(b"\xff")
