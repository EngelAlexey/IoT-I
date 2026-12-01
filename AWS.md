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

3. Con Python 3.10 o posterior, instala Boto3 en el entorno de SmartPill. Si usas las dependencias del sistema de Raspberry Pi OS, crea el entorno virtual con `--system-site-packages` para conservar el acceso a ellas. Configura un perfil de AWS para el usuario de la Raspberry Pi con los permisos del paso anterior. [Entornos virtuales de Raspberry Pi OS](https://www.raspberrypi.com/documentation/computers/os.html#create-a-virtual-environment) · [Credenciales en Boto3](https://docs.aws.amazon.com/boto3/latest/guide/credentials.html)

   ```bash
   python3 -m venv --system-site-packages "$HOME/.smartpill-venv"
   source "$HOME/.smartpill-venv/bin/activate"
   python3 -m pip install --upgrade boto3
   export AWS_PROFILE=smartpill
   export AWS_DEFAULT_REGION=us-east-1  # Sustituir por la región del bucket.
   export SMARTPILL_S3_BUCKET=NOMBRE_DEL_BUCKET
   python3 -u contador_pastillas.py
   ```

## Comprobar un envío

1. Captura un conteo y selecciona **Guardar registro**.
2. Confirma que aparece en el historial local y que el proceso registra `[AWS S3] Guardado`.
3. Con una identidad que pueda leer el bucket, abre el JSON y el JPEG correspondiente en `smartpill/conteos/AAAA/MM/DD/`. Ambos comparten un identificador de evento. La ruta y la fecha del JSON se expresan en UTC.

El JSON incluye el objetivo, la cantidad detectada, la diferencia, el estado y la clave del JPEG. El JPEG corresponde al último fotograma procesado del conteo. La cantidad detectada se calcula con la mediana de las lecturas. Si se guarda un conteo sin una imagen disponible, se sube el JSON con `imagen_s3` en `null`.

Los conteos anteriores a la activación de AWS siguen disponibles en el historial local. Los archivos nuevos de AWS se generan al guardar un registro con el bucket configurado.
