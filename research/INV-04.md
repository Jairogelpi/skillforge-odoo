# INV-04: rendimiento generalista

**Veredicto: NO APROBADO.** En las 240 tareas de confirmación se aprueban 174, el 72,5 %, y el objetivo es el 80 %. El motor anterior aprobaba 25. Con el mismo motor nuevo, parar en el paso 16 daba 28. Frente al mismo modelo sin SkillForge, aprueba 43 tareas de desarrollo en lugar de 31 y cada acierto cuesta un 54 % menos, pero no tarda menos.

## INV-04A. Por qué fallan

Datos: [las 600 ejecuciones](../docs/erp_bench.csv) de las 300 tareas con el límite de 16 pasos.

| | Base | Con mejoras |
|---|---:|---:|
| Tareas suspendidas | 269 | 268 |
| De ellas, con los 16 pasos agotados | 269 | 267 |
| De ellas, con 0 puntos | 140 | 184 |
| Tareas aprobadas | 31 | 32 |
| De ellas, con los 16 pasos agotados | 13 | 11 |

- Las 257 tareas que suspenden ambas variantes agotaron los pasos con la base, y 256 también con las mejoras.
- De la 2100 a la 2249 no aprueba ninguna. Los aciertos están en 2000-2099 y 2250-2299.

**Qué no se sabe.** El límite está presente en casi todos los fallos, pero eso no demuestra que sin él se aprobara. Los detalles de cada conversación no se conservaron, así que los fallos no se pueden repartir entre las otras nueve causas del plan. Se clasificarán en la próxima ejecución, que guardará las llamadas completas.

## INV-04B. Cambios del motor

| Cambio | Estado |
|---|---|
| Presupuesto de pasos según el avance: 16, y hasta 60 mientras alguno de los últimos 4 obtenga algo nuevo | **Medido: de 3 a 29 de 60** |
| Detección de bucles: repetir lo mismo o fallar no cuenta como avance | Hecho, con prueba. Efecto sin medir |
| Consultas que suman, operaciones por lotes y transacciones con varios pasos | Ya existían: `summarize`, `update` y `flow` |
| Comprobación final de cada condición en los encargos con tres cambios o más | **Medido con las tres siguientes: de 29 a 44 de 60** |
| Un campo que no existe devuelve los parecidos | Medido junto con la anterior |
| Calculadora aislada (Monty) para comparar planes | Medido junto con las anteriores |
| Botones que abren una ventana, como las facturas de anticipo | Medido junto con las anteriores |
| Botones repetidos con distintas condiciones: solo se miraba la última | Error anterior, corregido con prueba |
| Planificación, objetivos intermedios y replanificación | Sin hacer. Solo si la medición lo justifica |

**Riesgo.** Una petición puede costar ahora hasta 60 llamadas en lugar de 16. Sigue vigente el límite mensual de gasto.

### Resultado de los pasos

60 tareas de desarrollo, [una ejecución por tarea](../docs/steps-inv04.csv) puntuada tras el paso 16 y al final, así que la diferencia se debe solo a los pasos. En el archivo, `base` es el paso 16 e `improved` el final. Se ejecutó con [steps_bench.py](../lab/steps_bench.py).

| | 16 pasos | Hasta 60 |
|---|---:|---:|
| Tareas aprobadas | 3 | **29** |
| Puntuación media | 12,3 | 69,0 |
| Cuota por acierto, USD | 0,0616 | **0,0125** |
| Mediana por tarea, segundos | 109 | **253** |

- El aumento es de 43 puntos (intervalo del 95 %, de 30 a 55). Ninguna tarea aprobada en el paso 16 se pierde después.
- El tiempo empeora: la mediana es 2,3 veces mayor. El 77 % de lo que escribe el modelo es razonamiento.
- Solo una de las 60 agotó los 60 pasos.
- El agente no sabía en el paso 16 que iba a tener más, ni que se le puntuaba ahí. Con un límite anunciado podría repartirse el trabajo de otro modo.

**Causas de los 31 suspensos**, por las reglas incumplidas:

| Causa | Tareas |
|---|---:|
| Fechas y orden entre compras, fabricación y entregas | 12 |
| Solo la referencia al documento de origen | 5 |
| Plan que cumple todo y no es el mejor | 5 |
| Reparación sin cerrar del todo | 5 |
| Facturas de anticipo: el agente no podía abrir esa ventana de Odoo | 3 |
| Capacidad de montaje | 1 |

