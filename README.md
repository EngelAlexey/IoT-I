# SmartPill Counter

SmartPill cuenta pastillas con una cámara conectada a una Raspberry Pi y muestra el resultado en el monitor y en una interfaz web local. El botón **Guardar registro** almacena el conteo en SQLite. Con AWS configurado, cada registro se sincroniza con un bucket privado de Amazon S3.

El montaje del curso ITIEL-11 de UTN Pacífico usa una Raspberry Pi 4, una Camera Module 3 o v1.3, dos servos SG90 y un monitor HDMI.

## Estructura

```text
smartpill/       Aplicación, cámara, visión, registros y sincronización con S3.
docs/            Guía de AWS y propuesta del proyecto.
hardware/        Diseño del circuito.
data/            Base SQLite e historial local, generados al ejecutar.
infra/           Configuración del bróker MQTT de la demostración.
powerbi/         Proyecto de Power BI Desktop del Data Warehouse.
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

El contador identifica la base negra por su bajo brillo y busca píldoras blancas dentro de su contorno. Compara su brillo con el fondo cercano para compensar diferencias de iluminación. Si alrededor de la base también hay superficies oscuras, delimita la base con **Área de detección**. Los umbrales `NEGRO_BRILLO_MAX` y `BLANCO_CONTRASTE_MIN` se pueden ajustar en `smartpill/configuracion.py`.

## Configuración local y AWS

El modo local funciona con los valores predeterminados. Para crear el archivo de configuración por primera vez, ejecuta `cp .env.example .env` en la raíz del proyecto y edita `.env`. Las variables ya definidas en el entorno tienen prioridad.

- `SMARTPILL_S3_BUCKET` activa la sincronización al indicar el nombre del bucket.
- `AWS_PROFILE` y `AWS_DEFAULT_REGION` indican a Boto3 qué perfil y región usar. Guarda las credenciales en el perfil local de AWS.
- `SMARTPILL_DB_PATH` permite elegir una base de datos con una ruta absoluta o relativa a la raíz del proyecto. La ruta predeterminada es `data/smartpill.db`. Si todavía está presente la base de la raíz y falta la de `data/`, la aplicación usa la base existente.

Consulta la configuración y verificación del primer envío en la [guía de AWS](docs/AWS.md). También puedes abrir la [propuesta del proyecto](docs/propuesta.md) y el [archivo del circuito](hardware/SmartPill.ckt).

## Demostración de streaming y Power BI

El simulador publica los mismos campos de conteo que SmartPill guarda en S3. Genera un historial de días completos en hora de Costa Rica con variación de volumen, conteos correctos, faltantes y sobrantes, además de mensajes incompletos, inválidos y duplicados.

```text
Simulador Python → MQTT → Kafka → MongoDB (staging)
MongoDB → carga por lotes en Python → PostgreSQL → Power BI
```

Con Docker Desktop abierto, ejecuta desde la raíz en PowerShell. El primer arranque descarga las imágenes. Los puertos y credenciales de `compose.yaml` son para esta demostración en la misma laptop.

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements-flujo.txt
docker compose up -d --wait
.\.venv\Scripts\python.exe -u -m smartpill.flujo stream
```

Cuando el comando indique **Streaming listo**, déjalo abierto. En otra terminal, publica 35 días de conteos sintéticos. La semilla permite repetir los mismos eventos para la misma ventana de fechas.

```powershell
.\.venv\Scripts\python.exe -m smartpill.flujo simular --dias 35 --conteos-por-dia 10
```

El comando muestra el total publicado. Comprueba que los mensajes llegaron a MongoDB y lanza la carga manual.

```powershell
docker compose exec mongo mongosh smartpill --quiet --eval "db.staging.countDocuments({estado_lote:'pendiente'})"
.\.venv\Scripts\python.exe -m smartpill.flujo cargar
```

Cada ejecución procesa los pendientes al inicio del lote. Normaliza fechas y números, recalcula la diferencia y el estado, deduplica por UUID y carga `public.conteos`. Los mensajes originales quedan en MongoDB con su `estado_lote` y, si se rechazaron, con el motivo. Puedes repetir **cargar** después de publicar más conteos.

Para verificar las etapas durante la presentación, consulta el tópico, los rechazos y los conteos cargados.

