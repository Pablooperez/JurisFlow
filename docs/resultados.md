# JurisFlow · Resultados

Ejecución `20261207-174756-e8395340` · fecha de emisión 2026-12-07 · último trimestre publicado 2026T2 (informe del 2026-10-06, fecha usada como aproximación de la publicación).

## Qué se puede prever hoy

| h   | trimestre   | estado                           |   dias_hasta_cierre |
|:----|:------------|:---------------------------------|--------------------:|
| h1  | 2026T3      | terminado sin publicar (nowcast) |                 -68 |
| h2  | 2026T4      | en curso                         |                  24 |
| h3  | 2027T1      | futuro                           |                 114 |
| h4  | 2027T2      | futuro                           |                 205 |

Un trimestre ya terminado pero no publicado se estima (nowcast); solo los trimestres futuros son anticipación real.

## Datos

Fichas provinciales trimestrales del CGPJ (2013T1–2026T2) y EPA del INE (tabla 65349). «Civil» es **Civil sin Mercantil** (el TOTAL civil del CGPJ incluye Mercantil; verificado en docs/verificacion/). 2019T2 no se recuperó con el procedimiento utilizado: no existe ficha trimestral, pero sí la anual de 2019, de la que el extractor v2 puede derivarlo.

| provincia   | area        |   trimestres_rejilla |   trimestres_con_dato | huecos   | derivados_de_anual   | primer   | ultimo   |   ajuste_abs_medio_% |   saltos_apertura |   epa_cobertura_% |
|:------------|:------------|---------------------:|----------------------:|:---------|:---------------------|:---------|:---------|---------------------:|------------------:|------------------:|
| Alicante    | civil       |                   54 |                    53 | 2019T2   | ninguno              | 2013T1   | 2026T2   |                 0.54 |                 9 |            100.00 |
| Alicante    | contencioso |                   54 |                    53 | 2019T2   | ninguno              | 2013T1   | 2026T2   |                 2.48 |                 0 |            100.00 |
| Alicante    | mercantil   |                   54 |                    53 | 2019T2   | ninguno              | 2013T1   | 2026T2   |                 0.95 |                13 |            100.00 |
| Alicante    | social      |                   54 |                    53 | 2019T2   | ninguno              | 2013T1   | 2026T2   |                 0.95 |                 0 |            100.00 |
| Castellón   | civil       |                   54 |                    53 | 2019T2   | ninguno              | 2013T1   | 2026T2   |                 0.85 |                10 |            100.00 |
| Castellón   | contencioso |                   54 |                    53 | 2019T2   | ninguno              | 2013T1   | 2026T2   |                 1.26 |                 1 |            100.00 |
| Castellón   | mercantil   |                   54 |                    53 | 2019T2   | ninguno              | 2013T1   | 2026T2   |                 0.49 |                12 |            100.00 |
| Castellón   | social      |                   54 |                    53 | 2019T2   | ninguno              | 2013T1   | 2026T2   |                 2.25 |                 0 |            100.00 |
| Valencia    | civil       |                   54 |                    53 | 2019T2   | ninguno              | 2013T1   | 2026T2   |                 0.49 |                11 |            100.00 |
| Valencia    | contencioso |                   54 |                    53 | 2019T2   | ninguno              | 2013T1   | 2026T2   |                 1.36 |                 1 |            100.00 |
| Valencia    | mercantil   |                   54 |                    53 | 2019T2   | ninguno              | 2013T1   | 2026T2   |                 1.42 |                13 |            100.00 |
| Valencia    | social      |                   54 |                    53 | 2019T2   | ninguno              | 2013T1   | 2026T2   |                 1.91 |                 0 |            100.00 |

## Diseño de la evaluación

Entrenamiento hasta 2022T4; validación 2023T1–2024T4; diagnóstico 2025T1–2026T2 (ya inspeccionado en v1). Origen expansivo y disponibilidad simulada: en cada origen solo se usan datos y etiquetas ya publicados en la fecha de su informe. La selección usa solo la validación con un criterio fijado antes: menor WAPE por objetivo (variable × horizonte); empate (< 0,1 pp) → menor MAE medio por serie. **El periodo de diagnóstico ya se inspeccionó en la versión 1: no es una prueba ciega.** La primera evaluación ciega será 2026T3 cuando se publique (`scripts/evaluar_ciego.py`).