### Resultado de la comprobación final y las herramientas nuevas

Las mismas 60 tareas, el mismo modelo y [una ejecución por tarea](../docs/steps-inv04c.csv). `base` es el motor anterior, con hasta 60 pasos, e `improved` el nuevo.

| | Motor anterior | Motor nuevo |
|---|---:|---:|
| Tareas aprobadas | 29 | **44** |
| Puntuación media | 69,0 | **84,9** |
| Cuota por acierto, USD | 0,0125 | **0,0082** |
| Mediana por tarea, segundos | 253 | 312 |

- Gana 15 tareas y no pierde ninguna. La mejora es de 25 puntos (intervalo del 95 %, de 15 a 37).
- Una medición anterior de estos cambios dio 31 frente a 29, sin diferencia demostrada. Dos errores anulaban la comprobación final: no llegaba a pedirse en muchos casos, y el límite de escritura cortaba las respuestas largas. Al corregirlos se obtuvo este resultado.
- El tiempo empeora un 23 %, pero la máquina estaba ejecutando otras pruebas, así que esa cifra es poco fiable.
- Los cuatro cambios se midieron juntos. No se sabe cuánto aporta cada uno.
- Dos tareas se repitieron porque se cortó la conexión con el modelo, no por su resultado.

**Causas de los 16 suspensos:**

| Causa | Tareas |
|---|---:|
| Fechas y material que no llega a tiempo | 4 |
| Reparación sin cerrar del todo; en dos también falla la capacidad | 4 |
| Plan que cumple todo y no es el mejor, o falta una referencia al origen | 6 |
| Solo la capacidad de montaje | 2 |

### Pedir más razonamiento al modelo

Las mismas tareas con el ajuste de razonamiento alto ([datos](../docs/steps-inv04-high.csv), 59 de las 60). **Descartado:** aprueba 37 frente a 43, gana 2 tareas y pierde 8, y cuesta un 11 % más. La diferencia no está demostrada (p = 0,11). El modelo solo razonó un 12 % más.

Las dos ejecuciones usan el mismo motor, así que parte de la diferencia puede ser azar. Por eso las 44 aprobadas de arriba pueden ser optimistas.

### Confirmación: las 240 tareas reservadas

[Los datos](../docs/steps-inv04-confirm.csv) son del motor congelado. Como antes, `base` es la misma ejecución parada en el paso 16.

**Corrección.** Primero se publicó un 67,5 %, 162 tareas. Era un error de la medición: los ocho procesos compartían el archivo en el que el corrector apunta los documentos de las reparaciones, y se lo pisaban. Suspendieron las 22 reparaciones con nota, y otra no tuvo nota. Se arregló y se repitieron las 28 reparaciones del banco, no solo las suspensas, con el mismo motor. Las 23 que son de confirmación sustituyen a las antiguas.

| | Motor anterior, ejecución antigua | Nuevo, 16 pasos | Nuevo, hasta 60 |
|---|---:|---:|---:|
| Tareas aprobadas de 240 | 25 | 28 | **174** |
| Puntuación media | 17,9 | 22,1 | **85,4** |
| Cuota por acierto, USD | 0,0153 | 0,0314 | **0,0092** |
| Mediana por tarea, segundos | 201 | 145 | 256 |

- El 72,5 % tiene un intervalo del 95 % entre el 66,5 y el 77,8 %: el 80 % queda fuera.
- De la 2000 a la 2199 se aprueban 135 de 160. De la 2200 a la 2299, 39 de 80.
- Con más pasos se ganan 146 tareas y no se pierde ninguna.
- La columna antigua se ejecutó en Odoo Community y con otra máquina libre, así que es solo orientativa.

Reglas incumplidas en los 66 suspensos (una tarea puede incumplir varias):

| Regla | Tareas |
|---|---:|
| Material que no llega a tiempo | 29 |
| Fabricación sin material suficiente | 19 |
| Documento de origen que falta o no cuadra en cantidad | 19 |
| Ninguna: cumple todo y el plan no es el mejor | 13 |
| Capacidad de montaje | 8 |
| Otras | 37 |

Estas 240 ya están gastadas: no sirven para aprobar otra versión del motor.

