---
title: JurisFlow
emoji: ⚖️
colorFrom: blue
colorTo: gray
sdk: streamlit
python_version: "3.12"
app_file: app/streamlit_app.py
pinned: false
---
# JurisFlow Justice-ML

Inteligencia predictiva para la planificación de la Justicia en España: 52 provincias, empezando por la
Comunitat Valenciana (Samsung Innovation Campus · Technology for Good).

JurisFlow anticipa los ingresos, las resoluciones y la pendencia judicial de **+1 a +4 trimestres** desde el último dato
publicado. Trabaja por provincia (las **52 provincias**, con datos reales del CGPJ y del INE extraídos el 8/12/2026) y por área (Social, Mercantil, Contencioso y Civil sin
Mercantil). Además, traduce la carga a **meses equivalentes de pendencia** y permite **simular escenarios** que no son
retroactivos.

> **Versión 2.** Incorpora los 19 puntos de la guía de corrección. Estado y evidencias: `docs/checklist_19_puntos.md`.
> La versión original está en la etiqueta git `v1-original` y en `baseline/v1_original/`.
>
> **Versión 3 (nacional).** Extractor para las 52 provincias, catálogo INE/CGPJ, CatBoost, ETS, ensamblado ponderado
> móvil y una regla de selección que solo cambia de modelo si la mejora es robusta. Detalle: `docs/version_nacional.md`.

## Puesta en marcha (Windows)

Requisito: Python 3.10 o superior; se recomienda 3.12 (https://www.python.org, marcando «Add Python to PATH»).

```bat
cd jurisflow
py -3.12 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe -m pytest -q
.\.venv\Scripts\python.exe -m streamlit run app\streamlit_app.py
```

También puedes hacer doble clic en `ejecutar_app.bat`. `requirements-lock.txt` contiene las versiones exactas con las que
se generaron los resultados.

Para recalcular todo (unos 25 minutos con 52 provincias y 2 núcleos; `set JURISFLOW_RAPIDO=1` para una prueba rápida):

```bat
set PYTHONPATH=src
python -m jurisflow.pipeline --fecha-emision 2026-12-07
```

Cada ejecución se guarda en `models/runs/<run_id>/`. Al terminar se publica en `models/` junto con `run_manifest.json`,
que contiene los hashes. Si los ficheros no pertenecen a la misma ejecución, la app se niega a arrancar.

## Estructura

```
data/raw/cgpj/         Fichas provinciales del CGPJ de las 52 provincias (2013T1–2026T2) y extracción compacta original
data/raw/ine/          EPA: tasas de paro, empleo y actividad (INE, tabla 65349)
data/raw/manifest.csv  Procedencia de cada registro (URL, página, fila, fechas y verificación)
data/processed/        Panel validado, calidad por serie y filas rechazadas
src/jurisflow/
  data.py              ETL con validaciones, Civil sin Mercantil y disponibilidad por fecha
  recuperar.py         Derivación de 2019T2 a partir de la ficha anual
  provincias.py        Catálogo de las 52 provincias (código INE, comunidad y nombres del CGPJ)
  models.py            Candidatos (Ridge, HGB, CatBoost, SARIMA, ETS, ensamblado), backtest, selección y explicación
  stock.py             Pendencia: balance con ajustes, modelo directo, persistencia y combinación
  radar.py             Señales de demanda y de pendencia, lectura conjunta y métricas
  trayectorias.py      Incertidumbre conjunta (stock, ETA y escenarios)
  simulator.py         Simulador validado, no retroactivo, con objetivos
  indicators.py        Meses equivalentes de pendencia (ETA) y tasas
  pipeline.py / report.py  Orquestación, run_id, manifiesto e informe
app/streamlit_app.py   Portada · Radar · ETA · Simulator · Explicación · Modelo y datos
models/                Resultados de la última ejecución publicada
docs/                  resultados.md, checklist, verificación, protocolo de usuarios y capturas
scripts/               Extractor nacional del CGPJ (v3), preparación de lotes, EPA, verificación y evaluación ciega
tests/                 72 tests
baseline/v1_original/  Resultados congelados de la versión 1
```

## Datos

- **CGPJ.** Se usa la fila TOTAL de cada jurisdicción y la fila de Mercantil de la página «Nº de Asuntos».
  - El TOTAL civil **incluye Mercantil** (verificado en `docs/verificacion/`), así que el área Civil se calcula como TOTAL − Mercantil.
  - Los órganos no son aditivos y no se restan.
- **2019T2.** No hay ficha trimestral (404), pero sí anual. Hasta ejecutar el extractor v2 queda como dato desconocido, nunca como cero.
- **Fechas de publicación.** Se aproximan: la del CGPJ con la fecha del informe y la de la EPA con el cierre del trimestre más 30 días.
- **Actualizar la EPA:** `python scripts/actualizar_epa.py`. Guarda la respuesta original y su SHA256.
- **Actualizar el CGPJ (52 provincias):** sigue los pasos de `docs/version_nacional.md`. En resumen: pega
  `scripts/extraer_cgpj_navegador.js` en la consola de la página de informes por territorios, ejecuta
  `await jurisflowExtraer()`, copia los CSV descargados a `data/extraccion/` y ejecuta
  `python scripts/preparar_extraccion.py` y `python scripts/verificar_extraccion.py`.

## Resultados (resumen honesto)

El detalle está en `docs/resultados.md`. La validación (2023–2024) sirve para elegir; el diagnóstico (2025–2026) ya se
había inspeccionado, así que no es una prueba ciega.

- **52 provincias (v3):** a +1 trimestre el sistema elegido en validación se equivoca un 19,4 % en ingresos y un 9,6 % en
  resueltos, frente al 26,9 % y el 14,9 % de repetir el año anterior. Es decir, un 28 % y un 36 % menos de error.
- **CatBoost** es el modelo más robusto tras la reforma de 2025 (mejor diagnóstico medio, 18,2 %), pero en validación no
  ganó y no se elige. Se decidirá con la prueba ciega de 2026T3. Detalle en `docs/version_nacional.md`.
- **Solo Comunitat Valenciana (v2):** ingresos 18,3 % frente a 23,3 % y resueltos 7,2 % frente a 10,9 % (WAPE a +1T).
- **A +3/+4 trimestres**, los modelos elegidos en validación (con EPA) empeoran tras la reforma de 2025. La app lo avisa y
  muestra la referencia.
- **La EPA** ayuda algo en Social-ingresos en validación, pero empeora después de la reforma. No se afirma causalidad.
- **Stock a corto plazo:** mantener el stock actual sigue siendo difícil de batir.
- **Radar:** en muchos casos la dirección de la demanda es incierta, y la app lo indica.
- **Evaluación ciega:** cuando se publique 2026T3, ejecuta `python scripts/evaluar_ciego.py models/runs/<run_id>`.

## Límites de uso

Sirve para planificación agregada. No predice expedientes, sentencias ni plazos individuales, y no evalúa a jueces ni al
personal. Los umbrales del Radar son supuestos del prototipo. Una señal de menor demanda no implica que sobre personal.
La utilidad práctica no está validada con usuarios profesionales (ver `docs/protocolo_pruebas_usuarios.md`).