## Flujos: ingresados y resueltos (WAPE %, menor es mejor)

### Validación 2023–2024

| modelo                 |   ('ingresados', 1) |   ('ingresados', 2) |   ('ingresados', 3) |   ('ingresados', 4) |   ('resueltos', 1) |   ('resueltos', 2) |   ('resueltos', 3) |   ('resueltos', 4) |
|:-----------------------|--------------------:|--------------------:|--------------------:|--------------------:|-------------------:|-------------------:|-------------------:|-------------------:|
| HGB (judicial + EPA)   |                11.7 |                 9.6 |                 9.4 |                 8.3 |               14.1 |               12   |               11.8 |                6.8 |
| HGB (judicial)         |                11.6 |                 9.8 |                 9.7 |                10.2 |               11   |               11.3 |                9.9 |                7.2 |
| Media Ridge + SARIMA   |                 9.6 |                 9.2 |                11.3 |                11.1 |                7.8 |                8.3 |                8.9 |                8.1 |
| Persistencia           |                15.1 |                13.6 |                15.8 |                12.1 |               16.2 |               14.1 |               18.6 |               10.4 |
| Ridge (judicial + EPA) |                10.4 |                 9.2 |                 9.4 |                 7.7 |               11   |               10.9 |               12   |                8.9 |
| Ridge (judicial)       |                10   |                 9.5 |                10.1 |                 9.7 |                8.9 |                9   |                9.6 |                7.3 |
| SARIMA                 |                 9.9 |                 9.7 |                13   |                13.6 |                8.1 |                9.1 |               10.6 |               12.1 |
| Seasonal Naive         |                12.1 |                12.1 |                12.1 |                12.1 |               10.4 |               10.4 |               10.4 |               10.4 |

### Diagnóstico 2025–2026

| modelo                 |   ('ingresados', 1) |   ('ingresados', 2) |   ('ingresados', 3) |   ('ingresados', 4) |   ('resueltos', 1) |   ('resueltos', 2) |   ('resueltos', 3) |   ('resueltos', 4) |
|:-----------------------|--------------------:|--------------------:|--------------------:|--------------------:|-------------------:|-------------------:|-------------------:|-------------------:|
| HGB (judicial + EPA)   |                24.3 |                30.1 |                31.6 |                36.4 |                9.4 |               14.7 |               13.5 |               14.7 |
| HGB (judicial)         |                24.3 |                27.1 |                27.5 |                29.4 |                9.4 |               11.7 |               11.8 |               12.9 |
| Media Ridge + SARIMA   |                18.3 |                20   |                24.5 |                27   |                7.2 |                9   |               10   |               10.2 |
| Persistencia           |                24   |                30.2 |                28.6 |                23.3 |               14.8 |               19.2 |               17.1 |               10.9 |
| Ridge (judicial + EPA) |                20.6 |                23.5 |                29.1 |                35.3 |               10.6 |               14.3 |               15.5 |               20.6 |
| Ridge (judicial)       |                18.4 |                20.7 |                25.5 |                29.3 |                8.5 |               10.1 |               12.4 |               13.9 |
| SARIMA                 |                19.7 |                20.2 |                23.8 |                25.3 |                7.2 |                9.2 |               10   |               11.3 |
| Seasonal Naive         |                23.3 |                23.3 |                23.3 |                23.3 |               10.9 |               10.9 |               10.9 |               10.9 |

### Modelo elegido por objetivo (solo validación)

