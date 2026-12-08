# Reporte SmartPill

1. Después de cargar el lote en PostgreSQL, abre [SmartPill.pbip](SmartPill.pbip) en Power BI Desktop. Mantén el archivo junto a las carpetas `SmartPill.Report` y `SmartPill.SemanticModel`.
2. Selecciona **Inicio → Actualizar**. Si Power BI solicita credenciales, elige **Base de datos** y usa el usuario y la contraseña de PostgreSQL del entorno local. El origen de la demostración es `127.0.0.1:5432`, base `smartpill`, tabla `public.conteos`.
3. El filtro **Origen de los conteos** abre en `real`, que muestra el historial y los nuevos conteos enviados desde la Raspberry Pi. Selecciona `simulado` para mostrar los registros del simulador. Después de cada carga por lotes, pulsa **Actualizar** para importar sus filas.

El informe usa un registro válido por `id`. Las tarjetas muestran el total entero de pastillas objetivo y detectadas para el origen seleccionado. También muestran la proporción de conteos coincidentes y el desglose por estado. La línea de proyección extiende por siete días el promedio diario de los últimos 14 días del período observado, o del historial disponible si es más corto. Un día del período sin conteos válidos aporta cero a ese promedio. El horizonte y el historial se ajustan a los filtros del informe.

Puedes entregar el proyecto editable o guardarlo como `.pbix` desde **Archivo → Guardar como** después de actualizarlo.

[Proyectos de Power BI Desktop](https://learn.microsoft.com/es-es/power-bi/developer/projects/projects-overview) · [Conector PostgreSQL](https://learn.microsoft.com/es-es/power-query/connectors/postgresql)
