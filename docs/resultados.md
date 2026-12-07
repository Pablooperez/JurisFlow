# JurisFlow · Resultados

Ejecución `20261207-194247-e8395340` · fecha de emisión 2026-12-07 · último trimestre publicado 2026T2 (informe del 2026-10-06, fecha usada como aproximación de la publicación).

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

| modelo                               |   ('ingresados', 1) |   ('ingresados', 2) |   ('ingresados', 3) |   ('ingresados', 4) |   ('resueltos', 1) |   ('resueltos', 2) |   ('resueltos', 3) |   ('resueltos', 4) |
|:-------------------------------------|--------------------:|--------------------:|--------------------:|--------------------:|-------------------:|-------------------:|-------------------:|-------------------:|
| CatBoost (judicial + nacional + EPA) |                11.2 |                10.5 |                 9.8 |                 9.7 |                8.2 |               11.7 |               11.1 |                7.2 |
| CatBoost (judicial + nacional)       |                10.8 |                 9.3 |                 9.5 |                 9.3 |                7.9 |               10.6 |                9.6 |                7.2 |
| ETS (Holt-Winters amortiguado)       |                 9.4 |                10.1 |                11.7 |                12.6 |                9.1 |               10.1 |               11.2 |               12   |
| Ensamblado ponderado                 |                 9.4 |                 9.3 |                10.6 |                12   |                8   |                9.2 |               10.4 |               11.5 |
| HGB (judicial + EPA)                 |                11.7 |                 9.6 |                 9.4 |                 8.3 |               14.1 |               12   |               11.8 |                6.8 |
| HGB (judicial)                       |                11.6 |                 9.8 |                 9.7 |                10.2 |               11   |               11.3 |                9.9 |                7.2 |
| Media Ridge + SARIMA                 |                 9.6 |                 9.2 |                11.3 |                11.1 |                7.8 |                8.3 |                8.9 |                8.1 |
| Persistencia                         |                15.1 |                13.6 |                15.8 |                12.1 |               16.2 |               14.1 |               18.6 |               10.4 |
| Ridge (judicial + EPA)               |                10.4 |                 9.2 |                 9.4 |                 7.7 |               11   |               10.9 |               12   |                8.9 |
| Ridge (judicial + nacional)          |                10.3 |                 9.9 |                10.4 |                 9.4 |                8.9 |                8.9 |               10.5 |                7.2 |
| Ridge (judicial)                     |                10   |                 9.5 |                10.1 |                 9.7 |                8.9 |                9   |                9.6 |                7.3 |
| SARIMA                               |                 9.9 |                 9.7 |                13   |                13.6 |                8.1 |                9.1 |               10.6 |               12.1 |
| Seasonal Naive                       |                12.1 |                12.1 |                12.1 |                12.1 |               10.4 |               10.4 |               10.4 |               10.4 |

### Diagnóstico 2025–2026

| modelo                               |   ('ingresados', 1) |   ('ingresados', 2) |   ('ingresados', 3) |   ('ingresados', 4) |   ('resueltos', 1) |   ('resueltos', 2) |   ('resueltos', 3) |   ('resueltos', 4) |
|:-------------------------------------|--------------------:|--------------------:|--------------------:|--------------------:|-------------------:|-------------------:|-------------------:|-------------------:|
| CatBoost (judicial + nacional + EPA) |                24   |                26.5 |                28.6 |                34.3 |                9.5 |               10.3 |               13.8 |               14.2 |
| CatBoost (judicial + nacional)       |                22.6 |                23.9 |                26.6 |                27.3 |                8.6 |                9.3 |               10.8 |               13   |
| ETS (Holt-Winters amortiguado)       |                19.3 |                22.4 |                26.2 |                28.7 |                9.9 |               11.1 |               11.4 |               11.4 |
| Ensamblado ponderado                 |                19.1 |                22.4 |                26.7 |                31.2 |                7.2 |                9.3 |                9.2 |               11.2 |
| HGB (judicial + EPA)                 |                24.3 |                30.1 |                31.6 |                36.4 |                9.4 |               14.7 |               13.5 |               14.7 |
| HGB (judicial)                       |                24.3 |                27.1 |                27.5 |                29.4 |                9.4 |               11.7 |               11.8 |               12.9 |
| Media Ridge + SARIMA                 |                18.3 |                20   |                24.5 |                27   |                7.2 |                9   |               10   |               10.2 |
| Persistencia                         |                24   |                30.2 |                28.6 |                23.3 |               14.8 |               19.2 |               17.1 |               10.9 |
| Ridge (judicial + EPA)               |                20.6 |                23.5 |                29.1 |                35.3 |               10.6 |               14.3 |               15.5 |               20.6 |
| Ridge (judicial + nacional)          |                17.4 |                20.6 |                25.6 |                29.6 |                8.5 |                9   |               11.4 |               14.6 |
| Ridge (judicial)                     |                18.4 |                20.7 |                25.5 |                29.3 |                8.5 |               10.1 |               12.4 |               13.9 |
| SARIMA                               |                19.7 |                20.2 |                23.8 |                25.3 |                7.2 |                9.2 |               10   |               11.3 |
| Seasonal Naive                       |                23.3 |                23.3 |                23.3 |                23.3 |               10.9 |               10.9 |               10.9 |               10.9 |