El mismo error de medición está en las tablas anteriores de desarrollo y en la comparación con otros agentes: afecta a 5 de las 60 tareas, en los dos lados. Al repetirlas, SkillForge aprueba 1 de las 5, las mismas que antes, así que sus 44 de 60 no cambian.

### Cambio posterior: comprobar fechas y cantidades sin IA

Antes de acabar una tarea larga, el motor lee en Odoo las ventas, compras y fabricaciones y le dice a la IA qué no encaja ([supply.py](../addons/odoo_ai_skillforge/tools/supply.py)). Nace de estos fallos. **Su efecto en las tareas aprobadas no se ha medido.**

Con 15 tareas que no se usaron para ajustarlo ([prueba](../lab/supply_bench.py), sin IA):

| Plan | Resultado |
|---|---|
| El de referencia, correcto | Calla en 15 de 15 |
| Estropeado a propósito y suspenso | Avisa en 62 de 63 |

El que se le escapa supera el máximo que vende un proveedor, que en estas tareas solo está escrito en una nota. Estropear un documento es más fácil de ver que los fallos reales de una IA.

**Limitaciones.** Para entender los fallos se ha leído el corrector, que es común a las 300 tareas. Ninguna de sus reglas está en el motor, pero las mejoras siguientes nacen de estos fallos. La base es Odoo Enterprise con módulos que Odoo instala solos; la ejecución antigua fue en Community, así que sus cifras no se comparan directamente. Un control previo con tres tareas dio suspenso en blanco y 100 con la solución de referencia.

### Por qué 44 de las 240 tareas casi no se podían resolver

Descubierto después de la confirmación. El corrector usa datos que no están ni en Odoo ni en el texto: cuántos minutos tarda un producto en el centro de trabajo alternativo y qué productos no se pueden hacer en un centro que Odoo ofrece.

| Tareas de confirmación | Aprobadas |
|---|---:|
| Con todos los datos a la vista | 166 de 196 (84,7 %) |
| Con algún dato oculto | 8 de 44 |

**El resultado oficial sigue siendo el 72,5 %.** Este reparto se hizo después de ver los fallos, así que no aprueba nada. Para el próximo examen, [exam.py](../lab/exam.py) crea tareas nuevas con el generador del propio banco y escribe esos datos en las notas de cada centro. El corrector no cambia.

### Ensayo con 58 tareas nuevas, incompleto

Con el motor que ya comprueba fechas y cantidades, y los datos ocultos a la vista: 42 aprobadas de 49 terminadas, el 85,7 % (intervalo del 95 %, de 73,3 a 92,9), con 0,0078 USD por acierto y 220 s de mediana. Otras 8 se cortaron al agotarse la cuota y 1 por un corte de conexión. Es desarrollo, y el motor anterior no se ha medido con ellas, así que no se sabe cuánto se debe al motor y cuánto a los datos. En 5 de los 7 suspensos, el plan cumplía todo y no era el mejor.

### Cambio posterior: el plan más barato se calcula, no se razona

La herramienta [cheapest_plan](../addons/odoo_ai_skillforge/tools/cheapest.py) recibe lo que hace falta, las ofertas, las formas de fabricar y los límites, y devuelve el plan óptimo con un optimizador exacto (CP-SAT, de OR-Tools). Admite mínimos y máximos por proveedor, fechas, piezas compartidas, capacidad, margen mínimo y prioridad al menor número de proveedores.

| Comprobación, sin IA | Resultado |
|---|---|
| Problemas pequeños al azar, frente a probar todas las combinaciones | 5.262 de 5.262 |
| Tareas del banco de los dos tipos que admite, frente a su óptimo ([prueba](../lab/cheapest_bench.py)) | 80 de 80, en 1,3 s como máximo |

- La primera versión daba en 2 de las 40 primeras tareas un plan más barato de lo permitido, porque no admitía un margen mínimo. Se añadió y las otras 40, de otra semilla, salieron bien a la primera.
- **Mide el cálculo, no a la IA.** No se sabe si la IA lo usará cuando conviene, ni si le dará todos los datos. Falta medirlo.
- No cubre cambiar un plan ya en marcha con las mínimas alteraciones ni reservar capacidad.
- Necesita `ortools`, que es opcional. Sin él, la herramienta no aparece.

