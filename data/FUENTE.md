# Datos de Capital Bikeshare

Hadi Fanaee-T publicó *Bike Sharing* en 2013 en el UCI Machine Learning Repository. El conjunto recoge alquileres de Capital Bikeshare en el área de Washington D. C. durante 2011 y 2012. Se distribuye bajo licencia Creative Commons Atribución 4.0 Internacional. [Ficha de UCI y cita del autor](https://doi.org/10.24432/C5W894) · [Licencia CC BY 4.0](https://creativecommons.org/licenses/by/4.0/)

Andén incluye una copia íntegra de `day.csv`, extraída del archivo oficial. Los pronósticos y las métricas se calculan en la aplicación. [Descargar el ZIP original](https://archive.ics.uci.edu/static/public/275/bike+sharing+dataset.zip)

## Cobertura e integridad

| Comprobación de la copia local | Resultado |
| --- | --- |
| Primera y última fecha, inclusive | 2011-01-01 a 2012-12-31 |
| Frecuencia | 731 días consecutivos y únicos |
| Dimensiones | 731 filas de datos × 16 columnas |
| Alquileres observados en todo el período | 3.292.679 |
| Tamaño del CSV original | 57.569 bytes |
| SHA-256 | `a6bcf826782d3c0fbfdcbeead17cd0884185a0dafe8ff10cd48a874ee7ba18be` |

Para verificar los bytes desde el directorio `anden`:

```shell
python -c "from pathlib import Path; import hashlib; print(hashlib.sha256(Path('data/day.csv').read_bytes()).hexdigest())"
```

## Diccionario breve

| Columnas | Significado |
| --- | --- |
| `instant`, `dteday` | Número de registro y fecha local. |
| `season`, `yr`, `mnth` | Estación, año codificado y mes. |
| `holiday`, `weekday`, `workingday` | Feriado, día de la semana y jornada laboral según el calendario de la fuente. |
| `weathersit`, `temp`, `atemp`, `hum`, `windspeed` | Condición meteorológica, temperatura, sensación térmica, humedad y viento observados. Las cuatro últimas magnitudes están normalizadas. |
| `casual`, `registered` | Alquileres del día correspondientes a usuarios ocasionales y registrados. |
| `cnt` | Alquileres totales del día en la red. En cada fila se verifica `cnt = casual + registered`. |

## Interpretación

La observación diaria agrupa todas las estaciones. Un mismo vehículo puede registrar varios alquileres en un día. Para determinar cuántas bicicletas hacen falta por estación se necesitarían inventarios, duración de viajes, franjas horarias y disponibilidad. Quienes quisieron viajar y encontraron una estación vacía pueden quedar fuera del conteo. El histórico cubre una sola red y dos años de operación; trasladar sus resultados a otra ciudad o a la actualidad requeriría validación con datos del nuevo contexto.
