# JurisFlow Justice-ML

Inteligencia predictiva para la planificación de la Justicia en la Comunidad Valenciana
(Samsung Innovation Campus · Technology for Good).

Anticipa ingresos, resoluciones y pendencia judicial a **+3 y +6 meses** por provincia
(Alicante, Castellón, Valencia) y área (social, mercantil, contencioso, civil), traduce la carga
a **meses equivalentes (ETA)** y permite **simular escenarios** de capacidad y demanda.

## Puesta en marcha (Windows)

Requisito: Python 3.10 o superior (https://www.python.org, marcando "Add Python to PATH").

```bat
cd jurisflow
py -m venv .venv
.venv\Scripts\activate
pip install -r requirements.txt
streamlit run app\streamlit_app.py
```

Se abrirá en el navegador (http://localhost:8501). En macOS/Linux: `python3 -m venv .venv`,
`source .venv/bin/activate` y las mismas órdenes. También puedes hacer doble clic en `ejecutar_app.bat`.

Los resultados del modelo ya vienen calculados en `models/`. Para recalcularlo todo:

```bat
set PYTHONPATH=src
python -m jurisflow.pipeline
python -m pytest
```

## Estructura

```
data/raw/cgpj/      Fichas provinciales trimestrales del CGPJ (2013T1–2026T2), una por área
data/raw/ine/       EPA: tasas de paro, empleo y actividad por provincia (INE, tabla 65349)
data/processed/     Panel trimestral limpio (lo genera el pipeline)
src/jurisflow/
  data.py           ETL: carga, rejilla regular, balance y control de calidad
  indicators.py     ETA (meses equivalentes) y tasas CGPJ
  simulator.py      Simulador de escenarios con las reglas de la guía
  models.py         Seasonal Naive, persistencia, Ridge, HGB, SARIMA y su media, con validación temporal
  radar.py          Señales de demanda y de pendencia
  pipeline.py       Orquesta todo y escribe models/ y docs/resultados.md
app/streamlit_app.py  Demo interactiva (Radar · ETA · Simulator · Modelo y datos)
models/             Métricas, previsiones e intervalos (salida del pipeline)
docs/resultados.md  Informe de resultados
scripts/            Extractor del CGPJ (navegador) y actualizador de la EPA
tests/              Tests: reproducen los ejemplos numéricos de la guía
```

## Datos

| Fuente | Contenido | Cobertura |
|---|---|---|
| CGPJ · Informes por territorios, Ficha Provincial | órganos, pendientes al inicio, ingresados, resueltos, pendientes al final | 2013T1–2026T2, 3 provincias × 4 áreas |
| INE · EPA, tabla 65349 | tasas de actividad, paro y empleo | 2012T1–2026T3 |

Huecos conocidos: el CGPJ **no publicó 2019T2** para ninguna provincia (se deja vacío, nunca como cero);
2026T3 aún no está publicado (a 7-dic-2026).

Para actualizar: `python scripts/actualizar_epa.py` (EPA) y, para el CGPJ, abrir la página de informes
por territorios, pegar `scripts/extraer_cgpj_navegador.js` en la consola y ejecutar
`await jurisflowExtraer(2013, 2026)` (instrucciones en el propio archivo).

## Resultados (resumen)

Ver `docs/resultados.md`. Con el test 2025T1–2026T2, que el modelo no vio:

- El modelo elegido en validación es la **media de Ridge (historial judicial) y SARIMA**. En el test mejora a la
  Seasonal Naive en ingresos (WAPE 16,7 % frente a 22,9 % a +3 meses) y en resoluciones (7,4 % frente a 11,2 %).
- **SARIMA** (series temporales clásicas, un modelo por serie, órdenes por AIC) supera por sí solo a Ridge en validación.
- **Añadir el paro de la EPA no mejora**: se documenta y se conserva el modelo más sencillo.
- 2025 incluye la ruptura de la **LO 1/2025** (civil: pico en 2025T1 y caída en 2025T3), que ningún modelo puede anticipar.
- En pendencia a corto plazo, mantener el stock (persistencia) sigue siendo difícil de batir.

## Límites de uso

Planificación agregada. No predice expedientes, sentencias ni plazos individuales; no evalúa a jueces
ni al personal. Las señales del Radar usan umbrales del prototipo (±5 % demanda, ±2 % pendencia), no
categorías oficiales. Una señal de mejora no es una recomendación de retirar recursos.
