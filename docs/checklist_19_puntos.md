# Checklist de la guía de corrección · estado y evidencias

Versión 2 (rama `mejoras-19-puntos`). La versión original está congelada en la etiqueta git `v1-original` y en `baseline/v1_original/`.

**Estado:**
- ✅ Hecho, con evidencia.
- 🟡 Hecho en lo que se puede hacer desde el código; falta un paso del equipo.
- ⏳ Requiere al equipo.

| N.º | Comprobación | Estado | Evidencia |
|---|---|---|---|
| 01 | Entorno y versión original conservados | ✅ | Etiqueta `v1-original`. `baseline/v1_original/` guarda métricas, previsiones, hashes SHA256 de datos y del ZIP, y entorno. `requirements-lock.txt` |
| 02 | Procedencia y muestra contrastadas | 🟡 | `data/raw/manifest.csv` (URL, página, fila, fecha y estado de cada registro). `docs/verificacion/muestra_contrastada.csv`: 8 registros contrastados con el PDF, sin discrepancias. Extractor v2 con SHA256, probado con un PDF sintético (`tests/test_extractor_js.py`). **Falta:** ejecutar el extractor v2 para obtener el SHA256 de cada PDF y ampliar la muestra a 3 provincias × 6 años (2013, 2019, 2020, 2024, 2025 y 2026); `scripts/verificar_extraccion.py` lo comprueba |
| 03 | Civil y Mercantil sin doble conteo | ✅ | `docs/verificacion/control_civil_mercantil.csv`: en las dos estructuras (juzgados 2013 y secciones TI 2026) las filas suman el TOTAL civil, y Mercantil está dentro. Los órganos no son aditivos. El área modelada es «Civil sin Mercantil» = TOTAL − Mercantil, verificado en `tests/test_data.py`. No se suman áreas |
| 04 | 2019T2 recuperado o documentado | 🟡 | El 7-dic-2026 se comprobó que la ficha T2T2 y la semestral dan 404 y que la **anual T1T4 de 2019 existe**. `recuperar.py` deriva T2 = anual − T1 − T3 − T4 (con tests). Mientras no se ejecute el extractor v2, 2019T2 queda como NaN: «no recuperado con el procedimiento utilizado». Hay un test de que el retardo de 4 trimestres respeta el calendario |
| 05 | ETL valida claves y valores | ✅ | `data.py`: claves únicas (un duplicado detiene la carga), códigos, trimestres, fechas, no negativos y EPA en [0,100]; uniones con `validate`; 648 filas exactas. Genera `calidad_por_serie.csv` y `filas_rechazadas.csv`. 12 tests |
| 06 | Balance y ajustes comprobados | ✅ | `models/balance_ajustes.csv` (A, J y U por serie y trimestre). Tres variantes de ajuste (cero, mediana, estacional) comparadas en validación: gana «cero». Los ajustes negativos no vacían más de lo que hay y se registran |
| 07 | Modelos y referencias comparados | ✅ | Ocho candidatos, incluida la persistencia; tiempos y órdenes SARIMA registrados. Selección por objetivo (variable × horizonte) con un criterio fijado antes. `seleccion_modelos.csv` |
| 08 | EPA y reforma como hipótesis | ✅ | `ablacion_epa_reforma.csv`: con y sin EPA, retardos 1, 2 y 4, y reforma, separando antes y después de 2025T2. La EPA ayuda en Social-ingresos en validación (+1,8 pp) pero empeora tras la reforma. Sin afirmaciones causales |
| 09 | Backtest de pendencia corregido | ✅ | Se evalúa h aunque falte h+1: **72 filas a +1T** en el diagnóstico (antes 60). Las alternativas se comparan sobre la misma intersección de claves. Test con un caso sintético solo de h=1 |
| 10 | Stock comparado con persistencia | ✅ | Modelo directo, persistencia, estacionalidad del cambio neto, balance y combinación. Elegidos en validación: balance (h1–2) y estacional (h3–4). En el diagnóstico gana la persistencia (documentado). La app muestra las dos estimaciones cuando difieren |
| 11 | Disponibilidad y horizontes claros | ✅ | `disponible_desde` por fuente (CGPJ: fecha del informe; EPA: cierre + 30 días, ambas aproximadas). El backtest solo usa lo publicado en cada emisión (con test). h = 1…4. La app distingue nowcast, en curso y futuro (2027T1 y 2027T2) |
| 12 | Radar robusto y descensos evaluados | ✅ | «Sin datos» con NaN o cero; F1 = 0 sin aciertos y NA sin soporte. Ingresos acumulados para h > 1. Umbral ajustado en validación. Se compara con la logística directa y con un umbral fijo. «Incierto» cuando el rango admite ambas direcciones. Matrices de confusión. Recall de descensos a +1/+2T en el diagnóstico: 31/62 (antes 27/62 con el umbral fijo) |
| 13 | Incertidumbre calibrada y mostrada | ✅ | Cuantiles por variable × horizonte × área, contraídos hacia el global. Trayectorias conjuntas para el stock, el ETA y los escenarios. Cobertura y anchura en el diagnóstico (`cobertura_*.csv`): por debajo del 80 % en ingresos tras la reforma (documentado) |
| 14 | ETA suavizado y evaluado | ✅ | Nombre: «Meses equivalentes de pendencia». ETA suavizado con mínimo de 3 observaciones, que combina resoluciones conocidas y previstas. NA con denominador ≤ 0. `metricas_eta.csv`: MAE en meses frente a la persistencia y al año anterior |
| 15 | Simulación no retroactiva y validada | ✅ | Validación de vectores y porcentajes; periodo de inicio de la intervención (por defecto el primer trimestre futuro completo), con aviso si se elige uno pasado; objetivos de estabilización y de reducción de atrasos; bandas por trayectorias. Tests: ValueError, escenario cero, no retroactividad y el ejemplo de 2.160 |
| 16 | Predicciones explicables | ✅ | `explicacion_prevision.csv` y pestaña «Explicación»: referencia, corrección Ridge con contribuciones, SARIMA (orden, AIC, convergencia) y media. Test de reconstrucción exacta |
| 17 | Interfaz y artefactos de la misma versión | ✅ | `run_id` y `run_manifest.json` con hashes; la app se bloquea si se mezclan versiones (con test). Portada con fecha de emisión, estado de los datos y comparación por escala. Capturas regeneradas desde la versión final |
| 18 | Pruebas y entorno reproducible | ✅ | 56 tests (antes 8): ETL, huecos, disponibilidad, horizontes, Radar, simulador, pendencia, ETA, modelos, extractor JS, app (AppTest) e integración. Sin `filterwarnings` global; convergencia SARIMA comprobada con recurso explícito a la referencia. Dos ejecuciones dan resultados idénticos (diferencia 0,0) |
| 19 | Usuarios y entrega congelada | ⏳ | `docs/protocolo_pruebas_usuarios.md` (6 tareas, medidas y criterios) y plantilla de registro. `scripts/evaluar_ciego.py` para evaluar 2026T3 cuando se publique. **Falta:** las sesiones con usuarios (14–15 dic.) y congelar la entrega |