```powershell
docker compose exec kafka /opt/kafka/bin/kafka-topics.sh --bootstrap-server kafka:29092 --describe --topic smartpill.conteos
docker compose exec mongo mongosh smartpill --quiet --eval "db.staging.find({estado_lote:'rechazado'},{motivo_rechazo:1}).limit(3).toArray()"
docker compose exec postgres psql -U smartpill -d smartpill -c "SELECT estado, count(*) FROM public.conteos GROUP BY estado ORDER BY estado"
```

Después del primer lote, abre [SmartPill.pbip](powerbi/SmartPill.pbip) con Power BI Desktop y selecciona **Actualizar**. Usa autenticación **Base de datos** con usuario `smartpill` y contraseña `smartpill_dev` para el servidor local `127.0.0.1:5432` y la base `smartpill`. En **Origen de los conteos**, selecciona **simulado** para revisar el historial generado. El informe incluye volumen, coincidencia, objetivos frente a detecciones y una proyección a siete días con el promedio diario de los últimos 14 días. Actualiza el informe después de cada carga. [Conector de PostgreSQL](https://learn.microsoft.com/es-es/power-query/connectors/postgresql)

Para parar la demostración, pulsa **Ctrl+C** en la terminal de streaming y ejecuta `docker compose stop`. Los volúmenes guardan los datos entre sesiones.

Documentación de los servicios utilizados. [Mosquitto](https://mosquitto.org/documentation/) · [Apache Kafka](https://kafka.apache.org/documentation/) · [MongoDB](https://www.mongodb.com/docs/manual/) · [PostgreSQL](https://www.postgresql.org/docs/)

### Demostración con la Raspberry Pi 4

Docker y Power BI se ejecutan en la laptop. La Raspberry lee su SQLite y envía los conteos reales por MQTT. Al activar el envío, SmartPill pone en cola el historial que ya tenía guardado y también los nuevos registros que se guarden en su panel. Cada conteo conserva el mismo identificador para que un reintento se deduplique en PostgreSQL.

En la laptop, actualiza el repositorio y abre el streaming antes de arrancar el envío de la Raspberry.

```powershell
git pull --ff-only origin main
docker compose up -d --wait
.\.venv\Scripts\python.exe -u -m smartpill.flujo stream --ver-mensajes
```

Deja esa terminal abierta. En otra, abre un túnel SSH desde la laptop hacia la Raspberry con su IP y usuario reales. Con SSH habilitado en la Raspberry, el puerto `1884` de su loopback se comunica con el bróker local de la laptop. Mantén esta sesión abierta durante la demostración. [SSH en Raspberry Pi](https://www.raspberrypi.com/documentation/computers/remote-access.html#enable-the-ssh-server) · [Reenvío remoto de OpenSSH](https://man.openbsd.org/ssh#R)

```powershell
ssh -N -T -o ExitOnForwardFailure=yes -R 127.0.0.1:1884:127.0.0.1:1883 USUARIO@IP_RASPBERRY
```

En la Raspberry, actualiza el repositorio e instala la dependencia de MQTT desde el entorno virtual que ya usa SmartPill.

```bash
git pull --ff-only origin main
source .venv/bin/activate
python -m pip install -r requirements.txt
```

Agrega o actualiza estas variables en el archivo `.env` de la Raspberry.

```dotenv
SMARTPILL_MQTT_PUBLICAR=1
SMARTPILL_MQTT_HOST=127.0.0.1
SMARTPILL_MQTT_PORT=1884
SMARTPILL_DISPOSITIVO_ID=smartpill-raspberry
```

Reinicia SmartPill desde la terminal del monitor de la Raspberry con `python -u -m smartpill`. Espera a que llegue el historial, ejecuta la carga y actualiza Power BI para establecer el total de partida. Luego muestra la actualización con un conteo nuevo.

1. En el panel de SmartPill, pulsa **Capturar** y después **Guardar registro**.
2. En el streaming de la laptop, aparecerá **Recibido en MongoDB** con el identificador de Kafka.
3. En otra terminal de la laptop, ejecuta `.\.venv\Scripts\python.exe -m smartpill.flujo cargar`.
4. En Power BI, pulsa **Inicio → Actualizar** y revisa la vista real. La tarjeta **Conteos registrados** debe subir en uno. El objetivo y las detectadas aumentan según los valores de ese registro. [Actualización en modo Importación](https://learn.microsoft.com/es-es/power-bi/connect-data/refresh-data#semantic-models-in-import-mode)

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
