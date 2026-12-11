# Andén · Pronóstico de demanda de bicicletas

¿Cuántos viajes se esperan mañana en un sistema de bicicletas compartidas? Andén reconstruye el pronóstico que se podía hacer al cierre de cada día para Capital Bikeshare, en Washington D. C. Permite elegir una fecha, consultar la estimación para el día siguiente y probar una capacidad de servicio. Con una fecha histórica se puede contrastar el plan con los viajes que ocurrieron.

En 275 días de prueba, el modelo redujo el error absoluto medio de 1.138 a 780 viajes diarios frente a repetir la demanda de la semana anterior. El tablero permite buscar también los días en que se equivocó y ver qué habría implicado para la capacidad del servicio.

![Pronóstico para el 10 de agosto de 2012, con historial, intervalo y capacidad planificada](docs/pronostico.png)

## Abrir la aplicación

Desde la raíz del repositorio, iniciá el servidor con Python 3.11 o posterior.

```sh
python -m anden
```

Abrí la dirección que muestra la terminal, habitualmente [127.0.0.1:8762](http://127.0.0.1:8762/). El servidor usa la biblioteca estándar y el CSV incluido. Funciona sin credenciales ni conexión a internet. Para elegir un puerto libre, usá `python -m anden --port 0`. Para cerrar la aplicación, presioná Ctrl+C.

## Recorrido de dos minutos

1. Elegí el **28 de octubre de 2012** como fecha de corte. El modelo estima **5.855 viajes** para el día siguiente. Su intervalo va de **4.818 a 6.892**. La referencia semanal estima **7.058**.
2. Probá una capacidad de **5.000 viajes por día**. Faltan 855 plazas para cubrir la estimación central. En retrospectiva, el registro fue de apenas 22 viajes y quedaron 4.978 plazas sin utilizar. Este caso muestra cuánto puede pesar un día atípico. La unidad de capacidad es un viaje atendible por día. Una misma bicicleta puede atender varios.
3. Revisá la evaluación mensual. En agosto gana la referencia semanal. En octubre, mes del ejemplo, el intervalo cubre 22 de 31 días. Estos dos resultados ayudan a decidir cuánto margen operativo dejar.
4. Probá el último corte, **31 de diciembre de 2012**. El pronóstico para el 1 de enero es de **3.187 viajes**. El archivo termina en diciembre y la aplicación deja pendiente el resultado observado.

## Experimento temporal

El dataset incluye 731 observaciones diarias desde el 1 de enero de 2011 hasta el 31 de diciembre de 2012. El lector valida fechas consecutivas, totales enteros y ausencia de duplicados. Consume únicamente fecha y cantidad de viajes completados. El clima observado durante la jornada y las columnas de usuarios registrados y ocasionales quedan fuera del modelo. Los dos subtotales suman exactamente la variable objetivo. La procedencia, la licencia y la huella del archivo se documentan en [FUENTE.md](data/FUENTE.md).

| Período | Cómo se utiliza |
| --- | --- |
| Enero a diciembre de 2011 | Ajuste inicial con 337 días etiquetados. Los primeros 28 se usan para construir los rezagos. |
| Enero a marzo de 2012 | Pronósticos diarios emitidos antes de incorporar el valor observado. Sus errores alimentan la ventana inicial de calibración. |
| Abril a diciembre de 2012 | Prueba de origen móvil sobre 275 días. Al cierre de cada día se incorpora su observación para los cortes futuros. |

La regresión ridge predice el total diario. Las diez variables capturan los rezagos a uno y siete días, las medias móviles de siete y 28 días, el promedio de los cuatro mismos días de semana anteriores, el indicador de fin de semana y los componentes seno/coseno de los ciclos semanal y anual. El ajuste estandariza las columnas con la media y la desviación del conjunto de entrenamiento. Resuelve por Cholesky la suma de errores cuadrados con penalización L2 de 12 sobre los pesos. El intercepto queda libre. Cada 28 días se reajusta el modelo con una ventana expansiva. Las variables de entrada se actualizan todos los días.

La referencia semanal repite la cantidad de viajes de siete días antes. Para el intervalo central se ordenan los últimos 90 errores absolutos de los pronósticos que ya cuentan con una observación. El radio es el error en la posición `ceil((n + 1) × 0,80)`, contando desde uno. Se suma y resta ese radio al pronóstico y se pone un piso de cero viajes. La fecha del ajuste y la cantidad de errores usados se exponen en cada consulta.

## Resultados reproducibles

| Indicador del período de prueba | Andén | Referencia semanal |
| --- | ---: | ---: |
| Error absoluto medio (MAE, viajes por día) | 780,18 | 1.137,87 |
| Suma del error absoluto sobre el volumen observado (WAPE) | 12,73 % | 18,57 % |

La diferencia de MAE es de 357,69 viajes diarios, una reducción del 31,44 % frente a la referencia semanal. El intervalo cubre **220 de 275** observaciones y tiene un ancho medio de **2.310 viajes**. La cobertura global coincide con la meta del 80 % en esta prueba. Las dependencias temporales, los cambios en la operación y los eventos excepcionales pueden alterar la cobertura en otros períodos. En agosto la referencia semanal obtuvo un MAE de 534 viajes frente a 629 del modelo.

El histórico cuenta viajes completados. Estimar viajes que no se realizaron por falta de bicicletas requeriría otras fuentes. Los totales agregados permiten explorar capacidad diaria del sistema. Distribuir bicicletas por estación exigiría conocer los orígenes, destinos, horarios y existencias.

Este comando regenera las métricas globales y mensuales desde el CSV.

```sh
python -m anden --report
```

## Código y API

```mermaid
flowchart LR
    csv["day.csv · 731 días"] --> lector["Validación de fechas y conteos"]
    lector --> replay["Simulación cronológica"]
    replay --> modelo["Ridge y rezagos"]
    modelo --> replay
    replay --> resultados["Pronósticos por corte y evaluación"]
    resultados --> api["API HTTP local"]
    api --> tablero["Tablero y plan de capacidad"]
```

| Componente | Responsabilidad |
| --- | --- |
| `anden/model.py` | Construcción de variables, estandarización y ajuste ridge. |
| `anden/replay.py` | Lectura validada, reproducción cronológica, evaluación y escenario de capacidad. |
| `anden/server.py` | API HTTP local y archivos estáticos permitidos. |
| `web/` | Interfaz de consulta y visualización sin dependencias externas. |
| `tests/test_backend.py` | Casos de datos, modelo, evaluación temporal y contrato HTTP. |

El proceso reconstruye el experimento al iniciar. Cada consulta reutiliza los resultados en memoria, así que mover la fecha o ajustar la capacidad conserva el mismo modelo y los mismos datos.

| Ruta GET | Respuesta |
| --- | --- |
| `/api/health` | Estado del servicio. |
| `/api/evaluation` | Fechas, referencia, métricas globales y mensuales, fuente y rango de cortes. WAPE y cobertura se expresan entre 0 y 1 para este dataset. |
| `/api/forecast?cutoff=2012-10-28&capacity=5000` | Pronóstico, intervalo, referencia, historial anterior, observación posterior y escenario. |

Los dos parámetros de pronóstico son opcionales. El corte predeterminado es la última fecha del CSV. La capacidad predeterminada es la estimación puntual y el rango aceptado va de 0 a 100.000 viajes diarios. `gap_to_point` expresa capacidad menos estimación puntual. `shortage` y `unused` comparan la capacidad con los viajes observados y se devuelven como `null` mientras falte la observación. Una consulta inválida recibe HTTP 400 y un mensaje JSON.

## Pruebas

```sh
python -m unittest discover -s tests -v
```

La suite vuelve a entrenar con un archivo truncado justo antes de un reajuste y comprueba que la estimación, el intervalo y la referencia coincidan con la reproducción completa para ese corte. También valida los rezagos, el cálculo de métricas, el día futuro sin etiqueta, la capacidad cero, los errores de entrada y las respuestas de un servidor HTTP en un puerto efímero.

Las pruebas de navegador usan Node.js 20 o posterior y Playwright. Ejecutá los siguientes comandos desde la misma raíz.

```sh
npm ci
npx playwright install chromium
npm test
```

Cada prueba inicia el servidor en un puerto libre. En escritorio recorre dos capacidades para la misma fecha y compara los resultados con el registro de viajes. En móvil comprueba los límites del historial y el comportamiento ante una capacidad negativa. El flujo de GitHub Actions ejecuta la suite de Python en 3.11 y 3.12 y las pruebas de navegador en Linux. [Configuración de CI](.github/workflows/pruebas.yml)
