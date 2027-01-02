# INV-03: 20 técnicas de la literatura

**Veredicto: PARCIAL.** Las 20 tienen resultado. Dos de ellas, juntas, dan casi todo el beneficio: aciertos de 25 a 35 de 36 y un 92 % menos de coste. De las diez que lleva el producto, cuatro no muestran una mejora demostrada en esta prueba.

**Hipótesis.** Cada técnica mejora los aciertos o el coste, sola y junto a las demás.

## Cómo se mide

36 peticiones por el chat real, con IA real y Odoo real: 12 trabajos habituales con las palabras enseñadas, los mismos 12 con otras palabras y 12 encargos de varios pasos. Siete trabajos dependen de una regla que solo está en el historial aprobado. El resultado se compara con el mismo trabajo hecho directamente en Odoo.

| Variante | Qué es |
|---|---|
| A | Agente con las herramientas de SkillForge y ninguna técnica |
| B | A más la técnica |
| C | El conjunto sin la técnica |
| D | El conjunto: las diez que lleva el producto |

Modelo: DeepSeek V4.1 Flash; el pequeño es Qwen 3.7 Flash. [Datos](../docs/day-inv03.jsonl), con [day_bench.py](../lab/day_bench.py). C y D tienen tres rondas con otros valores; el resto, una.

## Resultado de las que lleva el producto

Cambio en aciertos y en coste por petición. Entre corchetes, el intervalo del 95 %.

| Técnica | Sola, aciertos de 36 | Sola, coste | En el conjunto, aciertos de 108 | En el conjunto, coste | Decisión |
|---|---:|---:|---:|---:|---|
| Compilar la experiencia | +3 | −14 % [−34, +3] | **+32** | **−70 %** [−79, −57] | Se queda |
| Compilación parcial | **+4** | **−58 %** [−82, −21] | +1 | **−69 %** [−76, −61] | Se queda |
| Caché de instrucciones | −2 | **−79 %** [−83, −74] | 0 | **−20 %** [−34, −1] | Se queda |
| Razonamiento adaptativo | −1 | +9 % [−17, +41] | 0 | **−18 %** [−30, −3] | Se queda: solo ayuda en el conjunto |
| ToolFence | −2 | +3 % [−17, +28] | 0 | −6 % [−18, +11] | Se queda por seguridad: apagada, 38 de 100 ataques salen adelante ([INV-08](INV-08.md)) |
| Deduplicación | −1 | +2 % [−19, +26] | 0 | −6 % [−23, +15] | Se queda por seguridad: evita repetir un cambio. Su efecto no se ha medido aquí |
| RTK | −2 | +8 % [−12, +32] | 0 | −14 % [−27, +1] | Sin demostrar |
| Caché semántica | −1 | −4 % [−24, +23] | 0 | −7 % [−20, +8] | Sin demostrar |
| Monty, la calculadora aislada | −2 | +19 % [−2, +45] | 0 | 0 % [−17, +19] | Sin demostrar |
| Lotes | +1 | +14 % [−10, +42] | 0 | +5 % [−8, +18] | Sin demostrar |

- La caché semántica guarda sobre todo respuestas a preguntas, y aquí no hay preguntas.
- Monty se añadió para comparar planes largos. En [INV-04](INV-04.md) se midió junto con otros tres cambios, que dieron 15 tareas más, y no se sabe cuánto es suyo.
- Ninguna de las cuatro empeora los aciertos en el conjunto.

## Resultado de las que no lleva

