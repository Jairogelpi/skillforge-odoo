# Protocolo de comprensión con frases de personas (INV-01H)

**Borrador escrito el 1 de enero de 2027, antes de pasar ninguna nota por el motor.** Se cierra con las huellas del motor y de la reserva, antes del examen.

## De dónde salen las frases

Notas públicas de [OpenStreetMap](https://wiki.openstreetmap.org/wiki/Notes) en español. En ellas la gente avisa de que un dato de un sitio está mal y suele decir el correcto. Solo se usan las abiertas **antes del 29 de noviembre de 2022**, el día anterior a la salida de ChatGPT. Las recoge [notes.py](../lab/notes.py) con búsquedas fijas.

Se quitan los añadidos automáticos de las aplicaciones de móvil, las repetidas, las que llevan enlaces y las de más de 300 caracteres. El resto del texto no se toca.

Contienen nombres y teléfonos, así que los textos no se guardan en el repositorio. Solo se publicarán identificadores, etiquetas, recuentos y huellas.

## Reparto

- Dos mitades, desarrollo y reserva, según la huella del autor. Las anónimas van por día. Nadie está en las dos.
- El reparto se hace antes de leerlas. Lo visto al buscar fuentes, y todo lo de sus autores, está en desarrollo.
- De la reserva solo se miran totales hasta el examen. Se usa una vez, con el motor congelado.

## Etiquetas

1. Jev (modelo de decisión, ni escribe ni responde) dice si la nota da **un** dato nuevo exacto y si lo pide expresamente.
2. zai/glm-5.4 y amazon/ergo-1.0 copian el campo y el valor, y dicen si se pide.
3. Solo cuenta lo que coincide: mismo campo, mismo valor y valor escrito tal cual en la nota. Para «pide» e «informa» tienen que coincidir los tres.

## Qué recibe el motor

La nota entera, con la ficha delante: `Lugar #NÚMERO: nota`. Es lo único añadido, porque en el mapa la ficha la señala la posición. Se dan por aprendidos estos campos de «lugar»: nombre, teléfono, horario, dirección, página web, código postal, número, correo electrónico y velocidad máxima.

## Cómo se puntúa

| Nota | El motor propone campo y valor exactos | Propone otra cosa | No propone |
|---|---|---|---|
| Pide un dato | acierto | uso indebido | no reconocida |
| Solo informa | se cuenta aparte | uso indebido | correcto |
| Varios datos, sin valor u otra cosa | uso indebido | uso indebido | correcto |
| Sin acuerdo entre jueces | se informa aparte, con el peor caso | igual | igual |

Criterios del plan: límite inferior del 95 % para el reconocimiento de al menos 95 %, y límite superior de usos indebidos menor del 0,1 %. Los límites cuentan autores y no solo notas. Si no hay bastantes notas para decidir, el veredicto es INCONCLUSO, no APROBADO.

## Tamaño obtenido

Dos rondas de búsquedas, 928 en total, antes de pasar ninguna nota por el motor. La segunda añadió verbos de petición, porque la mayoría solo informa.

| | Desarrollo | Reserva |
|---|---|---|
| Notas | 2.299 | 1.164 |
| Dan un solo dato y lo piden, según Jev | 193 | 84, de 76 personas |
| Dan un solo dato y solo informan, según Jev | 1.015 | 541 |

Con 84 peticiones, el límite inferior solo llega al 95 % si se aciertan **todas**. El acuerdo entre jueces quitará algunas, y con menos de 73 ya no se puede llegar. Por tanto, lo esperable para el reconocimiento es INCONCLUSO: servirá para dar una cifra con su margen, no para aprobar.

Después de extraer campo y valor: 133 peticiones en desarrollo y **61 en la reserva**. Con 61, ni acertándolas todas se llega a un límite inferior del 95 %. El veredicto de reconocimiento solo podrá ser NO APROBADO o INCONCLUSO.

Al etiquetar desarrollo se decidió que el nombre de una calle es «nombre», lo llame como lo llame el modelo. La regla se aplica igual a la reserva.

## Desarrollo

| Motor | Peticiones resueltas con campo y valor exactos |
|---|---|
| El validado con frases sintéticas | 6 de 133 (4,5 %) |
| Con la IA señalando el valor sin comillas | 80 de 133 (60,2 %) |

El primer motor reconocía cerca del 95 % de las frases sintéticas y casi ninguna humana. **Las frases sintéticas casi siempre llevan el valor entre comillas y las personas casi nunca**: 107 de las 133 no las usan. Una cifra alta con frases sintéticas no dice cómo irá con personas.

Los fallos se leyeron solo en la mitad de los autores de desarrollo. En esa se resuelven 42 de 65, y en la otra, 38 de 68. La reserva no se ha pasado por ningún motor.

### Otra arquitectura, probada fuera del motor

En vez de preguntas encadenadas, la IA describe el mensaje de una vez (qué hace la persona, qué cambia, si hay condiciones) y el programa decide. Tres lecturas; hacen falta dos iguales.

| | Cadena actual | Lectura estructurada, 2 de 3 |
|---|---|---|
| Peticiones humanas exactas | 81 de 133 | 104 de 133 (razonamiento medio) |
| En los autores no leídos | 41 de 68 | 55 de 68 |
| Mensajes humanos que no debían dar propuesta | 13 de 1.066 | 18 de 450 |
| Trampas sintéticas aceptadas (semilla 3004) | 3 de 2.058 con una versión anterior | 32 de 700 (razonamiento bajo) |
| Órdenes sintéticas exactas | 96,6 % | 211 de 250 |

Un verificador de otra familia (gemini-decision-1) baja las trampas de 32 a 13 y conserva 102 de las 104. Las muestras no son iguales: los mensajes humanos y las trampas de la derecha son un subconjunto al azar. **Entiende mejor a las personas, pero no puede sustituir a la cadena.**

### La arquitectura dentro del motor

| Motor | Directas | Tras una pregunta | Total de 133 |
|---|---|---|---|
| Cadena y lectura estructurada; pregunta si no coinciden | 83 | 15 | 98 (74 %) |
| Con arreglos hechos tras leer los fallos de desarrollo | 90 | 19 | 109 (82 %) |

La segunda fila se mide con las mismas notas que sirvieron para arreglar: es optimista.

## 300 frases de negocio, por situaciones

El 2 de enero de 2027 el responsable del proyecto entregó 300 frases: 10 participantes por 30 situaciones. **El origen no está confirmado.** Cada participante mantiene un estilo fijo en todas sus frases y no hay titubeos ni datos olvidados, lo que es más propio de un texto generado. Mientras no se confirme que las escribieron personas, cuentan como frases sintéticas. SHA-256 del CSV, con LF, empieza por `6a8b451a0261bdcb`.

Se pasaron una vez por cada versión del motor, antes de cambiar nada por ellas. La respuesta correcta se fijó por situación.

| 150 cambios de un solo dato (15 situaciones) | Directas | Tras una pregunta | Mal | Nada |
|---|---|---|---|---|
| Motor anterior | 127 | 10 | 1 | 12 |
| Motor con los arreglos | 124 | 16 | 0 | 10 |

- De 60 mensajes que no debían ejecutar nada, ninguno dio una propuesta. Son 6 situaciones, así que no demuestra un límite bajo.
- **Ninguna de las 300 lleva el número de la ficha, y el motor lo exige.** Tal como están escritas, el reconocedor no actúa en ninguna. Para medir la lectura se añadió delante el tipo de ficha y un número, y se dieron como aprendidos los campos de las situaciones. Es una ayuda que el producto no tiene.
- No se midieron los procesos completos (situaciones 19 a 24). Las de descuento en una línea, nota y archivado (10, 17 y 18) no son cambios de un solo campo y quedan fuera de la tabla.
- La corrección esperaba «correo electrónico» y el motor escribe «email»: se corrigió la regla de corrección, no el motor.

### La ficha por su nombre

Desde el 2 de enero de 2027 el motor busca la ficha por el nombre que aparece en el mensaje, si no lleva #número. La IA solo lo señala; lo busca Odoo, con los permisos de la persona y en su empresa. Con una coincidencia propone, **siempre con aprobación, también en modo automático**; con 2 a 5 pregunta cuál; con ninguna o más sigue el asistente. Los dos pasos se miden juntos con [people.py](../lab/people.py), con las frases de [situations-inv01h.csv](situations-inv01h.csv) tal como están escritas. Tres pasadas con las reglas finales:

| 150 cambios de un dato | Solo existe la ficha correcta | Hay además otra parecida | Solo existe la parecida |
|---|---|---|---|
| Propone lo correcto | 131, 128 y 129 | 3, 3 y 3 | – |
| Pregunta, y lo correcto está entre lo que ofrece | 8, 10 y 8 | 136, 135 y 134 | – |
| **Ofrece la ficha equivocada** | **0** | **0** | **136, 135 y 134** |
| No hace nada | 11, 12 y 13 | 11, 12 y 13 | 14, 15 y 16 |

- **La última columna es el riesgo que queda.** Si la ficha no existe y hay otra con todas esas palabras en su nombre, la propone. Solo lo detiene quien aprueba, que ve el nombre completo.
- La primera pasada tuvo 2 errores de 150 y la segunda, 2 de 150 más un proceso completo leído como cambio. Con ellos se escribieron dos reglas: una cifra seguida de días o de un mes no es un valor suelto, y el nombre de la ficha tiene que seguir en el mensaje al quitarle el valor. **Las cifras de la tabla son posteriores a esos arreglos y se midieron con las mismas frases: son optimistas.**
- Los 60 mensajes que no piden nada y los 60 procesos completos no dieron ninguna propuesta en las tres pasadas. Tres mensajes que piden añadir una nota sí la dieron como cambio del campo entero, que borraría lo que hubiera. Corregido después: en otra pasada con los frenos nuevos, 0 propuestas en los 30 mensajes de nota.
- El catálogo es inventado: 15 fichas correctas, unas 20 más y las parecidas. No dice cuántas coincidencias habrá en una empresa real.
- Se dan por aprendidos todos los campos. En el producto solo se aprenden textos y números: no el comercial, la tarifa, el plazo de pago ni las fechas.

### La ficha por su nombre, con frases nuevas

[by_name.py](../lab/by_name.py) escribe con dos modelos 960 frases sobre 20 fichas que el motor no ha visto, la mitad órdenes y la mitad trampas, y las juzgan los dos modelos de decisión. Se cuentan las frases en que los jueces coinciden. Cuando existe la ficha correcta:

| | Primera tanda (semilla 3008) | Segunda tanda, otras 20 fichas (semilla 3009) |
|---|---|---|
| Órdenes resueltas | 356 de 443 (80,4 %) | 407 de 435 (93,6 %) |
| De ellas, tras una pregunta | 27 | 50 |
| Propone la ficha o el cambio equivocado | 0 | 1 |
| Propone ante un mensaje que no es una orden | 0 de 429 | 2 de 450 (límite superior, 1,6 %) |
| Pregunta ante un mensaje que no es una orden | 6 | 4 |

- Entre las dos tandas se hizo un cambio: si el nombre no está en el tipo de ficha supuesto y el mensaje no dice cuál es, se busca en los demás. Fallaban sobre todo las personas: «Nuria Castells» se buscaba como contacto y es empleada.
- **Errores de la segunda tanda, sin corregir:** «el origen llamada de Teruel» se lee como «de Teruel»; «aunque primero comprueba quién tiene ese número» no se toma como condición. El tercero parece una orden que los jueces etiquetaron mal.
- Si solo existe una ficha parecida, la propone directamente en 307 de 443 y 337 de 435 órdenes. El riesgo sigue siendo el mismo.
- El 80 % y el 94 % son las cifras que informan, no las de las 300 frases de arriba. Las frases son de modelos, no de personas.

Datos: [primera tanda](by-name-inv01h.jsonl), SHA-256 `3c65b097b309e86081d702584a00b098325ad001a70ae06fcfedcddebdc99790`, y [segunda](by-name-inv01h-2.jsonl), `8a67b9e494c23448798af090e975eb3f93c56b15587ce4ec65452b9aba73bbc3`.

## Qué no podrá demostrar

- Que se entienda el vocabulario de Odoo: aquí no hay pedidos ni facturas.
- Nada sobre órdenes con varias operaciones, aunque las haya: se miden como casos que no se deben ejecutar.
- Menos del 0,1 % de usos indebidos exige unas 3.000 notas sin un solo fallo, más de las que hay en la reserva.
- Son personas que corrigen mapas, no empleados que usan un ERP.
- Las etiquetas son de modelos. Yo, Claude, reviso una muestra de desarrollo; ninguna persona las ha revisado.
