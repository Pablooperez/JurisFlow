# Versión 3: las 52 provincias y algoritmos nuevos

## Qué cambia

| Parte | Antes (v2) | Ahora (v3) |
|---|---|---|
| Territorio | Alicante, Castellón y Valencia, fijas en el código | Las provincias presentes en `data/raw/cgpj/`, validadas contra el catálogo de 52 (`src/jurisflow/provincias.py`) |
| Extracción CGPJ | 3 provincias | Las 17 comunidades más Ceuta y Melilla, en paralelo, con reintentos y por lotes |
| EPA | 3 provincias | Las 52 (`epa_65349.csv`) |
| Variables | Judiciales y EPA | Además, la tendencia nacional del área (mediana del crecimiento interanual de todas las provincias) |
| Modelos | Persistencia, SN, Ridge, HGB, SARIMA, media Ridge + SARIMA | Además: **CatBoost** (con provincia y área como categorías), **ETS** (Holt-Winters amortiguado) y **ensamblado ponderado** |
| Selección | El menor WAPE de validación | Por defecto el ensamblado; solo se cambia a otro modelo si lo mejora en validación con probabilidad bootstrap ≥ 90 % |
| App | Selector de provincia | Comunidad → provincia, y comparación nacional en la portada |

### Ensamblado ponderado

En cada origen se calculan los pesos (no negativos y que suman 1) con mínimos cuadrados no negativos en escala log. Solo se
usan errores de objetivos ya publicados en ese origen, y hacen falta al menos 24 filas. Entran SN, tres variantes de Ridge,
CatBoost, HGB, SARIMA y ETS. Los pesos actuales están en `models/pesos_ensamblado.csv` y en la pestaña Explicación.

### Ventanas de evaluación

- **Entrenamiento:** hasta 2020T4.
- **Interna (2021–2022):** origen de los pesos del ensamblado y nada más.
- **Validación (2023–2024):** sirve para elegir.
- **Diagnóstico (2025–2026T2):** ya se había visto, así que no es ciego.

## Datos nacionales (extraídos el 8 de diciembre de 2026)

- **CGPJ:** 3.442 fichas provinciales (trimestrales y anuales, 2013–2026T2) de las 52 provincias, cada una con su URL y su
  SHA256 en `data/raw/manifest_cgpj.csv`. Hay 198 incidencias, todas explicadas: 156 son 2026T3, 2026T4 y el anual de
  2026, que aún no se han publicado; 41 son 2019T2, que no existe como ficha trimestral; y 1 es Lleida 2019T3, que el
  CGPJ no publica.
- **2019T2:** se deriva de la ficha anual en 160 series, 44 tienen ficha propia y solo Lleida queda sin dato.
- **Comprobación cruzada:** los 636 registros de la Comunitat Valenciana coinciden exactamente con la extracción anterior,
  y el control Civil/Mercantil pasa en las 3.442 fichas (`scripts/verificar_extraccion.py`).
- **EPA:** 52 provincias, 3.068 trimestres (tabla 65349 del INE). Coincide exactamente con la EPA valenciana anterior.
- **Panel:** 208 series (52 provincias × 4 áreas), todas modelables.

## Resultados con las 52 provincias (fecha de emisión 8/12/2026)

### WAPE medio de todos los horizontes y variables

| Modelo | Validación 2023–2024 | Diagnóstico 2025–2026 |
|---|---|---|
| Media Ridge + SARIMA | **12,69 %** | 19,33 % |
| Ensamblado ponderado | 13,01 % | 19,41 % |
| Ridge (judicial) | 12,93 % | 21,13 % |
| CatBoost (judicial + nacional) | 13,76 % | **18,19 %** |
| SARIMA | 14,03 % | 19,35 % |
| ETS | 13,86 % | 20,40 % |
| Seasonal Naive (referencia) | 16,02 % | 20,91 % |

### Sistema elegido en validación frente a repetir el año anterior (WAPE de diagnóstico)