## Resultados que hay que contar sin adornos

- **Flujos a +1/+2 trimestres:** la media de Ridge y SARIMA mejora a la referencia en el diagnóstico. Ingresos: 18,3 % frente a 23,3 % a +1T. Resueltos: 7,2 % frente a 10,9 %.
- **Flujos a +3/+4 trimestres:** los modelos con EPA elegidos en validación **empeoran** en el diagnóstico (ingresos: 31,6 % y 35,3 % frente a 23,3 %). La app lo avisa. No se ha vuelto a elegir mirando el diagnóstico.
- **Pendencia a corto plazo:** mantener el stock sigue siendo lo más preciso en 2025–2026.
- **Radar:** la dirección de la demanda es incierta en la mayoría de los casos, porque el rango de error es mayor que los umbrales.
- **Diagnóstico:** el periodo 2025–2026 ya se había inspeccionado, así que no es una prueba ciega. La primera evaluación ciega será 2026T3.

## Ampliación v3 (7/12/2026)

- [x] Extractor nacional (52 provincias, Ceuta y Melilla vía TSJ), probado con una simulación jsdom de la página del CGPJ.
- [x] Preparación de lotes con detección de territorios desconocidos y de duplicados contradictorios.
- [x] EPA de las 52 provincias.
- [x] CatBoost, ETS y ensamblado ponderado móvil; regla de selección con bootstrap.
- [x] Prueba de escala con 52 provincias sintéticas: pipeline completo en 925 s con 2 núcleos (modo rápido) y app sin errores.
- [ ] Extracción real de las 52 provincias (hay que ejecutarla en un navegador con acceso al CGPJ).
- [ ] Medir la reducción de error con datos nacionales y hacer la prueba ciega en 2026T3.
