import threading
import time

import cv2
import numpy as np
from flask import Flask, Response, jsonify, render_template, request

from . import configuracion as config
from .almacenamiento_s3 import sincronizar_s3
from .configuracion import (
    ALTO_VENTANA,
    ANCHO_VENTANA,
    LECTURAS_ESTABLES,
    MOSTRAR_EN_MONITOR,
    RESOLUCION,
)
from .hardware import Camara, VibradorBandeja
from .registros import guardar_registro, init_db, ultimos_registros
from .vision import Contador


class Estado:
    def __init__(self):
        self.lock = threading.Lock()
        self.objetivo = 30
        self.detectadas = 0
        self.congelado = False
        self.solicitar_captura = False
        self.jpeg = None
        self.imagen_conteo = None
        self.frame_id = 0
        self.historial = []

    def resultado(self):
        dif = self.detectadas - self.objetivo
        if dif < 0:
            return "INCOMPLETO", f"Faltan {-dif} pastillas", (0, 0, 255)
        if dif > 0:
            return "EXCEDIDO", f"Sobran {dif} pastillas", (0, 165, 255)
        return "COINCIDENTE", "Cantidad correcta", (0, 200, 0)


estado = Estado()
contador = Contador()
vibrador = VibradorBandeja()
lock_vibrador = threading.Lock()


def guardar_conteo_actual():
    with estado.lock:
        objetivo = estado.objetivo
        detectadas = estado.detectadas
        resultado, _, _ = estado.resultado()
        imagen = estado.imagen_conteo

    jpeg = None
    if config.BUCKET_S3 and imagen is not None:
        try:
            ok, buffer = cv2.imencode(".jpg", imagen, [cv2.IMWRITE_JPEG_QUALITY, 80])
            if ok:
                jpeg = buffer.tobytes()
        except cv2.error as error:
            print(f"[Camara] Error al codificar la imagen del conteo: {error}", flush=True)

    guardar_registro(objetivo, detectadas, resultado, jpeg)
    return objetivo, detectadas, resultado


def dibujar_panel(img, entrada_objetivo):
    est, msg, color = estado.resultado()
    h, w = img.shape[:2]

    escala = max(0.55, min(1.35, w / 1280.0))
    alto_panel = max(65, int(95 * escala))
    grosor = max(1, int(round(2 * escala)))
    grosor_msg = max(2, int(round(3 * escala)))

    cv2.rectangle(img, (0, 0), (w, alto_panel), (30, 30, 30), -1)

    y_fila1 = int(alto_panel * 0.38)
    y_fila2 = int(alto_panel * 0.84)

    x_obj = int(w * 0.015)
    x_det = int(w * 0.22)
    x_dif = int(w * 0.45)

    cv2.putText(img, f"Obj: {estado.objetivo}", (x_obj, y_fila1),
                cv2.FONT_HERSHEY_SIMPLEX, 0.85 * escala, (255, 255, 255), grosor)
    cv2.putText(img, f"Det: {estado.detectadas}", (x_det, y_fila1),
                cv2.FONT_HERSHEY_SIMPLEX, 0.85 * escala, (255, 255, 255), grosor)
    cv2.putText(img, f"Dif: {estado.detectadas - estado.objetivo:+d}", (x_dif, y_fila1),
                cv2.FONT_HERSHEY_SIMPLEX, 0.85 * escala, (255, 255, 255), grosor)

    cv2.putText(img, msg, (x_obj, y_fila2),
                cv2.FONT_HERSHEY_SIMPLEX, 0.95 * escala, color, grosor_msg)

    modo = "CAPTURA" if estado.congelado else "EN VIVO"
    umbral = "auto" if contador.umbral_manual is None else contador.umbral_manual
    info_der = f"{modo} | umb:{umbral}"
    (tw, _), _ = cv2.getTextSize(info_der, cv2.FONT_HERSHEY_SIMPLEX, 0.58 * escala, 1)
    cv2.putText(img, info_der, (max(x_dif, w - tw - int(w * 0.015)), y_fila2),
                cv2.FONT_HERSHEY_SIMPLEX, 0.58 * escala, (200, 200, 200), 1)

    if entrada_objetivo:
        cv2.putText(img, f"Nuevo objetivo: {entrada_objetivo}_  (Enter)",
                    (x_obj, h - max(15, int(20 * escala))),
                    cv2.FONT_HERSHEY_SIMPLEX, 0.75 * escala, (0, 255, 255), grosor)
    return img