### Regla de selección

Por defecto se usa el **ensamblado ponderado con pesos móviles**: en cada origen, los pesos (≥ 0 y que suman 1) se recalculan con los errores de todas las previsiones cuyo resultado ya se conocía, así que se adaptan a cambios de régimen usando solo el pasado. Otro candidato lo sustituye solo si mejora el WAPE de validación con probabilidad ≥ 0,90 en un bootstrap por orígenes. **Transparencia:** esta regla, la variante del ensamblado (elegida en validación entre pesos fijos o móviles, con o sin componentes EPA) y los nuevos algoritmos se añadieron el 7-dic-2026 tras haber visto los resultados de 2025–2026 de la versión 2. Por eso el diagnóstico tampoco es ciego para esta versión; la prueba ciega será 2026T3.

### Modelo elegido por objetivo

| var        |   h | modelo                 |   WAPE_val_% |   n_val |   WAPE_por_defecto_% | mejor_alternativa              |   WAPE_mejor_alternativa_% | motivo                                                    |
|:-----------|----:|:-----------------------|-------------:|--------:|---------------------:|:-------------------------------|---------------------------:|:----------------------------------------------------------|
| ingresados |   1 | Ensamblado ponderado   |         9.41 |      96 |                 9.41 | ETS (Holt-Winters amortiguado) |                       9.38 | por defecto (ninguna alternativa mejora con prob. ≥ 0,90) |
| ingresados |   2 | Ensamblado ponderado   |         9.31 |      96 |                 9.31 | Media Ridge + SARIMA           |                       9.17 | por defecto (ninguna alternativa mejora con prob. ≥ 0,90) |
| ingresados |   3 | Ensamblado ponderado   |        10.59 |      96 |                10.59 | HGB (judicial + EPA)           |                       9.42 | por defecto (ninguna alternativa mejora con prob. ≥ 0,90) |
| ingresados |   4 | Ridge (judicial + EPA) |         7.75 |      96 |                11.98 | Ridge (judicial + EPA)         |                       7.75 | supera al ensamblado con prob. 1.00                       |
| resueltos  |   1 | Ensamblado ponderado   |         8.01 |      96 |                 8.01 | Media Ridge + SARIMA           |                       7.76 | por defecto (ninguna alternativa mejora con prob. ≥ 0,90) |
| resueltos  |   2 | Ensamblado ponderado   |         9.18 |      96 |                 9.18 | Media Ridge + SARIMA           |                       8.30 | por defecto (ninguna alternativa mejora con prob. ≥ 0,90) |
| resueltos  |   3 | Media Ridge + SARIMA   |         8.95 |      96 |                10.36 | Media Ridge + SARIMA           |                       8.95 | supera al ensamblado con prob. 0.92                       |
| resueltos  |   4 | HGB (judicial + EPA)   |         6.77 |      96 |                11.55 | HGB (judicial + EPA)           |                       6.77 | supera al ensamblado con prob. 1.00                       |

Regla de la versión 2 (menor WAPE de validación, sin protección frente al ruido), para comparar:

