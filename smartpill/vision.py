from math import ceil

import cv2
import numpy as np

from .configuracion import (
    AREA_MAX_BASE,
    AREA_MIN_BASE,
    BLANCO_BRILLO_MIN,
    BLANCO_CONTRASTE_MIN,
    BLANCO_SATURACION_MAX,
    NEGRO_BRILLO_MAX,
    RESOLUCION,
    SEPARACION_WATERSHED,
    roi_predeterminada,
)


class Contador:
    def __init__(self):
        self.ajuste_brillo = 0

    def contar(self, frame, roi=None):
        """Devuelve (cantidad, imagen_anotada, mascara) para la ROI en RESOLUCION."""
        h_img, w_img = frame.shape[:2]
        escala_area = (w_img * h_img) / (640.0 * 480.0)
        area_min = AREA_MIN_BASE * escala_area
        area_max = AREA_MAX_BASE * escala_area

        x, y, ancho, alto = roi_predeterminada() if roi is None else roi
        ancho_base, alto_base = RESOLUCION
        x0 = x * w_img // ancho_base
        y0 = y * h_img // alto_base
        x1 = ceil((x + ancho) * w_img / ancho_base)
        y1 = ceil((y + alto) * h_img / alto_base)
        zona = frame[y0:y1, x0:x1]
        anotada = frame.copy()
        cv2.rectangle(anotada, (x0, y0), (x1 - 1, y1 - 1), (255, 200, 0), 1)

        suavizada = cv2.GaussianBlur(zona, (3, 3), 0)
        hsv = cv2.cvtColor(suavizada, cv2.COLOR_BGR2HSV)
        brillo_suavizado = hsv[:, :, 2]
        negro = cv2.inRange(brillo_suavizado, 0, NEGRO_BRILLO_MAX)
        contornos_negros, _ = cv2.findContours(negro, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
        bandeja = np.zeros_like(negro)
        if not contornos_negros:
            return 0, anotada, bandeja

        # El contorno exterior incluye los huecos de la bandeja cubiertos por pastillas.
        contorno_bandeja = max(contornos_negros, key=cv2.contourArea)
        cv2.drawContours(bandeja, [contorno_bandeja], -1, 255, cv2.FILLED)
        blanco = cv2.inRange(hsv, (0, 0, BLANCO_BRILLO_MIN), (179, BLANCO_SATURACION_MAX, 255))
        candidatas = cv2.bitwise_and(blanco, bandeja)
        if not cv2.countNonZero(candidatas):
            return 0, anotada, candidatas

        # Estimar el brillo local con una ventana mayor que el área de una pastilla.
        lado_fondo = 2 * ceil(area_max ** 0.5 / 2) + 1
        kernel_fondo = cv2.getStructuringElement(cv2.MORPH_RECT, (lado_fondo, lado_fondo))
        brillo_fondo = cv2.morphologyEx(brillo_suavizado, cv2.MORPH_OPEN, kernel_fondo)
        # Usar el brillo original para conservar el borde entre pastillas juntas.
        contraste = cv2.subtract(zona.max(axis=2), brillo_fondo)
        umbral = max(1, BLANCO_CONTRASTE_MIN + self.ajuste_brillo)
        candidatas[contraste < umbral] = 0

        # Limpiar ruido antes de separar las pastillas pegadas.
        kernel = cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (3, 3))
        mascara = cv2.morphologyEx(candidatas, cv2.MORPH_OPEN, kernel, iterations=2)
        mascara = cv2.morphologyEx(mascara, cv2.MORPH_CLOSE, kernel, iterations=2)
        mascara = cv2.bitwise_and(mascara, candidatas)
        if not cv2.countNonZero(mascara):
            return 0, anotada, mascara

        fondo_seguro = cv2.dilate(mascara, kernel, iterations=3)
        dist = cv2.distanceTransform(mascara, cv2.DIST_L2, 5)
        frente_seguro = np.zeros_like(mascara)
        n_blobs, blobs = cv2.connectedComponents(mascara)
        for b in range(1, n_blobs):
            sel = blobs == b
            local_max = dist[sel].max()
            if local_max > 0:
                frente_seguro[sel & (dist > SEPARACION_WATERSHED * local_max)] = 255
        desconocido = cv2.subtract(fondo_seguro, frente_seguro)

        n_marcas, marcadores = cv2.connectedComponents(frente_seguro)
        marcadores = marcadores + 1
        marcadores[desconocido == 255] = 0
        marcadores = cv2.watershed(zona.copy(), marcadores)

        # Filtrar regiones por área y forma compacta dentro de la máscara blanca.
        cantidad = 0
        for etiqueta in range(2, n_marcas + 1):
            region = np.uint8(marcadores == etiqueta) * 255
            region = cv2.bitwise_and(region, mascara)
            contornos, _ = cv2.findContours(region, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
            if not contornos:
                continue
            c = max(contornos, key=cv2.contourArea)
            area = cv2.contourArea(c)
            if not (area_min <= area <= area_max):
                continue

            _, _, bw, bh = cv2.boundingRect(c)
            proporcion = max(bw, bh) / max(1, min(bw, bh))
            solidez = area / max(1.0, cv2.contourArea(cv2.convexHull(c)))
            if proporcion > 4.0 or solidez < 0.75:
                continue

            cantidad += 1
            c = c + np.array([x0, y0], dtype=c.dtype)
            cv2.drawContours(anotada, [c], -1, (0, 255, 0), 2)
            M = cv2.moments(c)
            if M["m00"]:
                cx, cy = int(M["m10"] / M["m00"]), int(M["m01"] / M["m00"])
                cv2.putText(anotada, str(cantidad), (cx - 8, cy + 6),
                            cv2.FONT_HERSHEY_SIMPLEX, 0.6, (0, 0, 255), 2)

        return cantidad, anotada, mascara
