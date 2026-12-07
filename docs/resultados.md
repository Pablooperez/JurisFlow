# JurisFlow · Resultados del prototipo

Generado el 2026-12-07. Último trimestre publicado por el CGPJ: **2026T2** (ficha publicada el 2026-10-06).

## Datos

Fichas provinciales trimestrales del CGPJ (2013T1–2026T2) para Alicante, Castellón y Valencia y cuatro áreas, más tasas de paro, empleo y actividad de la EPA (INE, tabla 65349). El CGPJ no publicó 2019T2: queda como hueco, no como cero.

| provincia   | area        |   trimestres_publicados | huecos   | primer   | ultimo   |   ajuste_abs_medio_% |   saltos_stock_no_nulos |
|:------------|:------------|------------------------:|:---------|:---------|:---------|---------------------:|------------------------:|
| Alicante    | civil       |                      53 | 2019T2   | 2013T1   | 2026T2   |                  0.5 |                      19 |
| Alicante    | contencioso |                      53 | 2019T2   | 2013T1   | 2026T2   |                  2.5 |                       0 |
| Alicante    | mercantil   |                      53 | 2019T2   | 2013T1   | 2026T2   |                  0.9 |                      13 |
| Alicante    | social      |                      53 | 2019T2   | 2013T1   | 2026T2   |                  0.9 |                       0 |
| Castellón   | civil       |                      53 | 2019T2   | 2013T1   | 2026T2   |                  0.8 |                      17 |
| Castellón   | contencioso |                      53 | 2019T2   | 2013T1   | 2026T2   |                  1.3 |                       1 |
| Castellón   | mercantil   |                      53 | 2019T2   | 2013T1   | 2026T2   |                  0.5 |                      12 |
| Castellón   | social      |                      53 | 2019T2   | 2013T1   | 2026T2   |                  2.2 |                       0 |
| Valencia    | civil       |                      53 | 2019T2   | 2013T1   | 2026T2   |                  0.5 |                      20 |
| Valencia    | contencioso |                      53 | 2019T2   | 2013T1   | 2026T2   |                  1.4 |                       1 |
| Valencia    | mercantil   |                      53 | 2019T2   | 2013T1   | 2026T2   |                  1.4 |                      13 |
| Valencia    | social      |                      53 | 2019T2   | 2013T1   | 2026T2   |                  1.9 |                       0 |

## Diseño de la evaluación

Entrenamiento hasta 2022T4, validación 2023T1–2024T4, test 2025T1–2026T2. Origen expansivo: en cada trimestre de origen el modelo se reentrena solo con objetivos ya observados. El modelo se elige **solo con validación**; el test no se usa para elegir.

Métrica principal: WAPE (error absoluto total / volumen real, en %). También se guardan MAE y RMSE en `models/`.

## Ingresados y resueltos · WAPE % (todas las series)

### Validación (2023–2024)

| modelo                 |   ('ingresados', 1) |   ('ingresados', 2) |   ('resueltos', 1) |   ('resueltos', 2) |
|:-----------------------|--------------------:|--------------------:|-------------------:|-------------------:|
| HGB (judicial + EPA)   |                11.1 |                 9.5 |               13.4 |               11.9 |
| Media Ridge + SARIMA   |                 9.2 |                 8.9 |                7.9 |                8.5 |
| Persistencia           |                15.1 |                13.6 |               16.1 |               13.9 |
| Ridge (judicial + EPA) |                10   |                 9.1 |               11.1 |               10.8 |
| Ridge (judicial)       |                 9.8 |                 9.4 |                9   |                9.1 |
| SARIMA                 |                 9.4 |                 9.1 |                8.2 |                9.2 |
| Seasonal Naive         |                12.3 |                12.3 |               10.6 |               10.6 |

### Test (2025–último dato)

| modelo                 |   ('ingresados', 1) |   ('ingresados', 2) |   ('resueltos', 1) |   ('resueltos', 2) |
|:-----------------------|--------------------:|--------------------:|-------------------:|-------------------:|
| HGB (judicial + EPA)   |                24.9 |                30.2 |                9.2 |               15.2 |
| Media Ridge + SARIMA   |                16.7 |                19.9 |                7.4 |                9   |
| Persistencia           |                23.5 |                29.7 |               14.9 |               19.2 |
| Ridge (judicial + EPA) |                20.3 |                23.2 |               10.5 |               14   |
| Ridge (judicial)       |                18   |                20.3 |                8.5 |               10   |
| SARIMA                 |                18   |                20.7 |                7.4 |                9.4 |
| Seasonal Naive         |                22.9 |                22.9 |               11.2 |               11.2 |

