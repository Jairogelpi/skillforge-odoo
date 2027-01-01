# Protocolo y resultado de la prueba reservada de INV-02

## Resultado: no aprobada

Ejecutada una vez el 1 de enero de 2027 con los archivos de las huellas. [Datos completos](reserved-inv02.jsonl).

| Criterio | Resultado | Objetivo | |
|---|---:|---:|---|
| Casos correctos sin IA | 1.263/1.500 (84,2 %) | ≥ 95 % | No cumple |
| Familias con al menos un 90 % | 42/50 | 50/50 | No cumple |

Las 42 familias aprendidas acertaron los 30 casos. Ningún caso ejecutó un cambio distinto del esperado. Los 237 restantes volvieron a la IA. En 33 familias bastaron 3 peticiones resueltas por la IA. El aprendizaje de las 50 familias hizo 753 llamadas y consumió 0,039 USD de cuota. Ninguno de los 1.500 casos llamó a una IA.

Las ocho familias que fallaron:

| Familia | Causa |
|---|---|
| f01, f04 (facturas desde un pedido o una compra) | Dos procesos equivalentes se consideraban distintos si uno escribía un valor por defecto. Además, la IA añade a veces datos no pedidos, como el origen o la fecha |
| f02 (confirmar facturas) | El mismo botón deja un rastro distinto en cada ensayo |
| k07 (mejores clientes) | Un rechazo de un proceso mal escrito borraba también la evidencia de los correctos |
| c08 (repartir en N) | No se podía repetir N veces |
| t01 (actividades) | No había un paso para ello, como se anunciaba |
| a01 (códigos de producto) | La IA escribió en la plantilla y la referencia en la variante. El comparador los cuenta como distintos |
| c05 (oportunidad por empresa) | Defecto de la prueba: los contactos creados no quedaban marcados como empresa en Odoo 20, así que no había ninguna. Se mantiene como fallo |

Después se corrigieron las causas del motor y se repitieron siete de ellas, sin c05. Cinco llegaron a 30/30 y dos, c08 y f01, siguen sin aprenderse. Es una medida de desarrollo. **Estas 50 familias ya no sirven para certificar otra versión.** Hace falta otra reserva.

## Protocolo fijado antes de la prueba

Fijado antes de ejecutar el sistema con cualquiera de las 50 familias. Se ejecuta una vez. Lo que salga se publica.

## Qué se mide

Si SkillForge aprende un proceso completo a partir de peticiones aprobadas y después lo repite con datos nuevos **sin llamar a ninguna IA**.

- 50 familias de [flow_reserved.py](../lab/flow_reserved.py): ventas, compras, CRM, contactos, productos, facturas y una actividad. Ninguna se usó para desarrollar. Las 16 de desarrollo están en [flow_families.py](../lab/flow_families.py).
- Cada familia recibe como máximo 6 peticiones por el chat real de Odoo 20 Enterprise. Un revisor simulado aprueba solo si todo lo que cambió coincide con una solución escrita aparte con el ORM. Si no, rechaza.
- Después, 30 casos nuevos por familia, con otros registros, cantidades y condiciones. Cada uno se acepta de verdad, se compara y se deshace.
- Modelo: deepseek/deepseek-v4.1-flash-1214 con razonamiento bajo. Semilla: reserva-1.

## Criterios, del plan de INV-02

1. Al menos el 95 % de los 1.500 casos correctos.
2. Ninguna familia por debajo del 90 %.

Un caso devuelto a la IA cuenta como no resuelto. Se informa aparte de los casos erróneos, que son cambios ejecutados distintos de los esperados.

## Límites conocidos antes de empezar

- Las familias y las soluciones las ha escrito la misma IA que escribió el motor. No es una auditoría independiente.
- Dentro de cada familia la redacción es fija y cambian los valores. Mide procesos, no comprensión de paráfrasis. Eso es INV-01.
- No hay un paso para programar actividades. Se incluye una familia que lo necesita (t01_activity) y se espera que falle. Con ella sola, el criterio 2 ya no se cumpliría.
- El revisor simulado no se equivoca. Una persona sí puede hacerlo.
- Antes de la prueba se ejecutaron solo las soluciones de referencia, para comprobar que funcionan. Después se corrigió el banco: no compara horas, y una familia que a veces no cambiaba nada usa otras fechas.

## Huellas SHA-256 al fijarlo

Son las de la copia de trabajo usada en la prueba. El motor publicado incluye las correcciones posteriores, así que sus huellas no coinciden. Las familias reservadas no han cambiado.

```
d2028ebc6cf9fd760b6fc56fd52193d19a0a8ba7745928b9f8fc308ca2086944 *addons/odoo_ai_skillforge/tools/flow.py
9bfa46c2a5b1fc67fd77a6c36a19cea1db4540e0f91b01309d6acba83ec70f58 *addons/odoo_ai_skillforge/models/skillforge_flow.py
a593087d4816a7dff2e306f8144e3edd2250d30a7f26b5a897e2de773998269b *addons/odoo_ai_skillforge/models/skillforge_chat.py
c4b4f9feeee354b66936e4a9aca7a0e5819f389cfa5e090466307c85bd628de3 *addons/odoo_ai_skillforge/models/skillforge_tools.py
4ba3d9e7e493361a0b4dff25162952e5714978e135be11eef83a909624c06799 *lab/flow_reserved.py
81509b10b98e3568a85206728c0c3d2e27b49e1d4f5ea64b8b83d8cc00001912 *lab/flow_odoo.py
df069adb6ff75c25fa6201c1530b70204ceebf6ae801f75836743271e84af2e1 *lab/flow_bench.py
```
