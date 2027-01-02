# Protocolo de la tercera reserva del compilador (INV-02B, áreas del plan)

**Borrador.** Se cierra al congelar el motor, con sus huellas y antes de que existan las 50 familias del examen.

## Por qué hace falta otra

La [segunda reserva](protocol-inv02b.md) no cubría el reparto del plan: no tenía inventario, fabricación, recursos humanos ni proyectos. Su 91,4 % solo vale para ventas, compras, CRM, contactos, productos, facturas y cálculo. Sigue publicada y sigue sin aprobar.

## Base de datos

`forge_erp`, copia desechable de `forge` con `stock`, `mrp`, `hr`, `hr_holidays`, `project` y `hr_timesheet`. `forge` no cambia, para que los resultados anteriores se puedan repetir. Las ayudas de datos están en [flow_erp.py](../lab/flow_erp.py).

## Reparto del examen

Ventas 7, compras 6, inventario 6, contabilidad 7, fabricación 5, CRM 4, recursos humanos 3, proyectos 3, análisis 5 y procesos personalizados 4. Son 50 familias con 30 casos cada una.

Las escribe zai/glm-5.4 con [flow_writer_erp.py](../lab/flow_writer_erp.py) `final`, **después** de congelar el motor. Se pide más del doble y se toman las primeras válidas de cada área. Los motivos de descarte son los de la segunda reserva. Si un área se queda corta, se pide otra tanda solo de esa área.

## Desarrollo

22 familias de las cuatro áreas nuevas: [flow_dev_erp.py](../lab/flow_dev_erp.py) (inventario 6, recursos humanos 6, proyectos 5) y [flow_dev_mrp.py](../lab/flow_dev_mrp.py) (fabricación 5). Sirven para mejorar el motor y no demuestran nada sobre procesos nuevos. Tres se corrigieron a mano porque la petición o la solución estaban mal.

Primera medición (semilla dev-erp, 6 peticiones para aprender y 30 casos): 600 de 660 correctos, ningún cambio erróneo y 60 devueltos a la IA. Los 60 eran de inventario_05 e inventario_08 y se debían al comparador. Con él corregido, las dos dan 30 de 30. Las otras no se han repetido todas: se comprobaron 2 nuevas y 5 antiguas, 30 de 30 cada una. Es un resultado de desarrollo.

## Qué cambia en el comparador

- **Ahora compara fechas con hora (el día) y campos de selección múltiple.** Antes los ignoraba: una tarea asignada a otra persona habría contado como correcta. Ninguna petición de las reservas 2 y 2b trata de esos campos, aunque un cambio de más en ellos no se habría visto.
- De un registro creado compara cómo queda, también en lo que nadie mencionó. Antes, dejar un campo vacío y no nombrarlo contaban como distintos.
- Ignora cuatro marcas que Odoo escribe solo con la hora de la ejecución.

## Capacidades que pide el plan

Revisado leyendo el lenguaje de [flow.py](../addons/odoo_ai_skillforge/tools/flow.py) y buscando palabras en las familias existentes, no con una prueba de cada una.

| Capacidad | Estado |
|---|---|
| Condiciones anidadas, resultados intermedios, parámetros, redondeos | Las admite el lenguaje |
| Excepciones e invariantes | `need` detiene el proceso con un motivo. No hay invariantes de empresa declaradas aparte |
| Impuestos y unidades de medida | Solo como campos y con lo que calcula Odoo. No hay conversión propia |
| Fechas relativas | Sí, sumando días naturales |
| Calendarios laborables y varias monedas | **No.** Ninguna familia de desarrollo los toca |
| Reutilizar un subproceso dentro de otro | **No.** Solo se combinan órdenes de un campo |
| Compilación parcial | **No.** Un proceso se ejecuta entero o pasa a la IA |

El criterio de aprobación del plan son las 50 familias, no esta lista. Lo que falta se añadirá solo si una familia de desarrollo lo necesita.

## Límites conocidos

- Petición y solución son de un modelo. El juez automático dejó pasar tres defectos en 22 familias, así que las 50 del examen se leen una a una antes de ejecutar nada.
- No se validan traslados ni se terminan órdenes de fabricación.
- El revisor simulado no se equivoca.
