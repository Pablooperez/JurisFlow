# Protocolo de pruebas con usuarios (punto 19)

**Objetivo:** comprobar si personas que planifican recursos judiciales entienden y usan bien JurisFlow. No se mide si les gusta, sino si interpretan correctamente lo que ven.

## Participantes

- Unas 5 personas. Lo ideal: profesionales jurídicos, personal de la Administración de Justicia o de planificación.
- Si son estudiantes u otras personas, se declaran como **usuarios sustitutos**. En ese caso, la memoria debe decir que la utilidad institucional sigue sin validar.
- No se recogen datos personales ni información de expedientes. Cada participante se identifica solo como P1…P5 y con su perfil (por ejemplo, «abogada laboralista» o «estudiante de Derecho»).

## Preparación (5 minutos por sesión)

1. Abrir la app con la ejecución congelada para la entrega (anotar el `run_id` de la barra lateral).
2. Explicar en una frase qué es: «Una herramienta que anticipa cuántos asuntos entrarán y saldrán en los juzgados y cuánta carga se acumulará».
3. No explicar las pantallas. Pedir que piense en voz alta.

## Tareas (unos 20 minutos)

| # | Tarea | Respuesta correcta | Error crítico |
|---|---|---|---|
| T1 | «¿Qué provincia tiene más riesgo de acumular atraso en Social en el próximo trimestre completo?» | La de mayor aumento de presión en la portada, según los pendientes por órgano y el ETA | Elegir por volumen absoluto sin mirar la escala |
| T2 | «Busca un caso en el que entren menos asuntos pero la carga siga siendo alta o creciendo» | Una fila con demanda en descenso y pendencia en aumento o con ETA alto | Concluir que «sobra personal» |
| T3 | «¿Para qué trimestre es cada previsión? ¿Cuál es una previsión de verdad?» | Distingue el nowcast (terminado sin publicar), el trimestre en curso y los futuros | Creer que +3 meses son tres meses desde hoy |
| T4 | «En el Simulator, compara subir la capacidad un 15 % con bajar las entradas un 10 %. ¿Cuál reduce más el stock?» | Lee la tabla y la diferencia, y menciona el rango | Interpretar el % como número de jueces |
| T5 | «¿Qué tan segura es la previsión de demanda en tu provincia?» | Menciona el rango del 80 % o la confianza baja | Tomar la cifra central como segura |
| T6 | «¿Puedes usar esto para saber cuándo se resolverá tu caso?» | No: es carga agregada | Responder que sí |

## Medidas

Para cada participante y tarea se anota:

- **Acierto de interpretación:** sí / parcial / no.
- **Tiempo** en segundos.
- **Error crítico:** sí / no (columna de la tabla anterior).
- **Utilidad percibida** al final, de 1 a 5: «¿Usaría esta información para planificar?».
- **Comentario libre**, sin datos personales.

Plantilla de registro: `docs/registro_pruebas_usuarios.csv`.

## Criterios

- **Problema de comprensión:** cualquier tarea con 2 o más errores críticos. Se corrige antes del 18 de diciembre y se documenta el cambio.
- **Si no hay usuarios profesionales:** la memoria lo declara explícitamente.

## Calendario

- 14–15 dic.: sesiones.
- 16–17 dic.: correcciones.
- 18 dic.: resultados en la memoria, positivos y negativos.
