# INV-02: procesos de empresa aprendidos

**Veredicto: NO APROBADO.** En la última reserva acierta el 91,4 % de los casos sin IA y sin ningún cambio erróneo. Faltan 3,6 puntos y cinco familias.

| Criterio | Objetivo | Medido en la reserva |
|---|---:|---:|
| Casos correctos | ≥ 95 % | 91,4 % (1.371 de 1.500) |
| Familias con al menos el 90 % | 50 de 50 | 45 de 50 |
| Cambios críticos erróneos | 0 | 0 |
| Otras redacciones entendidas (INV-02C) | ≥ 95 % | 96,2 % en desarrollo, con límite inferior del 92,1 % |
| Usos indebidos con otras redacciones | < 0,1 % | 2 de 525 en desarrollo |

Detalle: [INV-02B](../docs/protocol-inv02b.md), [INV-02C](../docs/protocol-inv02c.md) y [INV-02D](../docs/protocol-inv02d.md).

## Por qué fallan las cinco familias

- Tres, por un defecto del comparador de la prueba, descubierto después. Cuentan como fallos.
- Una, porque el asistente la resolvía con una edición simple que no se podía aprender. **Corregido:** ahora también se aprenden las peticiones de un solo paso.
- Una, porque copiar un pedido conserva vendedor y equipo y el proceso no los ponía. **Corregido:** un proceso ya puede duplicar un documento como lo hace Odoo.

Con las correcciones, cuatro de las cinco aciertan 30 de 30 con los mismos casos. La quinta acierta 30 de 30 con casos nuevos, pero con el proceso escrito a mano: falta ver si una IA lo escribe sola. Nada de esto sirve para aprobar.

## Repetición con el motor actual

Los 45 procesos que se habían aprendido, sin IA y con datos nuevos ([regress.py](../lab/regress.py)): **1.349 de 1.350**. El caso restante pide poner un precio de 29 a un producto que ya lo tiene, así que no hay nada que cambiar. Son procesos conocidos: solo demuestra que los cambios del motor no han estropeado ninguno.

En la primera pasada, `facturas_03` no llegó a aprenderse, porque la prueba confirmaba facturas desde varios procesos a la vez en la misma base y se bloqueaban al numerar. Repetida sola, 30 de 30.

## Qué falta

- Un examen con 50 familias nuevas repartidas por diez áreas. El reparto está fijado en INV-02D. Necesita que alguien lea las 50 una a una antes de ejecutar: el juez automático dejó pasar tres defectos en 22.
- El examen de otras redacciones: 5.000 negativos sin un solo fallo.
- Calendarios laborables, varias monedas y reutilizar un proceso dentro de otro no están en el lenguaje. Combinar varios procesos en un encargo nuevo sí, y se mide en [INV-07](INV-07.md).
