import time
from contextlib import ExitStack

import cv2

from .configuracion import (
    AMPLITUD_VIBRACION,
    CICLOS_VIBRACION,
    PAUSA_VIBRACION,
    PINES_SERVO,
    RESOLUCION,
)


try:
    from picamera2 import Picamera2
    USAR_PICAMERA = True
except ImportError:
    USAR_PICAMERA = False

try:
    from gpiozero import AngularServo
    USAR_SERVO = True
except ImportError:
    USAR_SERVO = False


class Camara:
    def __init__(self):
        self.picam2 = None
        self.cap = None
        if USAR_PICAMERA:
            try:
                self.picam2 = Picamera2()
                config = self.picam2.create_video_configuration(
                    # Picamera2 entrega los canales en orden BGR con RGB888.
                    main={"size": RESOLUCION, "format": "RGB888"},
                    buffer_count=2
                )
                self.picam2.configure(config)
                self.picam2.start()
                time.sleep(1.5)
                print(f"[Camara] Picamera2 iniciada a {RESOLUCION}", flush=True)
            except Exception as e:
                print(f"[ERROR Camara] Falló Picamera2: {e}", flush=True)
                self.picam2 = None

        if self.picam2 is None:
            self.cap = cv2.VideoCapture(0)
            self.cap.set(cv2.CAP_PROP_FRAME_WIDTH, RESOLUCION[0])
            self.cap.set(cv2.CAP_PROP_FRAME_HEIGHT, RESOLUCION[1])
            print(f"[Camara] Usando VideoCapture(0) a {RESOLUCION}", flush=True)

    def leer(self):
        """Captura y devuelve un frame en formato BGR de OpenCV."""
        if self.picam2 is not None:
            try:
                frame = self.picam2.capture_array()
                if frame is not None and frame.ndim == 3 and frame.shape[2] == 4:
                    frame = cv2.cvtColor(frame, cv2.COLOR_BGRA2BGR)
                return frame
            except Exception as e:
                print(f"[WARN Camara] Error al leer frame de Picamera2: {e}", flush=True)
                return None
        elif self.cap is not None and self.cap.isOpened():
            ret, frame = self.cap.read()
            if ret:
                return frame
        return None

    def cerrar(self):
        """Libera los recursos de la cámara de forma segura."""
        if self.picam2 is not None:
            try:
                self.picam2.stop()
                self.picam2.close()
            except Exception:
                pass
        if self.cap is not None:
            try:
                self.cap.release()
            except Exception:
                pass


class VibradorBandeja:
    def __init__(self, pines=PINES_SERVO):
        self.servos = []
        if USAR_SERVO:
            for pin in pines:
                try:
                    s = AngularServo(
                        pin,
                        min_angle=-90,
                        max_angle=90,
                        min_pulse_width=0.0005,
                        max_pulse_width=0.0025
                    )
                    s.angle = 0
                    self.servos.append(s)
                except Exception as e:
                    print(f"Aviso servo en GPIO {pin}: {e}", flush=True)
            if self.servos:
                time.sleep(0.2)
                for s in self.servos:
                    s.detach()

    def vibrar(self, detener=None):
        """Sacude la bandeja con los servos disponibles."""
        if not self.servos:
            return

        pausar = time.sleep if detener is None else detener.wait
        with ExitStack() as desconexion:
            for s in self.servos:
                desconexion.callback(s.detach)

            angulos = (AMPLITUD_VIBRACION, -AMPLITUD_VIBRACION) * CICLOS_VIBRACION
            for angulo in angulos:
                for s in self.servos:
                    s.angle = angulo
                if pausar(PAUSA_VIBRACION):
                    break

            for s in self.servos:
                s.angle = 0
            time.sleep(0.15)
        pausar(0.25)

    def cerrar(self):
        for s in self.servos:
            try:
                s.detach()
                s.close()
            except Exception:
                pass
        self.servos.clear()