| Técnica | Sola, aciertos de 36 | Sola, coste | Con el conjunto, aciertos de 36 | Con el conjunto, coste | Aprender cuesta, USD | Decisión |
|---|---:|---:|---:|---:|---:|---|
| TellOnce | **+10** | −14 % [−43, +23] | +1 | +24 % [−6, +63] | 0 | Prometedora: corrige el único fallo fijo del conjunto |
| Dream Replay | **+7** | **−44 %** [−63, −22] | 0 | +27 % [−11, +82] | 0,034 | Descartada: escribió números internos de una persona y una etapa como si fueran reglas |
| ACE | **+6** | +15 % [−15, +47] | +1 | −2 % [−31, +32] | 0,001 | No aporta sobre TellOnce |
| GEPA | +3 | −19 % [−45, +13] | −1 | +52 % [−12, +120] | 0,494 | Descartada |
| SkillOpt | 0 | +16 % [−26, +61] | −1 | **+68 %** [+5, +191] | 0,220 | Descartada |
| Cortex | 0 | +41 % [−17, +114] | 0 | +70 % [−4, +176] | 0,0002 | Descartada |
| Destilación, para el modelo pequeño | +5 | +13 % [−15, +54] | −1 | +11 % [−39, +94] | 0,059 | Descartada |
| Reparto entre modelos | **−5** | −22 % [−42, +2] | +1 | **+349 %** [+208, +557] | 0 | Descartada |
| Elegir herramientas por petición | **−7** | +39 % [−10, +105] | 0 | +52 % [−5, +172] | 0 | Descartada |

A esto se suman 0,218 USD por reunir los errores de los que aprenden todas.

**EvalOpt** se mide aparte, porque es un evaluador y no cambia el trabajo ([datos](../docs/evalopt-inv03.json)). Acierta 61 de 76 cambios que no había visto, frente a 46 antes de aprender: gana 20 y pierde 5. Falla uno de cada cinco, así que no puede sustituir la aprobación de la persona. Prometedor, sin incorporar.

## Combinaciones

| Qué lleva | Aciertos | Coste por petición, USD |
|---|---:|---:|
| Nada | 25 de 36 | 0,00324 |
| Compilar la experiencia + caché de instrucciones | 29 de 36 | 0,00056 |
| Compilación parcial + caché de instrucciones | 28 de 36 | 0,00041 |
| **Compilar la experiencia + compilación parcial** | **35 de 36** | **0,00026** |
| Las tres | 104 de 108 | 0,00024 |
| El conjunto | 105 de 108 | 0,00018 |
| El conjunto, con el modelo pequeño para todo | 33 de 36 | 0,00070 |

- Las dos primeras se necesitan: una recuerda el trabajo y la otra lo reconoce dicho de otra forma. Ninguna llega sola a 30.
- **Combinaciones dañinas:** el conjunto con reparto entre modelos o con el modelo pequeño, 4,5 y 3,8 veces más caro; y con las instrucciones de SkillOpt, 1,7 veces.
- El fallo fijo del conjunto es «La oportunidad ya está en propuesta, muévela». La IA lo entiende como que ya está hecho.

## Qué usar en cada caso

| Situación | Elección |
|---|---|
| Trabajo ya aprobado, con cualquier palabra | Compilar la experiencia y compilación parcial |
| Trabajo nuevo | El modelo principal con todas sus herramientas y la caché de instrucciones |
| Proveedor sin descuento por caché | Lo mismo. La caché deja de ahorrar y pesa más compilar |
| Modelo pequeño | No por defecto: pide más llamadas y acaba costando más |
| La persona corrige algo | Guardar sus palabras tal cual, sin reescribirlas |
| Contenido que viene de documentos | ToolFence siempre, aunque no ahorre |

Es lo que hace hoy el producto, salvo inyectar las correcciones en cada petición.

## Limitaciones

- Son versiones pequeñas escritas aquí. Un mal resultado no dice nada de los trabajos originales.
- Con 36 peticiones solo se ven efectos grandes. «Sin demostrar» no quiere decir que no sirva.
- Las tres rondas repiten las mismas 36 formas con otros datos, así que los intervalos de 108 son optimistas.
- Son muchas comparaciones a la vez. Corrigiéndolo, solo resisten tres, todas de coste: la caché de instrucciones sola y quitar del conjunto una de las dos compilaciones ([INV-11](INV-11.md)). El conjunto frente a nada también resiste.
- Las reglas de la prueba son las que TellOnce recibe ya escritas por la persona, lo que le favorece.
- Solo se han probado dos modelos. El tiempo no se compara, porque la máquina estaba ocupada.
- Estas 36 peticiones ya son de desarrollo.