Ranking en validación (WAPE medio): {'Media Ridge + SARIMA': 8.61, 'SARIMA': 8.97, 'Ridge (judicial)': 9.34, 'Ridge (judicial + EPA)': 10.26, 'HGB (judicial + EPA)': 11.46, 'Seasonal Naive': 11.47}. **Modelo elegido: Media Ridge + SARIMA.**

## Test por área: modelo elegido frente a Seasonal Naive

| area        | var        |   h |   Media Ridge + SARIMA |   Seasonal Naive |   mejora_vs_SN_pp |
|:------------|:-----------|----:|-----------------------:|-----------------:|------------------:|
| civil       | ingresados |   1 |                   17.9 |             25.1 |               7.2 |
| civil       | ingresados |   2 |                   21.8 |             25.1 |               3.3 |
| civil       | resueltos  |   1 |                    6.8 |             11.3 |               4.5 |
| civil       | resueltos  |   2 |                    8.8 |             11.3 |               2.5 |
| contencioso | ingresados |   1 |                   16.5 |             15.0 |              -1.5 |
| contencioso | ingresados |   2 |                   14.5 |             15.0 |               0.5 |
| contencioso | resueltos  |   1 |                    9.1 |              8.1 |              -1.0 |
| contencioso | resueltos  |   2 |                    8.6 |              8.1 |              -0.5 |
| mercantil   | ingresados |   1 |                   10.7 |             10.7 |               0.0 |
| mercantil   | ingresados |   2 |                   11.9 |             10.7 |              -1.2 |
| mercantil   | resueltos  |   1 |                   20.2 |             23.2 |               3.0 |
| mercantil   | resueltos  |   2 |                   23.8 |             23.2 |              -0.6 |
| social      | ingresados |   1 |                    8.8 |             11.4 |               2.6 |
| social      | ingresados |   2 |                    9.7 |             11.4 |               1.7 |
| social      | resueltos  |   1 |                    8.1 |              8.4 |               0.3 |
| social      | resueltos  |   2 |                    6.5 |              8.4 |               1.9 |

Valores positivos en `mejora_vs_SN_pp` = el modelo mejora a la referencia.

## Pendencia (balance encadenado, ajustes = 0) · WAPE %

| modelo                   |   ('test', 1) |   ('test', 2) |   ('validacion', 1) |   ('validacion', 2) |
|:-------------------------|--------------:|--------------:|--------------------:|--------------------:|
| Media Ridge + SARIMA     |          4.72 |          8.24 |                3.04 |                4.47 |
| Persistencia del stock   |          4.6  |          7.24 |                4.95 |                9.76 |
| Seasonal Naive (balance) |          7.15 |         10.48 |                3.36 |                5.02 |

## Señales de demanda del Radar (dirección vs. mismo trimestre del año anterior, umbral ±5 %)

| senal    |   episodios_reales |   avisos |   precision |   recall |   F1 | split      |
|:---------|-------------------:|---------:|------------:|---------:|-----:|:-----------|
| Aumento  |                 46 |       53 |         0.5 |      0.6 |  0.6 | test       |
| Descenso |                 68 |       39 |         0.7 |      0.4 |  0.5 | test       |
| Aumento  |                138 |      111 |         0.9 |      0.7 |  0.8 | validacion |
| Descenso |                 28 |       25 |         0.5 |      0.5 |  0.5 | validacion |

Cobertura empírica del intervalo del 80 % en test: **81%** (calibrado con los errores de validación).

## Lectura honesta

- Los datos económicos (EPA) **no mejoran** al modelo con solo historial judicial en validación. Se documenta y se conserva el modelo más sencillo.
- **SARIMA** (un modelo por serie, log, diferencia estacional anual, intervención en 2020T2, órdenes elegidos por AIC en cada origen) supera a Ridge en validación, y la **media de Ridge y SARIMA** es aún mejor: combina un modelo conjunto de las 12 series con uno específico de cada serie.
- 2025 contiene una ruptura estructural: la LO 1/2025 (requisito de MASC previo y tribunales de instancia). En civil se ve un pico de entradas en 2025T1 y una caída en 2025T3. Ningún modelo entrenado con el pasado puede anticiparla; por eso el test es más duro que la validación.
- Donde el modelo no mejora a la Seasonal Naive, la app lo indica y el usuario puede ver ambas previsiones.
- Las previsiones son agregadas por provincia y área; no dicen nada de expedientes concretos.