| var        |   h | modelo                         |   WAPE_% |
|:-----------|----:|:-------------------------------|---------:|
| ingresados |   1 | ETS (Holt-Winters amortiguado) |     9.38 |
| ingresados |   2 | Media Ridge + SARIMA           |     9.17 |
| ingresados |   3 | HGB (judicial + EPA)           |     9.42 |
| ingresados |   4 | Ridge (judicial + EPA)         |     7.75 |
| resueltos  |   1 | Media Ridge + SARIMA           |     7.76 |
| resueltos  |   2 | Media Ridge + SARIMA           |     8.30 |
| resueltos  |   3 | Media Ridge + SARIMA           |     8.95 |
| resueltos  |   4 | HGB (judicial + EPA)           |     6.77 |

### Pesos actuales del ensamblado (con todo lo observado)

| modelo                         |   ('ingresados', 1) |   ('ingresados', 2) |   ('ingresados', 3) |   ('ingresados', 4) |   ('resueltos', 1) |   ('resueltos', 2) |   ('resueltos', 3) |   ('resueltos', 4) |
|:-------------------------------|--------------------:|--------------------:|--------------------:|--------------------:|-------------------:|-------------------:|-------------------:|-------------------:|
| CatBoost (judicial + nacional) |                0.02 |                0.11 |                0.07 |                0    |               0.12 |               0    |               0.18 |               0    |
| ETS (Holt-Winters amortiguado) |                0.38 |                0.31 |                0.21 |                0.18 |               0    |               0    |               0    |               0    |
| HGB (judicial + EPA)           |                0.1  |                0.03 |                0.17 |                0.03 |               0    |               0.05 |               0    |               0    |
| Ridge (judicial + EPA)         |                0    |                0.01 |                0    |                0.25 |               0.03 |               0.18 |               0    |               0.17 |
| Ridge (judicial + nacional)    |                0.11 |                0    |                0    |                0    |               0    |               0    |               0.09 |               0.31 |
| Ridge (judicial)               |                0    |                0    |                0    |                0    |               0    |               0    |               0    |               0    |
| SARIMA                         |                0.39 |                0.48 |                0.4  |                0.24 |               0.85 |               0.77 |               0.73 |               0.52 |
| Seasonal Naive                 |                0    |                0.05 |                0.15 |                0.3  |               0    |               0    |               0    |               0    |

### Fiabilidad en el diagnóstico (informativa, no se usa para elegir)

| var        |   h | modelo                 |   WAPE_diag |   WAPE_diag_referencia | supera_referencia   |
|:-----------|----:|:-----------------------|------------:|-----------------------:|:--------------------|
| ingresados |   1 | Ensamblado ponderado   |        19.1 |                   23.3 | True                |
| ingresados |   2 | Ensamblado ponderado   |        22.4 |                   23.3 | True                |
| ingresados |   3 | Ensamblado ponderado   |        26.7 |                   23.3 | False               |
| ingresados |   4 | Ridge (judicial + EPA) |        35.3 |                   23.3 | False               |
| resueltos  |   1 | Ensamblado ponderado   |         7.2 |                   10.9 | True                |
| resueltos  |   2 | Ensamblado ponderado   |         9.3 |                   10.9 | True                |
| resueltos  |   3 | Media Ridge + SARIMA   |        10.0 |                   10.9 | True                |
| resueltos  |   4 | HGB (judicial + EPA)   |        14.7 |                   10.9 | False               |

Donde el modelo elegido no supera a la referencia en el diagnóstico, la app lo marca como de baja fiabilidad y muestra la referencia. A +3 y +4 trimestres, los modelos con EPA elegidos en validación empeoran tras la reforma de 2025.

## Ablación: ¿aportan la economía (EPA) y la reforma?

Cada fila cambia un solo bloque de información, con los mismos periodos, parámetros y claves. «mejora_en» = celdas (área × variable × horizonte) en las que la alternativa reduce el WAPE.

### Validación