def frame_sin_senal():
    lienzo = np.zeros((RESOLUCION[1], RESOLUCION[0], 3), dtype=np.uint8)
    lienzo[:] = (25, 25, 35)
    cv2.putText(lienzo, "Esperando senal de camara...", (40, RESOLUCION[1] // 2),
                cv2.FONT_HERSHEY_SIMPLEX, 0.9, (0, 200, 255), 2)
    return dibujar_panel(lienzo, "")


def ejecutar_captura_con_vibracion(cam):
    with lock_vibrador:
        with estado.lock:
            estado.solicitar_captura = False
        vibrador.vibrar()
        with estado.lock:
            estado.congelado = False

        ultimo_frame = None
        lecturas = []
        for _ in range(LECTURAS_ESTABLES):
            f = cam.leer()
            if f is not None:
                n, anotada, _ = contador.contar(f)
                lecturas.append(n)
                ultimo_frame = anotada
        with estado.lock:
            if lecturas:
                estado.historial = (estado.historial + lecturas)[-LECTURAS_ESTABLES:]
                estado.detectadas = int(np.median(lecturas))
                estado.imagen_conteo = ultimo_frame
            estado.congelado = True
    return ultimo_frame


def bucle_camara():
    with estado.lock:
        estado.congelado = False
        estado.solicitar_captura = False

    cam = Camara()
    entrada = ""
    ultimo = None

    ok_init, buf_init = cv2.imencode(".jpg", frame_sin_senal(), [int(cv2.IMWRITE_JPEG_QUALITY), 80])
    if ok_init:
        with estado.lock:
            estado.jpeg = buf_init.tobytes()
            estado.frame_id += 1

    if MOSTRAR_EN_MONITOR:
        cv2.namedWindow("SmartPill Counter", cv2.WINDOW_NORMAL)
        if ANCHO_VENTANA and ALTO_VENTANA:
            cv2.resizeWindow("SmartPill Counter", ANCHO_VENTANA, ALTO_VENTANA)

    try:
        while True:
            with estado.lock:
                pedida = estado.solicitar_captura
                congelado_actual = estado.congelado

            if pedida:
                captura = ejecutar_captura_con_vibracion(cam)
                congelado_actual = True
                if captura is not None:
                    ultimo = captura

            if not congelado_actual or ultimo is None:
                frame = cam.leer()
                if frame is not None:
                    cantidad, anotada, _ = contador.contar(frame)
                    estado.historial = (estado.historial + [cantidad])[-LECTURAS_ESTABLES:]
                    with estado.lock:
                        estado.detectadas = int(np.median(estado.historial))
                        estado.imagen_conteo = anotada
                    ultimo = anotada
                elif ultimo is None:
                    vista_espera = dibujar_panel(frame_sin_senal(), entrada)
                    ok_e, buf_e = cv2.imencode(".jpg", vista_espera, [int(cv2.IMWRITE_JPEG_QUALITY), 80])
                    if ok_e:
                        with estado.lock:
                            estado.jpeg = buf_e.tobytes()
                            estado.frame_id += 1
                    if MOSTRAR_EN_MONITOR:
                        cv2.imshow("SmartPill Counter", vista_espera)
                        if (cv2.waitKey(1) & 0xFF) == ord("q"):
                            break
                    time.sleep(0.05)
                    continue

            vista = dibujar_panel(ultimo.copy(), entrada)
            ok, buf = cv2.imencode(".jpg", vista, [int(cv2.IMWRITE_JPEG_QUALITY), 80])
            if ok:
                with estado.lock:
                    estado.jpeg = buf.tobytes()
                    estado.frame_id += 1

            if MOSTRAR_EN_MONITOR:
                cv2.imshow("SmartPill Counter", vista)
                tecla = cv2.waitKey(1) & 0xFF
                if tecla == ord("q"):
                    break
                elif ord("0") <= tecla <= ord("9"):
                    entrada += chr(tecla)
                elif tecla in (13, 10) and entrada:
                    with estado.lock:
                        estado.objetivo = int(entrada)
                    entrada = ""
                elif tecla == 8:
                    entrada = entrada[:-1]
                elif tecla == ord("c"):
                    captura = ejecutar_captura_con_vibracion(cam)
                    if captura is not None:
                        ultimo = captura
                elif tecla == ord("r"):
                    with estado.lock:
                        estado.congelado = False
                elif tecla == ord("+"):
                    contador.umbral_manual = min(255, (contador.umbral_manual or 127) + 5)
                elif tecla == ord("-"):
                    contador.umbral_manual = max(0, (contador.umbral_manual or 127) - 5)
                elif tecla == ord("a"):
                    contador.umbral_manual = None
                elif tecla == ord("s"):
                    objetivo, detectadas, est = guardar_conteo_actual()
                    print(f"Registro guardado: {objetivo} / {detectadas} ({est})", flush=True)
            else:
                time.sleep(0.03)
    finally:
        with lock_vibrador:
            vibrador.cerrar()
        cam.cerrar()
        cv2.destroyAllWindows()


# Rutas relativas a index.html para abrir la misma vista con Go Live.
app = Flask(__name__, static_folder="templates/static", static_url_path="/static")


@app.route("/")
def index():
    return render_template("index.html")


@app.route("/video_feed")
def video_feed():
    def generar():
        ultimo_id = -1
        while True:
            with estado.lock:
                frame_bytes = estado.jpeg
                actual_id = estado.frame_id

            if frame_bytes is not None and actual_id != ultimo_id:
                ultimo_id = actual_id
                yield (
                    b"--frame\r\n"
                    b"Content-Type: image/jpeg\r\n"
                    b"Cache-Control: no-cache\r\n\r\n"
                    + frame_bytes
                    + b"\r\n"
                )
            time.sleep(0.04)

    return Response(
        generar(),
        mimetype="multipart/x-mixed-replace; boundary=frame",
        headers={"Cache-Control": "no-store, no-cache, must-revalidate, max-age=0"},
    )


@app.route("/estado")
def api_estado():
    with estado.lock:
        est, msg, _ = estado.resultado()
        return jsonify(objetivo=estado.objetivo, detectadas=estado.detectadas,
                       diferencia=estado.detectadas - estado.objetivo,
                       estado=est, mensaje=msg, congelado=estado.congelado,
                       servos_disponibles=bool(vibrador.servos))


@app.route("/objetivo", methods=["POST"])
def api_objetivo():
    datos = request.json
    with estado.lock:
        objetivo = int(datos.get("objetivo", estado.objetivo))
        estado.objetivo = objetivo
    return jsonify(ok=True, objetivo=objetivo)


@app.route("/capturar", methods=["POST"])
def api_capturar():
    with estado.lock:
        if estado.solicitar_captura or lock_vibrador.locked():
            return jsonify(ok=False, mensaje="La bandeja está ocupada."), 409
        estado.solicitar_captura = True
    time.sleep(1.3)
    return jsonify(ok=True, detectadas=estado.detectadas)


@app.route("/servos", methods=["POST"])
def api_servos():
    with estado.lock:
        if estado.solicitar_captura or not lock_vibrador.acquire(blocking=False):
            return jsonify(ok=False, mensaje="La bandeja está ocupada."), 409

    try:
        if not vibrador.servos:
            return jsonify(ok=False, mensaje="No hay servos disponibles."), 503

        vibrador.vibrar()
        return jsonify(ok=True)
    except Exception:
        app.logger.exception("Error al mover los servos de la bandeja")
        return jsonify(ok=False, mensaje="No se pudieron mover los servos."), 500
    finally:
        lock_vibrador.release()


@app.route("/vivo", methods=["POST"])
def api_vivo():
    with estado.lock:
        estado.congelado = False
    return jsonify(ok=True)


@app.route("/guardar", methods=["POST"])
def api_guardar():
    guardar_conteo_actual()
    return jsonify(ok=True)


@app.route("/registros")
def api_registros():
    return jsonify(ultimos_registros())


def main():
    init_db()
    detener_s3 = threading.Event()
    if config.BUCKET_S3:
        threading.Thread(target=sincronizar_s3, args=(config.DB, config.BUCKET_S3, detener_s3),
                         daemon=True).start()
    threading.Thread(target=lambda: app.run(host="0.0.0.0", port=5000, debug=False,
                                            use_reloader=False), daemon=True).start()
    try:
        bucle_camara()
    finally:
        detener_s3.set()
