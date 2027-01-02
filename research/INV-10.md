# INV-10: economía

**Veredicto: PARCIAL.** En el trabajo diario el gasto de IA cumple los objetivos. En meses de uso, con el aprendizaje incluido, se queda en el 85 % y la meta es el 90 %. En los encargos largos no se ahorra tiempo. El tiempo humano, la amortización de la implantación y el beneficio neto no están medidos, y pesan mucho más que la IA.

**Hipótesis.** SkillForge cuesta menos de lo que ahorra, contando los fallos.

## Cómo se mide

Con datos ya publicados, sin gastar más: las 36 peticiones de [INV-03](INV-03.md), con IA y Odoo reales, y los meses simulados de [INV-06](INV-06.md). Se recalcula con [economics.py](../lab/economics.py). «Sin» es el mismo agente con las mismas herramientas y ninguna técnica de ahorro.

## Resultado

| Objetivo | Meta | Medido | |
|---|---:|---:|---|
| Ahorro de IA, trabajo generalista | ≥ 50 % | 94 % por petición [91, 97] y 96 % por acierto | Cumple en 36 peticiones |
| Ahorro de IA, planificación larga (ERP-Bench) | ≥ 50 % | 54 % por acierto [40, 66], en 57 tareas de desarrollo ([INV-04](INV-04.md)) | Sin confirmar en la reserva |
| Ahorro de IA, trabajo repetido | ≥ 90 % | 100 % con las palabras enseñadas; 96 % con otras [90, 98] | Cumple |
| Ahorro de IA en meses de uso, con el aprendizaje incluido | ≥ 90 % | 85 %, simulado. Sin lo que ya está prohibido, 93 % ([INV-06](INV-06.md)) | No cumple |
| Espera de la IA, trabajo diario | −40 % | −68 % [54, 91] | Orientativo: la máquina estaba ocupada |
| Espera de la IA, planificación larga | −40 % | −3 % [−20, +19] | No cumple |
| Tiempo humano | −50 % | – | Sin medir |
| Amortización de la implantación | ≤ 6 meses | – | Sin medir. Aprender un trabajo cuesta 0,0006 USD de IA y se recupera al primer uso |
| Beneficio económico neto | Positivo | – | Sin medir |

Por tipo de petición, 12 de cada uno:

| | Aciertos sin | Aciertos con | USD por petición, sin | USD por petición, con | Ahorro |
|---|---:|---:|---:|---:|---:|
| Repetida, con las mismas palabras | 50 % | 100 % | 0,00223 | 0 | 100 % |
| Repetida, con otras palabras | 58 % | 92 % | 0,00364 | 0,00013 | 96 % [90, 98] |
| Encargo de varios pasos | 100 % | 100 % | 0,00384 | 0,00042 | 89 % [84, 92] |
| **Todas** | **69 %** | **97 %** | **0,00324** | **0,00018** | **94 %** [91, 97] |

## Lo que estas cifras no dicen

**El ahorro de IA no es el ahorro de la empresa.** Una petición sin SkillForge cuesta 0,0032 USD de IA. Con un coste laboral supuesto de 20 USD por hora, eso son 0,6 segundos de una persona. Aunque la IA fuera gratis, el beneficio depende de cuántos minutos deja de trabajar la gente y de cuánto tarda en revisar.

Por eso no conviene vender «un 94 % de ahorro» sin decir de qué. Lo demostrado es un 94 % menos de gasto de IA, con más aciertos.

## Qué enseña el producto

| Lo que pide el plan | Dónde |
|---|---|
| Consumo real de IA y ahorro acumulado por meses | **Ahorro** |
| Ahorro de cada mecanismo | **Ahorro → Dónde se ahorra** |
| Operaciones sin IA y evolución de la autonomía | **Ahorro → Mes a mes**, «Cambios que ya sabía hacer» |
| Coste de cada cambio correcto | **Ahorro → Mes a mes**, «IA por cada cambio» |
| Coste por procedimiento, coste de aprenderlo y usos para recuperarlo | **Habilidades** |
| Tiempo de trabajo evitado | **Habilidades**, con los minutos que escribe la empresa. Sin ese dato no se enseña nada |
| Habilidades que pierden dinero | Aviso en **Ahorro** y filtro en **Habilidades** |

Con Claude, ChatGPT o Codex nadie informa a Odoo de lo que cobran. Ahí solo se cuenta lo que se pide desde el asistente propio.

## Limitaciones

- 36 peticiones de un laboratorio, con un solo modelo, que se paga con descuento. En las tareas largas el ahorro frente a otros modelos no está demostrado ([INV-04](INV-04.md)).
- El ahorro depende de cuánto se repite el trabajo. Sin nada repetido queda el de los encargos nuevos, un 89 %.
- No se ha restado el precio de SkillForge, porque no está fijado.

## Qué falta

Cronometrar el mismo trabajo a mano y con SkillForge, con empleados de verdad. Es el único dato que puede aprobar o tumbar esta investigación, y sale del piloto de [INV-12](INV-12.md).
