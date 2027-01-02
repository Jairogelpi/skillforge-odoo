# INV-07: encargos compuestos que nadie ha enseñado

**Veredicto: PARCIAL.** Con 115 encargos nuevos resuelve 112 y cuesta la mitad que el agente de referencia. Las cifras alcanzan los objetivos, pero sus márgenes de error no los garantizan.

**Hipótesis.** Con 14 procesos aprendidos por separado, SkillForge encuentra solo cuáles hacen falta, en qué orden y con qué datos.

**Cómo funciona.** Una pregunta a la IA elige los procesos y sus valores. El programa los une en uno solo, con una única aprobación: si un paso falla, no se hace nada. Una segunda pregunta comprueba que el plan es justo lo pedido. Si no lo es, sigue el asistente ([compose.py](../addons/odoo_ai_skillforge/tools/compose.py)).

## Resultado con encargos nuevos

[115 encargos](../docs/goals-inv07b.json) de 2 a 5 pasos, escritos por una IA y comprobados por otras dos **después** de fijar el motor. Una sola ejecución, con el mismo modelo en los dos casos: [SkillForge](../docs/goalsb-learned-inv07.jsonl) y [agente](../docs/goalsb-agent-inv07.jsonl).

| Criterio | Objetivo | SkillForge | Agente sin aprender |
|---|---:|---:|---:|
| Encargos resueltos | ≥ 95 % | **112 de 115 (97,4 %)** | 91 (79,1 %) |
| Límite inferior del 95 % | – | 92,6 % | 70,8 % |
| Montados sin que nadie dé los pasos | – | 103, y 102 bien | 0 |
| Coste por acierto, USD | −50 % | **0,00050 (−54 %)** | 0,00108 |
| Margen de ese ahorro | – | de 39 % a 65 % | – |
| Llamadas a la IA por encargo | – | 3,3 | 11,5 |
| Mediana de espera de la IA, segundos | – | 16,2 | 29,1 |

- **Buena parte de los fallos del agente son discutibles.** Pone la fecha de hoy en facturas en borrador, y la solución no la lleva. Sin contar esa fecha acierta 102 de 115, y el ahorro es del 48 % (de 32 % a 62 %).
- **El coste no incluye aprender los 14 procesos**: 0,0103 USD una sola vez, que se recuperan en unos 18 encargos.

**Los tres fallos:**

- Uno lo montó mal. Había una compra y un presupuesto, y el mensaje decía «confirme ese pedido». Confirmó la compra. Es un cambio equivocado con efecto, aunque la persona lo ve antes de aprobarlo. **Sin corregir.**
- Dos los hizo el asistente, que no puso la referencia en el campo esperado.

## Cómo se llegó aquí

La primera medición, con otros [111 encargos](../docs/goals-inv07.json), dio 107 aciertos, pero **ningún ahorro**: 0,00107 USD por acierto frente a 0,00104. Montaba solo 65, y los 46 restantes costaban 2,5 veces más que con el agente. Se corrigió con esos encargos a la vista:

| Causa | Cambio |
|---|---|
| La comprobación rechazaba planes buenos por el orden o las palabras | Una pregunta propia para planes de varios pasos |
| La IA tomaba «ya debería estar hecho» por una duda | Instrucciones más claras |
| Contaba mal el número del paso, o usaba el registro donde iba su nombre | Lo resuelve el programa si solo hay una posibilidad |
| Una pregunta sobre un solo dato olvidaba el resto | Si queda fuera algo escrito entre comillas, no pregunta |

Con 108 planes estropeados a propósito, la comprobación nueva no acepta ninguno. Son defectos sencillos: falta o sobra un paso, otro cliente, otra cantidad.

## Limitaciones

- Los encargos los escribe una IA y todos combinan los mismos 14 procesos.
- 52 de los 123 escritos repiten un conjunto de pasos de la primera tanda, con otra redacción.
- Se apartaron 8 antes de ejecutar: 4 contradictorios y 4 en los que «ese pedido» podía ser la venta o la compra. En la primera tanda, 4. Se publican en los mismos archivos.
