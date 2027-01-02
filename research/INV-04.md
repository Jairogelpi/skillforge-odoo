# INV-04: rendimiento generalista

**Veredicto: NO APROBADO.** En las 240 tareas de confirmación se aprueban 162, el 67,5 %, y el objetivo es el 80 %. El motor anterior aprobaba 25. Con el mismo motor nuevo, parar en el paso 16 daba 23. Frente al mismo modelo sin SkillForge, aprueba 43 tareas de desarrollo en lugar de 30 y cada acierto cuesta un 57 % menos, pero no tarda menos.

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

[Una sola ejecución](../docs/steps-inv04-confirm.csv) con el motor congelado. Como antes, `base` es la misma ejecución parada en el paso 16.

| | Motor anterior, ejecución antigua | Nuevo, 16 pasos | Nuevo, hasta 60 |
|---|---:|---:|---:|
| Tareas aprobadas de 240 | 25 | 23 | **162** |
| Puntuación media | 17,9 | 19,4 | **78,9** |
| Cuota por acierto, USD | 0,0153 | 0,0383 | **0,0097** |
| Mediana por tarea, segundos | 201 | 146 | 256 |

- El 67,5 % tiene un intervalo del 95 % entre el 61 y el 73 %: el 80 % queda fuera.
- Es menos que el 73 % de desarrollo, como se esperaba: los cambios nacieron de aquellos fallos.
- De la 2000 a la 2199 se aprueban 135 de 160. De la 2200 a la 2299, 27 de 80. Ahí está casi todo lo que falta.
- Con más pasos se ganan 140 tareas y se pierde una, la 2276.
- La 2291 cuenta como suspensa. La primera vez se cortó la conexión; al repetirla, el corrector falló con un pedido de fabricación sin fecha y no dio nota.
- La columna antigua se ejecutó en Odoo Community y con otra máquina libre, así que es solo orientativa.

Reglas incumplidas en los 77 suspensos con nota (una tarea puede incumplir varias):

| Regla | Tareas |
|---|---:|
| Material que no llega a tiempo | 25 |
| Reparación sin cerrar del todo | 22 |
| Fabricación sin material suficiente | 19 |
| Falta la referencia al documento de origen | 18 |
| Ninguna: cumple todo y el plan no es el mejor | 11 |
| Capacidad de montaje | 9 |
| Otras | 24 |

Estas 240 ya están gastadas: no sirven para aprobar otra versión del motor.

**Limitaciones.** Para entender los fallos se ha leído el corrector, que es común a las 300 tareas. Ninguna de sus reglas está en el motor, pero las mejoras siguientes nacen de estos fallos. La base es Odoo Enterprise con módulos que Odoo instala solos; la ejecución antigua fue en Community, así que sus cifras no se comparan directamente. Un control previo con tres tareas dio suspenso en blanco y 100 con la solución de referencia.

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
| DeepSeek V4.1 Flash, **el mismo modelo** | 59 | 30 | **43** | 16 / 3 (p = 0,004) |
| Claude Haiku 5.5 | 21 | 7 | **15** | 8 / 0 (p = 0,008) |
| GLM-5.3 Flash | 19 | 9 | **15** | 6 / 0 (p = 0,03) |
| GPT-5.6 Luna | 14 | 4 | **12** | 8 / 0 (p = 0,008) |
| SkillForge con Claude Haiku 5.5 | 13 | 7 | 11 | 5 / 1 (p = 0,22) |

**Con el mismo modelo y proveedor** (57 tareas con nota en los dos):

| | Sin SkillForge | Con SkillForge | Mejora, intervalo del 95 % |
|---|---:|---:|---:|
| Cuota por acierto, USD | 0,0189 | **0,0082** | 57 % [44, 68] |
| Mediana por tarea, segundos | 323 | 312 | 5 % [−20, 22] |

**Con otros modelos el ahorro no está demostrado.** DeepSeek se paga aquí con un 80 % de descuento de un proveedor. A precio de mercado, el acierto de SkillForge cuesta casi lo mismo que el de Haiku (0,041 y 0,038) y menos de la mitad que el de GLM y Luna. Haiku y Luna tardan además la tercera parte.

En las 13 tareas que terminó, SkillForge con Haiku aprueba 7 y Haiku solo, 4. Son pocas para concluir.

| Criterio | Resultado |
|---|---|
| Resolver el 80 % | **No:** 67,5 % en confirmación |
| No ser peor que el mejor agente, con 2 puntos de margen | Sí frente a los cuatro probados, en desarrollo |
| Coste por acierto, −50 % | Cuota, sí con el mismo modelo. El coste total con revisión humana no se ha medido |
| Mediana de tiempo, −40 % | **No:** sin diferencia |
| Cero regresiones críticas | Sin demostrar: una tarea de las 240 se pierde con más pasos |
| Calidad parcial no inferior | Sí: 84,7 frente a 64,3 |

**Límites.**

- SkillForge se mejoró con los fallos de estas mismas 60 tareas y los demás agentes no. La ventaja real será menor: en confirmación bajó del 73 al 67,5 %.
- Haiku, GLM, Luna y SkillForge con Haiku se cortaron al llegar a su tope de gasto, así que les faltan tareas, sobre todo largas.
- Cuando un agente deja una fabricación sin fecha, el corrector falla. Se cuenta como suspenso: 2 de DeepSeek, 3 de Haiku y 5 de GLM.
- DeepSeek perdió una tarea por un corte de conexión y no se cuenta.
- No se han probado los modelos grandes de Claude y GPT, por precio, ni la IA propia de Odoo.