| base                           | alternativa                           |   celdas |   mejora_en |   mejora_media_pp |
|:-------------------------------|:--------------------------------------|---------:|------------:|------------------:|
| CatBoost (judicial + nacional) | CatBoost (judicial + nacional + EPA)  |       32 |          12 |             -0.41 |
| HGB (judicial)                 | HGB (judicial + EPA retardos 1,2,4)   |       32 |          15 |             -0.39 |
| HGB (judicial)                 | HGB (judicial + EPA)                  |       32 |          16 |             -0.00 |
| Ridge (judicial)               | Ridge (judicial + EPA retardos 1,2,4) |       32 |           9 |             -0.19 |
| Ridge (judicial)               | Ridge (judicial + EPA)                |       32 |          14 |             -0.18 |
| Ridge (judicial)               | Ridge (judicial + nacional)           |       32 |          13 |             -0.13 |
| Ridge (judicial)               | Ridge (judicial + reforma)            |       32 |           4 |              0.00 |

### Diagnóstico

| base                           | alternativa                           |   celdas |   mejora_en |   mejora_media_pp |
|:-------------------------------|:--------------------------------------|---------:|------------:|------------------:|
| CatBoost (judicial + nacional) | CatBoost (judicial + nacional + EPA)  |       64 |          24 |             -0.81 |
| HGB (judicial)                 | HGB (judicial + EPA retardos 1,2,4)   |       64 |          35 |              0.23 |
| HGB (judicial)                 | HGB (judicial + EPA)                  |       64 |          23 |             -0.90 |
| Ridge (judicial)               | Ridge (judicial + EPA retardos 1,2,4) |       64 |          28 |             -0.14 |
| Ridge (judicial)               | Ridge (judicial + EPA)                |       64 |          26 |             -0.93 |
| Ridge (judicial)               | Ridge (judicial + nacional)           |       64 |          32 |             -0.27 |
| Ridge (judicial)               | Ridge (judicial + reforma)            |       64 |           8 |             -0.27 |

Social (validación), mejora media en puntos de WAPE al añadir cada bloque:

| alternativa                           |   ingresados |   resueltos |
|:--------------------------------------|-------------:|------------:|
| CatBoost (judicial + nacional + EPA)  |         0.31 |       -0.32 |
| HGB (judicial + EPA retardos 1,2,4)   |         0.63 |       -1.3  |
| HGB (judicial + EPA)                  |         1.75 |       -0.44 |
| Ridge (judicial + EPA retardos 1,2,4) |        -0.24 |        0.07 |
| Ridge (judicial + EPA)                |         1.84 |       -1.34 |
| Ridge (judicial + nacional)           |         0.55 |       -0.08 |
| Ridge (judicial + reforma)            |         0    |        0    |

Ridge + EPA frente a Ridge en el diagnóstico, antes y después de la entrada en vigor de la reforma (2025T2): {'antes de la reforma': 0.9, 'tras la reforma': -2.76}.

La variable de reforma solo puede aprenderse cuando hay datos posteriores a 2025T2 en entrenamiento, por lo que no cambia nada en validación. Una mejora predictiva no prueba que el paro cause litigios.

## Pendencia (stock)

Ajuste del balance elegido en validación: Balance (ajuste cero). Todas las alternativas se evalúan sobre la misma intersección de claves; el diagnóstico incluye 72 filas a +1T.

### WAPE %

| metodo                          |   ('diagnostico', 1) |   ('diagnostico', 2) |   ('diagnostico', 3) |   ('diagnostico', 4) |   ('interna', 1) |   ('interna', 2) |   ('interna', 3) |   ('validacion', 1) |   ('validacion', 2) |   ('validacion', 3) |   ('validacion', 4) |
|:--------------------------------|---------------------:|---------------------:|---------------------:|---------------------:|-----------------:|-----------------:|-----------------:|--------------------:|--------------------:|--------------------:|--------------------:|
| Balance (ajuste cero)           |                 5.12 |                 9.19 |                13.05 |                18.98 |             2.62 |             4.56 |             7.78 |                3.46 |                5.46 |                7.3  |                8.9  |
| Balance (ajuste estacional)     |                 5.1  |                 9.09 |                12.82 |                18.84 |             2.75 |             4.99 |             8.73 |                3.51 |                5.72 |                7.83 |                9.68 |
| Balance (ajuste mediana)        |                 5.1  |                 9.11 |                12.83 |                18.83 |             2.7  |             4.94 |             8.61 |                3.48 |                5.66 |                7.78 |                9.64 |
| Combinación balance + directo   |                 4.9  |                 9.19 |                13.05 |                18.98 |             2.39 |             4.56 |             7.78 |                3.38 |                5.46 |                7.3  |                8.9  |
| Directo (Ridge sobre el cambio) |                 4.78 |                 8.96 |                10.61 |                12.5  |             2.44 |             2.95 |             4.97 |                3.78 |                7.18 |               11.99 |               15.5  |
| Estacionalidad del cambio neto  |                 6.87 |                11.96 |                15.44 |                17.76 |             5.17 |             9.64 |            13.43 |                3.42 |                5.1  |                6.65 |                9.58 |
| Persistencia del stock          |                 4.11 |                 7.33 |                 9.89 |                12.07 |             3.71 |             7.06 |             8.69 |                4.96 |                9.56 |               13.97 |               17.61 |

