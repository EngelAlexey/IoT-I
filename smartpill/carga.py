"""Transformación por lotes de los conteos de MongoDB a PostgreSQL."""

import json
from datetime import datetime, timezone
from uuid import UUID


ESQUEMA_CONTEOS = """
CREATE TABLE IF NOT EXISTS public.conteos (
    id text PRIMARY KEY,
    fecha timestamptz NOT NULL,
    dia date GENERATED ALWAYS AS ((fecha AT TIME ZONE 'America/Costa_Rica')::date) STORED,
    objetivo integer NOT NULL CHECK (objetivo > 0),
    detectadas integer NOT NULL CHECK (detectadas >= 0),
    diferencia integer NOT NULL,
    estado text NOT NULL CHECK (estado IN ('COINCIDENTE', 'INCOMPLETO', 'EXCEDIDO')),
    origen text NOT NULL CHECK (origen IN ('real', 'simulado')),
    dispositivo_id text NOT NULL,
    staging_id text NOT NULL
)
"""

INSERTAR_CONTEO = """
INSERT INTO public.conteos (
    id, fecha, objetivo, detectadas, diferencia, estado, origen, dispositivo_id, staging_id
) VALUES (
    %(id)s, %(fecha)s, %(objetivo)s, %(detectadas)s, %(diferencia)s, %(estado)s,
    %(origen)s, %(dispositivo_id)s, %(staging_id)s
)
ON CONFLICT (id) DO NOTHING
RETURNING staging_id
"""


def entero_valido(evento, campo, minimo):
    valor = evento.get(campo)
    if isinstance(valor, str):
        try:
            valor = int(valor, 10)
        except ValueError:
            pass
    if type(valor) is not int or not minimo <= valor <= 2_147_483_647:
        raise ValueError(f"{campo} debe ser un entero mayor o igual que {minimo}.")
    return valor


def transformar(payload):
    try:
        evento = json.loads(payload)
    except (TypeError, ValueError, RecursionError) as error:
        raise ValueError("El mensaje no contiene JSON válido.") from error
    if not isinstance(evento, dict):
        raise ValueError("Se esperaba un objeto JSON por conteo.")

    try:
        identificador = UUID(evento["id"]).hex
    except (KeyError, TypeError, ValueError, AttributeError) as error:
        raise ValueError("El campo id debe contener el UUID del conteo.") from error

    try:
        fecha = datetime.fromisoformat(evento["fecha"].replace("Z", "+00:00"))
        if fecha.tzinfo is None:
            raise ValueError
        fecha = fecha.astimezone(timezone.utc)
    except (KeyError, TypeError, ValueError, AttributeError, OverflowError) as error:
        raise ValueError("La fecha debe venir en formato ISO 8601 con zona horaria.") from error

    objetivo = entero_valido(evento, "objetivo", 1)
    detectadas = entero_valido(evento, "detectadas", 0)
    diferencia = detectadas - objetivo
    if diferencia < 0:
        estado = "INCOMPLETO"
    elif diferencia > 0:
        estado = "EXCEDIDO"
    else:
        estado = "COINCIDENTE"

    origen = evento.get("origen", "real")
    if origen not in ("real", "simulado"):
        raise ValueError("El origen debe ser real o simulado.")
    dispositivo_id = evento.get("dispositivo_id", "smartpill")
    if not isinstance(dispositivo_id, str) or not dispositivo_id.strip() or "\x00" in dispositivo_id:
        raise ValueError("El identificador del dispositivo está vacío o es inválido.")
    try:
        dispositivo_id.encode("utf-8")
    except UnicodeEncodeError as error:
        raise ValueError("El identificador del dispositivo no es texto UTF-8 válido.") from error

    return {
        "id": identificador,
        "fecha": fecha,
        "objetivo": objetivo,
        "detectadas": detectadas,
        "diferencia": diferencia,
        "estado": estado,
        "origen": origen,
        "dispositivo_id": dispositivo_id.strip(),
    }


def cargar_pendientes(staging, postgres, tamano_lote):
    from pymongo import UpdateOne

    with postgres.transaction():
        postgres.execute(ESQUEMA_CONTEOS)

    staging.create_index([("estado_lote", 1), ("recibido_en", 1)])
    filtro = {"estado_lote": "pendiente", "recibido_en": {"$lte": datetime.now(timezone.utc)}}
    totales = {"cargado": 0, "duplicado": 0, "rechazado": 0}
    orden = [("recibido_en", 1), ("_id", 1)]
    while lote := list(staging.find(filtro).sort(orden).limit(tamano_lote)):
        actualizaciones = []
        with postgres.transaction():
            for documento in lote:
                staging_id = documento["_id"]
                try:
                    evento = transformar(documento.get("payload"))
                except ValueError as error:
                    resultado = {"estado_lote": "rechazado", "motivo_rechazo": str(error)}
                else:
                    evento["staging_id"] = staging_id
                    fila = postgres.execute(INSERTAR_CONTEO, evento).fetchone()
                    if fila is None:
                        fila = postgres.execute(
                            "SELECT staging_id FROM public.conteos WHERE id = %s", (evento["id"],),
                        ).fetchone()
                    estado = "cargado" if fila[0] == staging_id else "duplicado"
                    resultado = {"estado_lote": estado, "evento_id": evento["id"]}
                resultado["procesado_en"] = datetime.now(timezone.utc)
                actualizaciones.append(UpdateOne(
                    {"_id": staging_id, "estado_lote": "pendiente"}, {"$set": resultado},
                ))
                totales[resultado["estado_lote"]] += 1

        # Marcar MongoDB después de confirmar el lote en PostgreSQL. La clave
        # de evento permite reintentar si falla la actualización de staging.
        staging.bulk_write(actualizaciones, ordered=False)

    return totales