| var        |   h | modelo                 |   WAPE_val_% |   n_val | segundo                |   WAPE_segundo_% |
|:-----------|----:|:-----------------------|-------------:|--------:|:-----------------------|-----------------:|
| ingresados |   1 | Media Ridge + SARIMA   |         9.65 |      96 | SARIMA                 |             9.93 |
| ingresados |   2 | Media Ridge + SARIMA   |         9.17 |      96 | Ridge (judicial + EPA) |             9.18 |
| ingresados |   3 | HGB (judicial + EPA)   |         9.42 |      96 | Ridge (judicial + EPA) |             9.44 |
| ingresados |   4 | Ridge (judicial + EPA) |         7.75 |      96 | HGB (judicial + EPA)   |             8.25 |
| resueltos  |   1 | Media Ridge + SARIMA   |         7.76 |      96 | SARIMA                 |             8.14 |
| resueltos  |   2 | Media Ridge + SARIMA   |         8.30 |      96 | Ridge (judicial)       |             8.95 |
| resueltos  |   3 | Media Ridge + SARIMA   |         8.95 |      96 | Ridge (judicial)       |             9.60 |
| resueltos  |   4 | HGB (judicial + EPA)   |         6.77 |      96 | HGB (judicial)         |             7.23 |

### Fiabilidad en el diagnóstico (informativa, no se usa para elegir)

| var        |   h | modelo                 |   WAPE_diag |   WAPE_diag_referencia | supera_referencia   |
|:-----------|----:|:-----------------------|------------:|-----------------------:|:--------------------|
| ingresados |   1 | Media Ridge + SARIMA   |        18.3 |                   23.3 | True                |
| ingresados |   2 | Media Ridge + SARIMA   |        20.0 |                   23.3 | True                |
| ingresados |   3 | HGB (judicial + EPA)   |        31.6 |                   23.3 | False               |
| ingresados |   4 | Ridge (judicial + EPA) |        35.3 |                   23.3 | False               |
| resueltos  |   1 | Media Ridge + SARIMA   |         7.2 |                   10.9 | True                |
| resueltos  |   2 | Media Ridge + SARIMA   |         9.0 |                   10.9 | True                |
| resueltos  |   3 | Media Ridge + SARIMA   |        10.0 |                   10.9 | True                |
| resueltos  |   4 | HGB (judicial + EPA)   |        14.7 |                   10.9 | False               |

Donde el modelo elegido no supera a la referencia en el diagnóstico, la app lo marca como de baja fiabilidad y muestra la referencia. A +3 y +4 trimestres, los modelos con EPA elegidos en validación empeoran tras la reforma de 2025.

## Ablación: ¿aportan la economía (EPA) y la reforma?

Cada fila cambia un solo bloque de información, con los mismos periodos, parámetros y claves. «mejora_en» = celdas (área × variable × horizonte) en las que la alternativa reduce el WAPE.

### Validación

| base             | alternativa                           |   celdas |   mejora_en |   mejora_media_pp |
|:-----------------|:--------------------------------------|---------:|------------:|------------------:|
| HGB (judicial)   | HGB (judicial + EPA retardos 1,2,4)   |       32 |          15 |             -0.39 |
| HGB (judicial)   | HGB (judicial + EPA)                  |       32 |          16 |             -0.00 |
| Ridge (judicial) | Ridge (judicial + EPA retardos 1,2,4) |       32 |           9 |             -0.19 |
| Ridge (judicial) | Ridge (judicial + EPA)                |       32 |          14 |             -0.18 |
| Ridge (judicial) | Ridge (judicial + reforma)            |       32 |           4 |              0.00 |

### Diagnóstico

| base             | alternativa                           |   celdas |   mejora_en |   mejora_media_pp |
|:-----------------|:--------------------------------------|---------:|------------:|------------------:|
| HGB (judicial)   | HGB (judicial + EPA retardos 1,2,4)   |       64 |          35 |              0.23 |
| HGB (judicial)   | HGB (judicial + EPA)                  |       64 |          23 |             -0.90 |
| Ridge (judicial) | Ridge (judicial + EPA retardos 1,2,4) |       64 |          28 |             -0.14 |
| Ridge (judicial) | Ridge (judicial + EPA)                |       64 |          26 |             -0.93 |
| Ridge (judicial) | Ridge (judicial + reforma)            |       64 |           8 |             -0.27 |

Social (validación), mejora media en puntos de WAPE al añadir cada bloque:

| alternativa                           |   ingresados |   resueltos |
|:--------------------------------------|-------------:|------------:|
| HGB (judicial + EPA retardos 1,2,4)   |         0.63 |       -1.3  |
| HGB (judicial + EPA)                  |         1.75 |       -0.44 |
| Ridge (judicial + EPA retardos 1,2,4) |        -0.24 |        0.07 |
| Ridge (judicial + EPA)                |         1.84 |       -1.34 |
| Ridge (judicial + reforma)            |         0    |        0    |

Ridge + EPA frente a Ridge en el diagnóstico, antes y después de la entrada en vigor de la reforma (2025T2): {'antes de la reforma': 0.9, 'tras la reforma': -2.76}.

La variable de reforma solo puede aprenderse cuando hay datos posteriores a 2025T2 en entrenamiento, por lo que no cambia nada en validación. Una mejora predictiva no prueba que el paro cause litigios.

## Pendencia (stock)

Ajuste del balance elegido en validación: Balance (ajuste cero). Todas las alternativas se evalúan sobre la misma intersección de claves; el diagnóstico incluye 72 filas a +1T.

### WAPE %

| metodo                          |   ('diagnostico', 1) |   ('diagnostico', 2) |   ('diagnostico', 3) |   ('diagnostico', 4) |   ('validacion', 1) |   ('validacion', 2) |   ('validacion', 3) |   ('validacion', 4) |
|:--------------------------------|---------------------:|---------------------:|---------------------:|---------------------:|--------------------:|--------------------:|--------------------:|--------------------:|
| Balance (ajuste cero)           |                 4.81 |                 7.96 |                12.43 |                18.46 |                3.27 |                4.87 |                6.49 |                7.81 |
| Balance (ajuste estacional)     |                 4.83 |                 7.98 |                12.31 |                18.39 |                3.4  |                5.22 |                6.96 |                8.48 |
| Balance (ajuste mediana)        |                 4.83 |                 7.97 |                12.3  |                18.37 |                3.38 |                5.14 |                6.94 |                8.45 |
| Combinación balance + directo   |                 4.81 |                 7.96 |                12.43 |                18.46 |                3.27 |                4.87 |                6.49 |                7.81 |
| Directo (Ridge sobre el cambio) |                 4.78 |                 8.96 |                10.61 |                12.5  |                3.78 |                6.96 |               11.59 |               15.82 |
| Estacionalidad del cambio neto  |                 6.87 |                11.96 |                15.44 |                17.76 |                3.42 |                4.92 |                5.26 |                6.91 |
| Persistencia del stock          |                 4.11 |                 7.33 |                 9.89 |                12.07 |                4.96 |                9.75 |               14.29 |               18.5  |

### Método elegido por horizonte (validación)

|   h | metodo                         |   WAPE_val_% |
|----:|:-------------------------------|-------------:|
|   1 | Balance (ajuste cero)          |         3.27 |
|   2 | Balance (ajuste cero)          |         4.87 |
|   3 | Estacionalidad del cambio neto |         5.26 |
|   4 | Estacionalidad del cambio neto |         6.91 |

### Acierto de dirección del cambio en el diagnóstico (%)

| metodo                          |   1 |   2 |   3 |   4 |
|:--------------------------------|----:|----:|----:|----:|
| Balance (ajuste cero)           |  57 |  61 |  74 |  74 |
| Balance (ajuste estacional)     |  58 |  61 |  72 |  76 |
| Balance (ajuste mediana)        |  57 |  62 |  72 |  76 |
| Combinación balance + directo   |  57 |  61 |  74 |  74 |
| Directo (Ridge sobre el cambio) |  47 |  57 |  69 |  74 |
| Estacionalidad del cambio neto  |  57 |  64 |  75 |  78 |

La persistencia no predice ningún cambio, así que no tiene acierto de dirección (NaN).

## Radar

Episodio real de demanda = ingresos acumulados fuera de ±5 % frente a los mismos trimestres del año anterior. Enfoque elegido en validación: **Continua (umbral ajustado)**; umbral de decisión por h: {1: 0.03, 2: 0.04, 3: 0.02, 4: 0.02}.

### Macro-F1 medio por enfoque