## Protocolo, fijado antes de medir

1. **Desarrollo:** las tareas cuyo número acaba en 0 o 5, 60 en total. Son las únicas cuyos fallos se leen.
2. **Confirmación:** las otras 240, una sola vez, con el motor congelado. Ya se ejecutaron con el motor anterior y su resumen se ha visto, así que no son tareas inéditas.
3. **Variantes:** 16 pasos y pasos según el avance, con el mismo modelo, herramientas y tareas. *Cambio antes de ejecutar: una sola ejecución puntuada dos veces, que cuesta la mitad y quita el azar del modelo.* Cada cambio posterior se compara con el anterior.
4. **Medidas:** tareas aprobadas, puntuación parcial, coste por acierto, mediana de tiempo y causa de cada fallo de desarrollo.
5. **Se conserva un cambio** si aprueba más tareas sin empeorar el coste por acierto, o si cubre un requisito esencial.

## INV-04C. Comparación con otros agentes

Las mismas tareas de desarrollo ([datos](../docs/agents-inv04.csv)). Los agentes sin SkillForge tienen una sola herramienta, que llama a cualquier método de Odoo, con las mismas 60 llamadas como máximo. Cada fila compara solo las tareas que terminó ese agente.

| Agente | Tareas | Aprueba | SkillForge con DeepSeek, en las mismas | Gana / pierde SkillForge |
|---|---:|---:|---:|---:|
| DeepSeek V4.1 Flash, **el mismo modelo** | 59 | 31 | **43** | 16 / 4 (p = 0,01) |
| Claude Haiku 5.5 | 18 | 7 | **14** | 7 / 0 (p = 0,02) |
| GLM-5.3 Flash | 17 | 9 | **14** | 5 / 0 (p = 0,06) |
| GPT-5.6 Luna | 13 | 4 | **11** | 7 / 0 (p = 0,02) |
| SkillForge con Claude Haiku 5.5 | 12 | 7 | 10 | 4 / 1 (p = 0,38) |

**Con el mismo modelo y proveedor** (57 tareas con nota en los dos):

| | Sin SkillForge | Con SkillForge | Mejora, intervalo del 95 % |
|---|---:|---:|---:|
| Cuota por acierto, USD | 0,0182 | **0,0083** | 54 % [40, 66] |
| Mediana por tarea, segundos | 323 | 312 | 3 % [−19, 20] |

**Con otros modelos el ahorro no está demostrado.** DeepSeek se paga aquí con un 80 % de descuento de un proveedor. A precio de mercado, el acierto de SkillForge cuesta algo más que el de Haiku (0,039 y 0,032) y alrededor de la mitad que el de GLM y Luna. Haiku y Luna tardan además la tercera parte.

En las 12 tareas que terminó, SkillForge con Haiku aprueba 7 y Haiku solo, 4. Son pocas para concluir.

| Criterio | Resultado |
|---|---|
| Resolver el 80 % | **No:** 72,5 % en confirmación |
| No ser peor que el mejor agente, con 2 puntos de margen | Sí frente a los cuatro probados, en desarrollo |
| Coste por acierto, −50 % | Cuota, sí con el mismo modelo. El coste total con revisión humana no se ha medido |
| Mediana de tiempo, −40 % | **No:** sin diferencia |
| Cero regresiones críticas | Sin demostrar: con más pasos no se pierde ninguna de las 240, pero no mide daños en Odoo |
| Calidad parcial no inferior | Sí: 87,5 frente a 68,4 |

**Límites.**

- Las cinco reparaciones se repitieron con DeepSeek, en los dos lados, tras corregir la medición. Con los otros modelos se han quitado, porque no se repitieron.
- SkillForge se mejoró con los fallos de estas mismas 60 tareas y los demás agentes no. La ventaja real será probablemente menor.
- Haiku, GLM, Luna y SkillForge con Haiku se cortaron al llegar a su tope de gasto, así que les faltan tareas, sobre todo largas.
- Cuando un agente deja una fabricación sin fecha, el corrector falla. Se cuenta como suspenso: 2 de DeepSeek, 3 de Haiku y 5 de GLM.
- DeepSeek perdió una tarea por un corte de conexión y no se cuenta.
- No se han probado los modelos grandes de Claude y GPT, por precio, ni la IA propia de Odoo.