### Método elegido por horizonte (validación)

|   h | metodo                         |   WAPE_val_% |
|----:|:-------------------------------|-------------:|
|   1 | Combinación balance + directo  |         3.38 |
|   2 | Estacionalidad del cambio neto |         5.10 |
|   3 | Estacionalidad del cambio neto |         6.65 |
|   4 | Balance (ajuste cero)          |         8.90 |

### Acierto de dirección del cambio en el diagnóstico (%)

| metodo                          |   1 |   2 |   3 |   4 |
|:--------------------------------|----:|----:|----:|----:|
| Balance (ajuste cero)           |  54 |  60 |  74 |  76 |
| Balance (ajuste estacional)     |  54 |  58 |  75 |  78 |
| Balance (ajuste mediana)        |  54 |  58 |  75 |  78 |
| Combinación balance + directo   |  56 |  60 |  74 |  76 |
| Directo (Ridge sobre el cambio) |  47 |  57 |  69 |  74 |
| Estacionalidad del cambio neto  |  57 |  64 |  75 |  78 |

La persistencia no predice ningún cambio, así que no tiene acierto de dirección (NaN).

## Radar

Episodio real de demanda = ingresos acumulados fuera de ±5 % frente a los mismos trimestres del año anterior. Enfoque elegido en validación: **Continua (umbral ajustado)**; umbral de decisión por h: {1: 0.03, 2: 0.05, 3: 0.02, 4: 0.02}.

### Macro-F1 medio por enfoque

| split       |   Continua (umbral ajustado) |   Continua (umbral fijo 5 %) |   Continua + Incierto |   Directa (logística) |
|:------------|-----------------------------:|-----------------------------:|----------------------:|----------------------:|
| diagnostico |                        0.413 |                        0.418 |                 0.173 |                 0.31  |
| interna     |                        0.39  |                        0.38  |                 0.081 |                 0.137 |
| validacion  |                        0.433 |                        0.382 |                 0.117 |                 0.347 |

### Precisión y recall del enfoque elegido

|                    |   ('precision', 'Aumento') |   ('precision', 'Descenso') |   ('recall', 'Aumento') |   ('recall', 'Descenso') |
|:-------------------|---------------------------:|----------------------------:|------------------------:|-------------------------:|
| ('diagnostico', 1) |                       0.53 |                        0.63 |                    0.7  |                     0.56 |
| ('diagnostico', 2) |                       0.5  |                        0.69 |                    0.65 |                     0.39 |
| ('diagnostico', 3) |                       0.48 |                        0.53 |                    0.81 |                     0.33 |
| ('diagnostico', 4) |                       0.41 |                        0.4  |                    0.78 |                     0.1  |
| ('interna', 1)     |                       0.65 |                        0.67 |                    0.6  |                     0.75 |
| ('interna', 2)     |                       0.67 |                        0.41 |                    0.27 |                     0.32 |
| ('interna', 3)     |                       0.67 |                        0.32 |                    0.53 |                     0.41 |
| ('interna', 4)     |                       0.23 |                        0.25 |                    0.27 |                     0.4  |
| ('validacion', 1)  |                       0.85 |                        0.53 |                    0.82 |                     0.64 |
| ('validacion', 2)  |                       0.96 |                        0.5  |                    0.71 |                     0.56 |
| ('validacion', 3)  |                       0.91 |                        0.25 |                    0.68 |                     0.4  |
| ('validacion', 4)  |                       0.82 |                        0.06 |                    0.61 |                     0.07 |

