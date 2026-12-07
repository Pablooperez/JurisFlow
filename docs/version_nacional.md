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

## Resultados honestos (datos reales de la Comunitat Valenciana)

### WAPE medio de todos los horizontes y variables

| Modelo | Validación | Diagnóstico |
|---|---|---|
| Ridge (judicial) | 9,25 % | 17,36 % |
| CatBoost (judicial + nacional) | 9,29 % | 17,77 % |
| Media Ridge + SARIMA (v2) | 9,29 % | **15,76 %** |
| Ensamblado ponderado | 10,05 % | 17,06 % |
| SARIMA | 10,77 % | 15,84 % |
| ETS | 10,78 % | 17,55 % |
| Seasonal Naive | 11,25 % | 17,13 % |

### Modelo elegido frente a referencias (WAPE de diagnóstico)

| Objetivo | Elegido | WAPE elegido | SN | Media v2 |
|---|---|---|---|---|
| Ingresados +1T | Ensamblado | 19,1 % | 23,3 % | 18,3 % |
| Ingresados +2T | Ensamblado | 22,4 % | 23,3 % | 20,0 % |
| Resueltos +1T | Ensamblado | 7,2 % | 10,9 % | 7,2 % |
| Resueltos +2T | Ensamblado | 9,3 % | 10,9 % | 9,0 % |

**Conclusión.** Con tres provincias (12 series), los algoritmos nuevos no reducen el error respecto a la v2. CatBoost
empata con Ridge en validación, y ningún modelo nuevo mejora en el diagnóstico a la media Ridge + SARIMA. No se ha ajustado
nada usando el diagnóstico para cambiar este resultado. La regla de selección, el ensamblado y los modelos nuevos se
añadieron el 7 de diciembre de 2026, después de ver el diagnóstico de la v2, y así consta en el informe. Por eso la prueba
ciega válida es 2026T3 (`scripts/evaluar_ciego.py`).

Los modelos globales (CatBoost, Ridge, HGB) y la variable nacional deberían aprovechar 17 veces más series. Eso solo se
podrá medir cuando se ejecute la extracción nacional.

### Prueba de escala

`scripts/generar_datos_sinteticos.py` crea 52 provincias **inventadas** a partir de las series valencianas, solo para
comprobar que el pipeline funciona con unas 200 series y cuánto tarda. Sus métricas no significan nada.

## Cómo extraer las 52 provincias

El servidor del CGPJ no es accesible desde el entorno donde se desarrolló el proyecto. Hay que ejecutarlo en tu ordenador.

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
