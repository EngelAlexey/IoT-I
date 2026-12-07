import unittest

import cv2
import numpy as np

from smartpill.vision import Contador


class PruebasLuzAmbiente(unittest.TestCase):
    def setUp(self):
        self.contador = Contador()
        self.frame = np.full((480, 640, 3), 240, dtype=np.uint8)
        cv2.rectangle(self.frame, (57, 68), (571, 405), (12, 16, 18), cv2.FILLED)
        for centro, color in (
            ((155, 190), (229, 235, 237)),
            ((451, 260), (229, 235, 237)),
            ((175, 315), (32, 34, 32)),
            ((310, 315), (35, 38, 37)),
            ((385, 180), (174, 230, 225)),
            ((500, 437), (245, 245, 245)),
        ):
            cv2.circle(self.frame, centro, 16, color, cv2.FILLED)

    def test_cuenta_en_luz_ambiente_y_respeta_el_area(self):
        for exposicion in (1, 0.55, 0.30):
            with self.subTest(exposicion=exposicion):
                frame = (self.frame * exposicion).astype(np.uint8)
                self.assertEqual(self.contador.contar(frame)[0], 2)
                self.assertEqual(self.contador.contar(frame, (60, 85, 230, 285))[0], 1)

    def test_sombra_abrupta_no_convierte_gris_en_blanco(self):
        frame = self.frame.copy()
        frame[:, :175] = frame[:, :175] * 0.28
        frame[:, 175:] = frame[:, 175:] * 0.85
        self.assertEqual(self.contador.contar(frame)[0], 2)

    def test_poca_luz_con_ruido_de_camara(self):
        ruido = np.random.default_rng(0).normal(0, 5, self.frame.shape)
        frame = np.clip(self.frame * 0.30 + ruido, 0, 255).astype(np.uint8)
        self.assertEqual(self.contador.contar(frame)[0], 2)

    def test_pildora_tenue_sobre_base_negra(self):
        frame = np.zeros_like(self.frame)
        cv2.rectangle(frame, (57, 68), (571, 405), (10, 10, 10), cv2.FILLED)
        cv2.circle(frame, (320, 240), 16, (47, 48, 49), cv2.FILLED)
        self.assertEqual(self.contador.contar(frame)[0], 1)
        self.contador.ajuste_brillo = 20
        self.assertEqual(self.contador.contar(frame)[0], 0)

    def test_descarta_una_pildora_fuera_de_la_base_negra(self):
        frame = np.full_like(self.frame, 110)
        cv2.rectangle(frame, (100, 100), (400, 380), (25, 25, 25), cv2.FILLED)
        cv2.circle(frame, (470, 220), 16, (225, 225, 225), cv2.FILLED)
        self.assertEqual(self.contador.contar(frame)[0], 0)
        cv2.circle(frame, (250, 220), 16, (225, 225, 225), cv2.FILLED)
        self.assertEqual(self.contador.contar(frame)[0], 1)

    def test_separa_pildoras_en_contacto_a_baja_resolucion(self):
        frame = np.full((240, 320, 3), 20, dtype=np.uint8)
        for centro in ((135, 120), (150, 120)):
            cv2.circle(frame, centro, 8, (225, 225, 225), cv2.FILLED)
        self.assertEqual(self.contador.contar(frame)[0], 2)