| split       |   Continua (umbral ajustado) |   Continua (umbral fijo 5 %) |   Continua + Incierto |   Directa (logística) |
|:------------|-----------------------------:|-----------------------------:|----------------------:|----------------------:|
| diagnostico |                        0.426 |                        0.442 |                 0.188 |                 0.259 |
| validacion  |                        0.448 |                        0.403 |                 0.152 |                 0.299 |

### Precisión y recall del enfoque elegido

|                    |   ('precision', 'Aumento') |   ('precision', 'Descenso') |   ('recall', 'Aumento') |   ('recall', 'Descenso') |
|:-------------------|---------------------------:|----------------------------:|------------------------:|-------------------------:|
| ('diagnostico', 1) |                       0.59 |                        0.61 |                    0.74 |                     0.56 |
| ('diagnostico', 2) |                       0.56 |                        0.6  |                    0.65 |                     0.43 |
| ('diagnostico', 3) |                       0.43 |                        0.58 |                    0.81 |                     0.29 |
| ('diagnostico', 4) |                       0.42 |                        0.33 |                    0.78 |                     0.1  |
| ('validacion', 1)  |                       0.85 |                        0.5  |                    0.88 |                     0.57 |
| ('validacion', 2)  |                       0.95 |                        0.5  |                    0.79 |                     0.46 |
| ('validacion', 3)  |                       0.9  |                        0.25 |                    0.8  |                     0.3  |
| ('validacion', 4)  |                       0.85 |                        0.12 |                    0.69 |                     0.12 |

### Abstenciones con la categoría «Incierto»

|                    |   abstenciones |   n |
|:-------------------|---------------:|----:|
| ('diagnostico', 1) |             61 |  72 |
| ('diagnostico', 2) |             47 |  72 |
| ('diagnostico', 3) |             47 |  72 |
| ('diagnostico', 4) |             54 |  72 |
| ('validacion', 1)  |             77 |  96 |
| ('validacion', 2)  |             47 |  84 |
| ('validacion', 3)  |             58 |  72 |
| ('validacion', 4)  |             56 |  60 |

### Señales de pendencia (±2 %)

| senal                    |   episodios_reales |   avisos |   aciertos |   precision |   recall |   F1 |   abstenciones |   n | split       |   h |
|:-------------------------|-------------------:|---------:|-----------:|------------:|---------:|-----:|---------------:|----:|:------------|----:|
| Aumento de presión       |                 23 |       39 |         15 |        0.38 |     0.65 | 0.48 |              0 |  72 | diagnostico |   1 |
| Margen para recuperación |                 24 |       15 |          8 |        0.53 |     0.33 | 0.41 |              0 |  72 | diagnostico |   1 |
| Aumento de presión       |                 29 |       49 |         25 |        0.51 |     0.86 | 0.64 |              0 |  72 | diagnostico |   2 |
| Margen para recuperación |                 24 |       16 |          9 |        0.56 |     0.38 | 0.45 |              0 |  72 | diagnostico |   2 |
| Aumento de presión       |                 36 |       57 |         33 |        0.58 |     0.92 | 0.71 |              0 |  72 | diagnostico |   3 |
| Margen para recuperación |                 24 |       15 |         11 |        0.73 |     0.46 | 0.56 |              0 |  72 | diagnostico |   3 |
| Aumento de presión       |                 44 |       56 |         40 |        0.71 |     0.91 | 0.80 |              0 |  72 | diagnostico |   4 |
| Margen para recuperación |                 23 |       13 |         10 |        0.77 |     0.43 | 0.56 |              0 |  72 | diagnostico |   4 |
| Aumento de presión       |                 66 |       53 |         42 |        0.79 |     0.64 | 0.71 |              0 |  96 | validacion  |   1 |
| Margen para recuperación |                 12 |       19 |          7 |        0.37 |     0.58 | 0.45 |              0 |  96 | validacion  |   1 |
| Aumento de presión       |                 67 |       58 |         53 |        0.91 |     0.79 | 0.85 |              0 |  84 | validacion  |   2 |
| Margen para recuperación |                 11 |       15 |          7 |        0.47 |     0.64 | 0.54 |              0 |  84 | validacion  |   2 |
| Aumento de presión       |                 59 |       60 |         49 |        0.82 |     0.83 | 0.82 |              0 |  72 | validacion  |   3 |
| Margen para recuperación |                 13 |        9 |          2 |        0.22 |     0.15 | 0.18 |              0 |  72 | validacion  |   3 |
| Aumento de presión       |                 47 |       54 |         41 |        0.76 |     0.87 | 0.81 |              0 |  60 | validacion  |   4 |
| Margen para recuperación |                  9 |        4 |          0 |        0.00 |     0.00 | 0.00 |              0 |  60 | validacion  |   4 |