### Abstenciones con la categoría «Incierto»

|                    |   abstenciones |   n |
|:-------------------|---------------:|----:|
| ('diagnostico', 1) |             58 |  72 |
| ('diagnostico', 2) |             52 |  72 |
| ('diagnostico', 3) |             46 |  72 |
| ('diagnostico', 4) |             59 |  72 |
| ('interna', 1)     |             61 |  72 |
| ('interna', 2)     |             55 |  60 |
| ('interna', 3)     |             44 |  48 |
| ('interna', 4)     |             36 |  36 |
| ('validacion', 1)  |             68 |  96 |
| ('validacion', 2)  |             74 |  96 |
| ('validacion', 3)  |             80 |  96 |
| ('validacion', 4)  |             95 |  96 |

### Señales de pendencia (±2 %)

| senal                    |   episodios_reales |   avisos |   aciertos |   precision |   recall |   F1 |   abstenciones |   n | split       |   h |
|:-------------------------|-------------------:|---------:|-----------:|------------:|---------:|-----:|---------------:|----:|:------------|----:|
| Aumento de presión       |                 23 |       41 |         16 |        0.39 |     0.70 | 0.50 |              0 |  72 | diagnostico |   1 |
| Margen para recuperación |                 24 |       18 |          6 |        0.33 |     0.25 | 0.29 |              0 |  72 | diagnostico |   1 |
| Aumento de presión       |                 29 |       52 |         26 |        0.50 |     0.90 | 0.64 |              0 |  72 | diagnostico |   2 |
| Margen para recuperación |                 24 |       14 |          9 |        0.64 |     0.38 | 0.47 |              0 |  72 | diagnostico |   2 |
| Aumento de presión       |                 36 |       57 |         33 |        0.58 |     0.92 | 0.71 |              0 |  72 | diagnostico |   3 |
| Margen para recuperación |                 24 |       15 |         11 |        0.73 |     0.46 | 0.56 |              0 |  72 | diagnostico |   3 |
| Aumento de presión       |                 44 |       58 |         41 |        0.71 |     0.93 | 0.80 |              0 |  72 | diagnostico |   4 |
| Margen para recuperación |                 23 |       14 |         10 |        0.71 |     0.43 | 0.54 |              0 |  72 | diagnostico |   4 |
| Aumento de presión       |                 18 |       13 |         12 |        0.92 |     0.67 | 0.77 |              0 |  36 | interna     |   1 |
| Margen para recuperación |                  8 |       14 |          6 |        0.43 |     0.75 | 0.55 |              0 |  36 | interna     |   1 |
| Aumento de presión       |                 18 |        9 |          5 |        0.56 |     0.28 | 0.37 |              0 |  24 | interna     |   2 |
| Margen para recuperación |                  3 |        8 |          1 |        0.12 |     0.33 | 0.18 |              0 |  24 | interna     |   2 |
| Aumento de presión       |                  8 |        1 |          0 |        0.00 |     0.00 | 0.00 |              0 |  12 | interna     |   3 |
| Margen para recuperación |                  1 |        7 |          0 |        0.00 |     0.00 | 0.00 |              0 |  12 | interna     |   3 |
| Aumento de presión       |                 66 |       58 |         45 |        0.78 |     0.68 | 0.73 |              0 |  96 | validacion  |   1 |
| Margen para recuperación |                 12 |       15 |          8 |        0.53 |     0.67 | 0.59 |              0 |  96 | validacion  |   1 |
| Aumento de presión       |                 79 |       67 |         54 |        0.81 |     0.68 | 0.74 |              0 |  96 | validacion  |   2 |
| Margen para recuperación |                 11 |       18 |          1 |        0.06 |     0.09 | 0.07 |              0 |  96 | validacion  |   2 |
| Aumento de presión       |                 83 |       69 |         58 |        0.84 |     0.70 | 0.76 |              0 |  96 | validacion  |   3 |
| Margen para recuperación |                 13 |       21 |          2 |        0.10 |     0.15 | 0.12 |              0 |  96 | validacion  |   3 |
| Aumento de presión       |                 83 |       63 |         55 |        0.87 |     0.66 | 0.75 |              0 |  96 | validacion  |   4 |
| Margen para recuperación |                  9 |       26 |          3 |        0.12 |     0.33 | 0.17 |              0 |  96 | validacion  |   4 |

