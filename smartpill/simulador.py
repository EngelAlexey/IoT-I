from collections.abc import Iterator
from datetime import datetime, time, timedelta, timezone
from random import Random
from uuid import UUID


ZONA_COSTA_RICA = timezone(timedelta(hours=-6))
OBJETIVOS = (10, 15, 20, 30, 45, 60)
CASOS = ("coincidente", "incompleto", "excedido", "ausente", "sucio")


def _generar_conteo(azar: Random, fecha: datetime, caso: str) -> dict[str, object]:
    objetivo = azar.choices(OBJETIVOS, weights=(5, 10, 15, 45, 10, 15))[0]
    diferencia = 0
    estado = "COINCIDENTE"
    if caso == "incompleto":
        diferencia = -azar.randint(1, 4)
        estado = "INCOMPLETO"
    elif caso == "excedido":
        diferencia = azar.randint(1, 3)
        estado = "EXCEDIDO"

    evento: dict[str, object] = {
        "id": UUID(int=azar.getrandbits(128), version=4).hex,
        "fecha": fecha.isoformat(timespec="seconds"),
        "objetivo": objetivo,
        "detectadas": objetivo + diferencia,
        "diferencia": diferencia,
        "estado": estado,
        "origen": "simulado",
        "dispositivo_id": "smartpill-simulador",
        "imagen_s3": None,
    }
    if caso == "ausente":
        del evento["detectadas"]
    elif caso == "sucio":
        campo, valor = azar.choice((
            ("detectadas", "sin lectura"),
            ("objetivo", -1),
            ("fecha", "sin fecha"),
        ))
        evento[campo] = valor
    return evento


def generar_eventos(
    dias: int,
    conteos_por_dia: int,
    semilla: int | None = None,
    fin: datetime | None = None,
    *,
    duplicados: bool = True,
) -> Iterator[dict[str, object]]:
    """Emite conteos de los días completos anteriores a `fin` en Costa Rica."""
    if dias < 1 or conteos_por_dia < 1:
        raise ValueError("Los días y los conteos por día deben ser positivos.")
    if fin is None:
        fin = datetime.now(timezone.utc)
    if fin.utcoffset() is None:
        raise ValueError("La fecha final debe incluir zona horaria.")

    inicio = fin.astimezone(ZONA_COSTA_RICA).date() - timedelta(days=dias)
    # Incluir la ventana en la semilla conserva los ID al repetir la misma demo.
    clave = None if semilla is None else f"{semilla}:{inicio}:{dias}:{conteos_por_dia}"
    azar = Random(clave)
    indice = 0
    for desplazamiento in range(dias):
        dia = inicio + timedelta(days=desplazamiento)
        turno = datetime.combine(dia, time(8), tzinfo=ZONA_COSTA_RICA)
        factor = azar.uniform(0.8, 1.2)
        if dia.weekday() >= 5:
            factor *= 0.6
        cantidad = max(1, round(conteos_por_dia * factor))
        segundos_turno = sorted(azar.randrange(8 * 3600) for _ in range(cantidad))

        for segundos in segundos_turno:
            fecha = (turno + timedelta(seconds=segundos)).astimezone(timezone.utc)
            # Las primeras lecturas incluyen todos los casos para la demostración.
            if indice < len(CASOS):
                caso = CASOS[indice]
            else:
                caso = azar.choices(CASOS, weights=(80, 8, 8, 2, 2))[0]
            evento = _generar_conteo(azar, fecha, caso)
            if duplicados and indice == 0:
                yield evento.copy()
            yield evento
            indice += 1