Las matrices de confusión completas están en models/radar_confusion.csv.

## Meses equivalentes de pendencia (ETA) · MAE en meses

| metodo                                   |   ('diagnostico', 1) |   ('diagnostico', 2) |   ('diagnostico', 3) |   ('diagnostico', 4) |   ('validacion', 1) |   ('validacion', 2) |   ('validacion', 3) |   ('validacion', 4) |
|:-----------------------------------------|---------------------:|---------------------:|---------------------:|---------------------:|--------------------:|--------------------:|--------------------:|--------------------:|
| ETA del mismo trimestre del año anterior |                 1.79 |                 1.79 |                 1.79 |                 1.79 |                3.33 |                2.93 |                2.98 |                3.1  |
| Modelo (stock y resoluciones previstos)  |                 1.67 |                 2    |                 2.24 |                 2.54 |                2.66 |                2.24 |                2.42 |                3.02 |
| Persistencia del ETA                     |                 2.4  |                 3    |                 3.03 |                 1.79 |                3.73 |                2.95 |                3.34 |                3.1  |

## Incertidumbre

Rangos del 80 % calibrados en validación por variable × horizonte × área (contraídos hacia el global si hay pocas muestras). El stock y el ETA usan trayectorias conjuntas de errores emparejados (no se suman extremos marginales).

### Flujos: cobertura en el diagnóstico

| var        |   h |   n |   cobertura_80_% |   anchura_media_% |
|:-----------|----:|----:|-----------------:|------------------:|
| ingresados |   1 |  72 |             70.8 |              45.7 |
| ingresados |   2 |  72 |             59.7 |              48.8 |
| ingresados |   3 |  72 |             47.2 |              55.8 |
| ingresados |   4 |  72 |             41.7 |              50.5 |
| resueltos  |   1 |  72 |             88.9 |              50.3 |
| resueltos  |   2 |  72 |             87.5 |              54.9 |
| resueltos  |   3 |  72 |             83.3 |              53.5 |
| resueltos  |   4 |  72 |             70.8 |              48.1 |

### Pendencia: cobertura en el diagnóstico

|   h |    n |   cobertura_80_% |   anchura_media_rel_pct |
|----:|-----:|-----------------:|------------------------:|
| 1.0 | 72.0 |             76.4 |                    20.6 |
| 2.0 | 60.0 |             63.3 |                    22.8 |
| 3.0 | 48.0 |             35.4 |                    25.0 |
| 4.0 | 36.0 |             27.8 |                    28.0 |

El 80 % es un objetivo nominal, no una garantía para cada caso.

## Reproducibilidad

SARIMA: 408 ajustes (serie × origen); en 83 se descartó al menos un orden por no converger; recurso explícito a Seasonal Naive: 0. Entorno: {'python': '3.13.18', 'sistema': 'Linux-6.18.44-fc-v1300-x86_64-with-glibc2.39', 'pandas': '3.0.5', 'numpy': '2.5.3', 'scikit-learn': '1.9.1', 'statsmodels': '0.15.0', 'streamlit': '1.68.0'}. Hash de entradas: `e8395340dc956800…`. Duración: 115.8 s.

## Límites

- Planificación agregada: no predice expedientes, sentencias ni plazos individuales; no evalúa personas.
- La reforma de 2025 rompe las series; ningún modelo entrenado con el pasado la anticipa.
- Fechas de publicación del CGPJ aproximadas por la fecha del informe; la EPA, por cierre + 30 días.
- La utilidad práctica no está validada con usuarios profesionales (ver docs/protocolo_pruebas_usuarios.md).