Las matrices de confusión completas están en models/radar_confusion.csv.

## Meses equivalentes de pendencia (ETA) · MAE en meses

| metodo                                   |   ('diagnostico', 1) |   ('diagnostico', 2) |   ('diagnostico', 3) |   ('diagnostico', 4) |   ('interna', 1) |   ('interna', 2) |   ('interna', 3) |   ('validacion', 1) |   ('validacion', 2) |   ('validacion', 3) |   ('validacion', 4) |
|:-----------------------------------------|---------------------:|---------------------:|---------------------:|---------------------:|-----------------:|-----------------:|-----------------:|--------------------:|--------------------:|--------------------:|--------------------:|
| ETA del mismo trimestre del año anterior |                 1.79 |                 1.79 |                 1.79 |                 1.79 |             2.2  |             2.13 |             1.16 |                3.33 |                3.33 |                3.33 |                3.33 |
| Modelo (stock y resoluciones previstos)  |                 1.94 |                 2.32 |                 2.24 |                 3.02 |             2.12 |             2.01 |             1.39 |                2.72 |                3.08 |                2.89 |                3.17 |
| Persistencia del ETA                     |                 2.4  |                 3    |                 3.03 |                 1.79 |             2.68 |             2.94 |             1.72 |                3.73 |                3.08 |                3.51 |                3.33 |

## Incertidumbre

Rangos del 80 % calibrados en validación por variable × horizonte × área (contraídos hacia el global si hay pocas muestras). El stock y el ETA usan trayectorias conjuntas de errores emparejados (no se suman extremos marginales).

### Flujos: cobertura en el diagnóstico

| var        |   h |   n |   cobertura_80_% |   anchura_media_% |
|:-----------|----:|----:|-----------------:|------------------:|
| ingresados |   1 |  72 |             58.3 |              41.5 |
| ingresados |   2 |  72 |             48.6 |              47.7 |
| ingresados |   3 |  72 |             47.2 |              55.6 |
| ingresados |   4 |  72 |             41.7 |              50.5 |
| resueltos  |   1 |  72 |             84.7 |              45.6 |
| resueltos  |   2 |  72 |             81.9 |              54.0 |
| resueltos  |   3 |  72 |             83.3 |              53.5 |
| resueltos  |   4 |  72 |             70.8 |              48.1 |

### Pendencia: cobertura en el diagnóstico

|   h |    n |   cobertura_80_% |   anchura_media_rel_pct |
|----:|-----:|-----------------:|------------------------:|
| 1.0 | 72.0 |             73.6 |                    22.8 |
| 2.0 | 60.0 |             61.7 |                    28.9 |
| 3.0 | 48.0 |             31.2 |                    26.8 |
| 4.0 | 36.0 |             25.0 |                    31.5 |

El 80 % es un objetivo nominal, no una garantía para cada caso.

## Reproducibilidad

SARIMA: 600 ajustes (serie × origen); en 133 se descartó al menos un orden por no converger; recurso explícito a Seasonal Naive: 0. Entorno: {'python': '3.13.18', 'sistema': 'Linux-6.18.44-fc-v1300-x86_64-with-glibc2.39', 'pandas': '3.0.5', 'numpy': '2.5.3', 'scikit-learn': '1.9.1', 'statsmodels': '0.15.0', 'streamlit': '1.68.0'}. Hash de entradas: `e8395340dc956800…`. Duración: 209.1 s.

## Límites

- Planificación agregada: no predice expedientes, sentencias ni plazos individuales; no evalúa personas.
- La reforma de 2025 rompe las series; ningún modelo entrenado con el pasado la anticipa.
- Fechas de publicación del CGPJ aproximadas por la fecha del informe; la EPA, por cierre + 30 días.
- La utilidad práctica no está validada con usuarios profesionales (ver docs/protocolo_pruebas_usuarios.md).