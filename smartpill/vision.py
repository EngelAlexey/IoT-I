import cv2
import numpy as np

from .configuracion import (
    AREA_MAX_BASE,
    AREA_MIN_BASE,
    FONDO_OSCURO,
    MARGEN_BORDE,
    ROI,
    SEPARACION_WATERSHED,
)


class Contador:
    def __init__(self):
        self.umbral_manual = None

    def contar(self, frame):
        """Devuelve (cantidad, imagen_anotada, mascara)."""
        h_img, w_img = frame.shape[:2]
        escala_area = (w_img * h_img) / (640.0 * 480.0)
        area_min = AREA_MIN_BASE * escala_area
        area_max = AREA_MAX_BASE * escala_area

        if ROI:
            x0, y0, w, h = ROI
        else:
            x0 = int(w_img * MARGEN_BORDE)
            y0 = int(h_img * MARGEN_BORDE)
            w = w_img - 2 * x0
            h = h_img - 2 * y0
        zona = frame[y0:y0 + h, x0:x0 + w]

        # 1. Escala de grises + suavizado
        gris = cv2.cvtColor(zona, cv2.COLOR_BGR2GRAY)
        gris = cv2.GaussianBlur(gris, (5, 5), 0)

        # 2. Top-Hat / Black-Hat morfológico para aislar pastillas de fondos irregulares
        kernel_luz = cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (35, 35))
        if FONDO_OSCURO:
            realce = cv2.morphologyEx(gris, cv2.MORPH_TOPHAT, kernel_luz)
        else:
            realce = cv2.morphologyEx(gris, cv2.MORPH_BLACKHAT, kernel_luz)

        # 3. Umbralización sobre la imagen realzada
        if self.umbral_manual is None:
            _, mascara = cv2.threshold(realce, 0, 255, cv2.THRESH_BINARY + cv2.THRESH_OTSU)
        else:
            _, mascara = cv2.threshold(realce, self.umbral_manual, 255, cv2.THRESH_BINARY)

        # 4. Limpiar ruido y rellenar huecos internos de cada pastilla
        kernel = cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (3, 3))
        mascara = cv2.morphologyEx(mascara, cv2.MORPH_OPEN, kernel, iterations=2)
        mascara = cv2.morphologyEx(mascara, cv2.MORPH_CLOSE, kernel, iterations=2)

        # 5. Watershed para separar pastillas pegadas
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

        # 6. Filtrar regiones válidas por área y forma compacta (descarta bordes largos)
        anotada = frame.copy()
        cantidad = 0
        for etiqueta in range(2, n_marcas + 1):
            region = np.uint8(marcadores == etiqueta) * 255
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
            c = c + np.array([x0, y0])
            cv2.drawContours(anotada, [c], -1, (0, 255, 0), 2)
            M = cv2.moments(c)
            if M["m00"]:
                cx, cy = int(M["m10"] / M["m00"]), int(M["m01"] / M["m00"])
                cv2.putText(anotada, str(cantidad), (cx - 8, cy + 6),
                            cv2.FONT_HERSHEY_SIMPLEX, 0.6, (0, 0, 255), 2)

        cv2.rectangle(anotada, (x0, y0), (x0 + w, y0 + h), (255, 200, 0), 1)
        return cantidad, anotada, mascara
