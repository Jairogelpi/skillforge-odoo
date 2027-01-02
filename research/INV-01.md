# INV-01: entender las instrucciones

**Veredicto: NO APROBADO.** El lector reconoce entre el 94,6 % y el 96,1 % de las órdenes y se equivoca en una o dos de cada mil que no lo son. Los dos límites del plan no se alcanzan y las tres últimas mejoras no han cambiado la cifra.

| Criterio | Objetivo | Última validación (3.368 frases nuevas) |
|---|---:|---:|
| Reconocimiento, límite inferior del 95 % | ≥ 95 % | 92,1 % (medido, 94,6 %) |
| Usos indebidos, límite superior | < 0,1 % | 0,33 % (4 de 3.138) |
| Escrituras críticas equivocadas | 0 | 0 |
| Propuestas equivocadas entre las propuestas | – | 0 de 1.047 en la validación anterior a las tres últimas |
| Órdenes entendidas, contando las que confirma la persona | – | 98,3 % |

La historia completa y las cifras de cada tanda están en el [protocolo](../docs/protocol-inv01c.md).

## Por qué no se ha hecho el examen de 10.000

Las tres validaciones, con 10.107 frases escritas después de congelar el lector, dan lo mismo. Un examen más gastaría los datos reservados para confirmar un suspenso. Se hará cuando una validación cumpla los dos límites.

## Qué lo impide

- **Las etiquetas.** Dos de los cuatro usos indebidos son órdenes claras que la IA escribió por error como trampas. Con ese ruido, menos del 0,1 % no se puede demostrar aunque el lector no falle.
- **El lector se ha estancado.** Corregir los fallos vistos no mejora las frases nuevas.

Un uso indebido es una propuesta que una persona ve antes de que ocurra nada.

## Lo demás medido

- 96.164 mensajes de personas a un asistente de móvil: 0 falsas activaciones. Casi todos son fáciles; los que ponen a prueba algo son 1.044.
- Buscar la ficha por su nombre: 407 de 435 órdenes resueltas y 1 propuesta equivocada ([INV-01H](../docs/protocol-inv01h.md)).
- Una pregunta dudosa sobre un solo dato ya no olvida el resto de un encargo más largo. El fallo apareció en [INV-07](INV-07.md) y tiene prueba.

## Qué falta

Órdenes reales de empleados, etiquetadas por personas. Ninguna frase medida aquí es la orden de un empleado a Odoo.
