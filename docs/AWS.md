# Almacenamiento de SmartPill en AWS

SmartPill usa **Amazon S3** para guardar el conteo en JSON y la imagen disponible en JPEG. **AWS IAM** autoriza a la Raspberry Pi a escribir en el prefijo de la aplicación dentro de un bucket privado.

La sincronización se activa al configurar `SMARTPILL_S3_BUCKET`. Cada vez que se pulsa **Guardar registro** en la web o **s** en el monitor, SQLite guarda el conteo y el envío pendiente en una sola transacción. La aplicación envía los archivos en segundo plano y reintenta después de un fallo o al reiniciar con el mismo bucket.

## Configuración en la Raspberry Pi

1. Crea un bucket S3 de propósito general con el bloqueo de acceso público activado y el cifrado predeterminado de S3 (SSE-S3).
2. Dale a la identidad de ejecución de SmartPill esta política de IAM, reemplazando `NOMBRE_DEL_BUCKET` por el nombre real.

   ```json
   {
     "Version": "2012-10-17",
     "Statement": [
       {
         "Effect": "Allow",
         "Action": "s3:PutObject",
         "Resource": "arn:aws:s3:::NOMBRE_DEL_BUCKET/smartpill/conteos/*"
       }
     ]
   }
   ```

3. Prepara el entorno de SmartPill y, con AWS CLI instalado, configura un perfil de AWS para el mismo usuario de Linux que ejecuta SmartPill. Usa la identidad con los permisos del paso anterior y la región del bucket. [Instalación de SmartPill](../README.md#ejecutar-en-la-raspberry-pi) · [Instalar AWS CLI](https://docs.aws.amazon.com/cli/latest/userguide/getting-started-install.html) · [Configurar un perfil de AWS](https://docs.aws.amazon.com/cli/latest/userguide/cli-configure-files.html)

   ```bash
   aws configure --profile smartpill
   aws sts get-caller-identity --profile smartpill
   ```

4. Desde la raíz del proyecto, copia `.env.example` a `.env` al configurar SmartPill por primera vez. Edita `.env` con tus valores. Usa el nombre real del bucket y su región. Las credenciales se leen del perfil de AWS.

   ```dotenv
   AWS_PROFILE=smartpill
   AWS_DEFAULT_REGION=us-east-1
   SMARTPILL_S3_BUCKET=NOMBRE_DEL_BUCKET
   ```

5. Con el entorno virtual activo, ejecuta `python -u -m smartpill`.

## Comprobar un envío

1. Captura un conteo y selecciona **Guardar registro**.
2. Confirma que aparece en el historial local y que el proceso registra `[AWS S3] Guardado`.
3. Con una identidad que pueda leer el bucket, abre el JSON y el JPEG correspondiente en `smartpill/conteos/AAAA/MM/DD/`. Ambos comparten un identificador de evento. La ruta y la fecha del JSON se expresan en UTC.

El JSON incluye el objetivo, la cantidad detectada, la diferencia, el estado y la clave del JPEG. El JPEG corresponde al último fotograma procesado del conteo. La cantidad detectada se calcula con la mediana de las lecturas. Si se guarda un conteo sin una imagen disponible, se sube el JSON con `imagen_s3` en `null`.

Los conteos anteriores a la activación de AWS siguen disponibles en el historial local. Los archivos nuevos de AWS se generan al guardar un registro con el bucket configurado.