| Objetivo | Modelo elegido | Elegido | Repetir año anterior | Mejora |
|---|---|---|---|---|
| Ingresados +1T | Ensamblado ponderado | 19,4 % | 26,9 % | −28 % |
| Ingresados +2T | Ensamblado ponderado | 23,7 % | 26,9 % | −12 % |
| Resueltos +1T | Media Ridge + SARIMA | 9,6 % | 14,9 % | −36 % |
| Resueltos +2T | Media Ridge + SARIMA | 13,1 % | 14,9 % | −12 % |
| Ingresados +3/+4T | Ridge | 29,9 % / 33,6 % | 26,9 % | peor |
| Resueltos +3/+4T | Ensamblado / Ridge | 15,8 % / 16,3 % | 14,9 % | peor |

### Lectura honesta

1. **Corto plazo:** a +1 y +2 trimestres el sistema baja claramente el error respecto a repetir el año anterior. Es la
   reducción de error real que consigue la versión nacional.
2. **CatBoost:** con 17 veces más series, CatBoost es el modelo más robusto tras la reforma de 2025. Tiene el mejor
   diagnóstico medio (18,2 %) y gana en resueltos a +1, +2 y +3 trimestres. Pero en validación (2023–2024) quedó por
   detrás de Ridge y de la media Ridge + SARIMA, así que la regla no lo elige. Cambiar la selección mirando el
   diagnóstico sería hacer trampa. Lo dirá la prueba ciega de 2026T3.
3. **+3/+4 trimestres:** siguen sin batir a la referencia después de la reforma. La app lo avisa.
4. **No es comparable con la versión valenciana:** el WAPE de validación es más alto que con 3 provincias (12,7 % frente
   a 9,3 %) porque las provincias pequeñas son más ruidosas, no porque el modelo empeore.
5. **Ensamblado:** el peso se reparte sobre todo entre ETS y SARIMA en ingresos, y entre SARIMA y Ridge en resueltos.
   CatBoost recibe poco peso (0–12 %).

Las reglas de selección y los modelos se fijaron el 7 de diciembre, antes de extraer los datos nacionales. Con estos datos
no se ha cambiado nada después de ver el diagnóstico.

## Cómo extraer las 52 provincias

La forma más sencilla es `scripts/extraer_cgpj_compacto.js`. Se pega en la consola de Chrome (Ctrl+Shift+J) estando en
la página del CGPJ. Tarda unos 30 minutos y descarga un único `jurisflow_cgpj_compacto.txt`. Después se ejecuta:
`python scripts/importar_compacto.py jurisflow_cgpj_compacto.txt data/raw/ine/epa_65349_compacta_2026-12-08.txt`.

El método por lotes (por comunidades) sigue disponible:

1. **Abrir la página.** En Chrome, abre la página «Informes por territorios» del CGPJ (Estadística judicial → Datos
   por territorios).
2. **Cargar el extractor.** Pulsa F12, ve a Consola, pega el contenido de `scripts/extraer_cgpj_navegador.js` y pulsa
   Intro.
3. **Ejecutarlo.** Escribe `await jurisflowExtraer()`. Recorre todas las comunidades de 2013 a 2026 y descarga
   `jurisflow_filas_*.csv`, `jurisflow_detalle_*.csv`, `jurisflow_manifest_*.csv` (con SHA256) y, si los hay,
   `jurisflow_errores_*.csv`. Si prefieres hacerlo por partes, usa por ejemplo
   `await jurisflowExtraer({comunidades: ['01','02'], lote: 'a'})`.
4. **Preparar los datos.** Copia los CSV a `data/extraccion/` y ejecuta:
   ```bat
   python scripts\preparar_extraccion.py
   python scripts\actualizar_epa.py
   python scripts\verificar_extraccion.py
   set PYTHONPATH=src
   python -m jurisflow.pipeline --fecha-emision 2026-12-07
   ```
   `preparar_extraccion.py` se detiene ante un territorio desconocido o ante valores contradictorios entre lotes. Las
   provincias sin juzgados de lo Mercantil quedan con 0 y la marca `sin_organos=1`.

Para acelerar las pruebas: `set JURISFLOW_RAPIDO=1` (menos órdenes SARIMA y menos iteraciones de CatBoost) y
`set JURISFLOW_JOBS=4` (núcleos).
