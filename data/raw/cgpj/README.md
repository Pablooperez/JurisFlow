# Datos brutos CGPJ

Fuente: CGPJ, "Informes por territorios sobre la actividad de los órganos judiciales",
Ficha Provincial trimestral (PDF), página "Nº de Asuntos".
URL patrón: https://www.poderjudicial.es/stfls/CGPJ/ESTADÍSTICA/RESÚMENES ESTADÍSTICOS/FICHERO/PROV-{AÑO}-19-{PROV}-{NOMBRE}-T{q}T{q}_1.0.0.pdf

Extracción: 7-dic-2026, leyendo el texto de cada PDF (fila TOTAL de cada jurisdicción y fila de Mercantil).
Cada fila = una provincia y un trimestre (datos del trimestre, no acumulados: "Trimestre q al q").

Columnas: provincia (código INE), periodo, organos, pend_ini, ingresados, resueltos, pend_fin, fecha_informe (publicación).

Huecos conocidos:
- 2019T2: el CGPJ no publica la ficha provincial de ninguna de las tres provincias (404).
- 2026T3 y 2026T4: aún no publicados a 7-dic-2026.

Totales de control (suma de organos+pend_ini+ingresados+resueltos+pend_fin):
social 4665043 · mercantil 820912 · contencioso 1188477 · civil 25252306
