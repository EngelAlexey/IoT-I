# SmartPill Counter

SmartPill cuenta pastillas con una cámara conectada a una Raspberry Pi y muestra el resultado en el monitor y en una interfaz web local. El botón **Guardar registro** almacena el conteo en SQLite. Con AWS configurado, cada registro se sincroniza con un bucket privado de Amazon S3.

El montaje del curso ITIEL-11 de UTN Pacífico usa una Raspberry Pi 4, una Camera Module 3 o v1.3, dos servos SG90 y un monitor HDMI.

## Estructura

```text
smartpill/       Aplicación, cámara, visión, registros y sincronización con S3.
docs/            Guía de AWS y propuesta del proyecto.
hardware/        Diseño del circuito.
data/            Base SQLite e historial local, generados al ejecutar.
```

## Ejecutar en la Raspberry Pi

Desde la raíz del proyecto, con Python 3.10 o posterior, instala las dependencias de Raspberry Pi OS y crea un entorno virtual que pueda utilizar los paquetes del sistema. [Picamera2](https://www.raspberrypi.com/documentation/accessories/camera-software.html) · [Entornos virtuales](https://www.raspberrypi.com/documentation/computers/os.html#create-a-virtual-environment)

```bash
sudo apt update
sudo apt install python3-venv python3-picamera2 python3-opencv python3-numpy python3-gpiozero
python3 -m venv --system-site-packages .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
python -u -m smartpill
```

Abre `http://IP_DE_LA_RASPBERRY:5000` desde la red local para usar la cámara, **Mover servos**, **Capturar** y **Guardar registro**. El comando `python3 -u contador_pastillas.py` sigue disponible para instalaciones que ya lo usaban.

Los controles de servos están encima de la imagen de la cámara. Usa **Mover servos en bucle** para repetir la vibración y **Detener bucle** para pararla antes de capturar o mover los servos una sola vez. En modo en vivo puedes seguir viendo el conteo.

Puedes abrir `smartpill/templates/index.html` con Go Live para revisar el diseño, el tema y el campo de objetivo. Abre la aplicación en el puerto 5000 para usar la cámara, los servos y el historial.

| Control del monitor | Acción |
| --- | --- |
| `0` a `9` y `Enter` | Escribir y confirmar el conteo objetivo. |
| `c` y `r` | Capturar con vibración y volver al modo en vivo, respectivamente. |
| `+`, `-` y `a` | Subir o bajar el contraste mínimo de las píldoras con el fondo o restablecer el ajuste. |
| `s` y `q` | Guardar el registro y salir, respectivamente. |

## Área y colores de detección

En el panel web, abre **Área de detección** debajo de la cámara. Edita **X**, **Y**, **Ancho** y **Alto** en píxeles y pulsa **Aplicar**. El origen está en la esquina superior izquierda de la imagen. El recuadro muestra el área analizada y el conteo vuelve al modo en vivo al cambiarla.

**Restablecer** recupera el área predeterminada. Los cambios del panel duran hasta reiniciar SmartPill. Para fijar un área de inicio, edita `ROI` como `(x, y, ancho, alto)` en `smartpill/configuracion.py`.

El contador reconoce la base negra y sus bordes verdes como superficie de conteo. Busca píldoras blancas comparando su brillo con el fondo cercano y usando sus bordes para distinguirlas de reflejos difusos. Si la luz directa deja una zona completamente blanca, usa luz difusa para recuperar el contorno de las píldoras. Delimita la bandeja con **Área de detección** si a su alrededor también hay superficies oscuras o verdes. El área mínima y los umbrales de color y brillo se pueden ajustar en `smartpill/configuracion.py`.

## Configuración local y AWS

El modo local funciona con los valores predeterminados. Para crear el archivo de configuración por primera vez, ejecuta `cp .env.example .env` en la raíz del proyecto y edita `.env`. Las variables ya definidas en el entorno tienen prioridad.

- `SMARTPILL_S3_BUCKET` activa la sincronización al indicar el nombre del bucket.
- `AWS_PROFILE` y `AWS_DEFAULT_REGION` indican a Boto3 qué perfil y región usar. Guarda las credenciales en el perfil local de AWS.
- `SMARTPILL_DB_PATH` permite elegir una base de datos con una ruta absoluta o relativa a la raíz del proyecto. La ruta predeterminada es `data/smartpill.db`. Si todavía está presente la base de la raíz y falta la de `data/`, la aplicación usa la base existente.

Consulta la configuración y verificación del primer envío en la [guía de AWS](docs/AWS.md). También puedes abrir la [propuesta del proyecto](docs/propuesta.md) y el [archivo del circuito](hardware/SmartPill.ckt).

## Conservar el historial al actualizar una instalación anterior

Si en la Raspberry Pi ya existe `smartpill.db` en la raíz, detén SmartPill y ejecuta lo siguiente **antes de actualizar el repositorio**. Este comando copia la base completa, incluidos los envíos pendientes a S3, y verifica la integridad de la copia y la cantidad de registros.

```bash
python3 - <<'PY'
import sqlite3
from contextlib import closing
from pathlib import Path

origen = Path("smartpill.db").resolve()
destino = Path("data/smartpill.db")
if destino.exists():
    raise SystemExit("data/smartpill.db ya existe. Revisa ambas bases antes de continuar.")

with closing(sqlite3.connect(origen.as_uri() + "?mode=ro", uri=True)) as anterior:
    destino.parent.mkdir(exist_ok=True)
    with closing(sqlite3.connect(destino)) as copia:
        anterior.backup(copia)
        total = anterior.execute("SELECT COUNT(*) FROM conteos").fetchone()
        if copia.execute("PRAGMA quick_check").fetchone() != ("ok",):
            raise SystemExit("La comprobación de integridad de la copia falló.")
        if copia.execute("SELECT COUNT(*) FROM conteos").fetchone() != total:
            raise SystemExit("La cantidad de registros de la copia no coincide.")
        print(f"Copia verificada: {destino} ({total[0]} registros)")
PY
```

Una vez verificada la copia, si `git status --short -- smartpill.db` muestra cambios en la base versionada, guárdalos con `git stash push -m "Respaldo de SmartPill" -- smartpill.db` antes de actualizar. SmartPill utilizará la base respaldada en `data/` tras la actualización.

Si antes arrancabas SmartPill desde otro directorio, la base anterior se encuentra en ese directorio. Puedes usar su ruta absoluta en `SMARTPILL_DB_PATH` para conservar esa ubicación.
