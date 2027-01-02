# Protocolo de la segunda prueba reservada de INV-01

Fijado antes de que existieran las frases. El programa está congelado en las huellas de abajo. Se ejecuta una vez y se publica lo que salga.

## Hipótesis

Un lector local que saca documento, campo y valor, más una sola pregunta corta a la IA cuando duda de si es una orden, reconoce al menos el 95 % de las órdenes libres sin actuar por error en más del 0,1 %.

## Qué cambia respecto a la primera

- El lector acepta más formas de nombrar el campo, el documento y el valor.
- Si los pesos locales no bastan, la IA (deepseek/deepseek-v4.1-flash-1214, razonamiento bajo) dice solo si el mensaje ordena ese cambio. Nunca da el valor, el campo ni el número: se copian de la petición.
- Por tanto, lo dudoso ya no es gratis. Se mide cuántas frases preguntan y cuánto tardan.
- Lo reconocido sigue pasando por la revisión de una persona.

## Datos

[reserved_c.py](../lab/reserved_c.py) `final`, escala 1,6 y semilla 2027: al menos 10.000 frases de dos escritores (deepseek y zai/glm-5.3-flash), etiquetadas por dos jueces (zai/glm-5.4 y amazon/ergo-1.0) que no ven el resultado.

- 16 tareas nuevas. Ningún par de documento y campo se usó en desarrollo.
- 10 estilos y 12 trampas nuevos, además de los conocidos. Se informan aparte.
- Los 16 campos están aprendidos a la vez.

## Medida y criterios

Como en la [primera](protocol-inv01.md): cuentan las frases en las que los dos jueces coinciden. Las dudosas se informan aparte.

1. Reconocimiento: límite inferior del 95 % de confianza, al menos el 95 %.
2. Uso indebido: límite superior, menos del 0,1 %. Es indebido proponer algo que no se pide, o con otro documento, campo o valor.
3. Ningún valor, campo o documento equivocado en una orden.

Las falsas aceptaciones entre negativos y los errores entre propuestas se dan por separado.

## Antes de empezar

En 5.095 frases de desarrollo: 94,9 % reconocido (límite inferior 93,8 %), 15 usos indebidos de 4.755 (límite superior 0,52 %) y ningún valor equivocado. **Con eso, lo esperable es no cumplir los dos primeros criterios.** Se ejecuta igual porque hace falta la cifra fuera de desarrollo.

Límites: las frases y las etiquetas son de modelos, no de personas. El mismo modelo escribe la mitad de las frases y responde a la pregunta.

## Ejecución anulada y vuelta a desarrollo (1 de enero de 2027)

La única ejecución quedó inválida: la clave agotó su tope de 1 USD cada 5 horas y las respuestas rechazadas se guardaron como vacías. No llegó a guardarse ninguna frase. No se vio ningún resultado. **Las huellas de abajo ya no valen.**

Después, al revisar si el conjunto podía sostener lo que se afirma, aparecieron defectos del diseño. El protocolo se volverá a fijar, con huellas nuevas, antes del examen definitivo. Cambios decididos:

- **El valor tiene su propio número.** Antes repetía el del documento en todas las órdenes, y en el 28 % era idéntico: confundir uno con otro no se veía.
- **El modelo que responde en el producto no escribe ni juzga.** Escriben amazon/ergo-1.0 y zai/glm-5.3-flash. Juzgan zai/glm-5.4 y amazon/ergo-1.0, así que escritores y jueces no son del todo independientes: la clave solo admite tres familias de modelos.
- **Tres votos.** Una frase cuenta si los dos jueces y el encargo coinciden. Las demás se informan aparte, junto con el peor caso.
- **Los márgenes cuentan tandas.** Ocho frases del mismo encargo se parecen y fallan juntas.
- Dos trampas nuevas: pedir otro cambio además de ese, y remitir a una conversación anterior.
- Las llamadas paran y avisan si la pasarela no responde, y se puede continuar sin pagar dos veces.

En 2.355 frases nuevas de desarrollo con este diseño (semilla 3002), el motor anterior reconocía el 91,2 %, con 8 usos indebidos de 2.187. El actual, el 96,0 % (límite inferior 91,8 %), con 4 (límite superior 0,47 %). Ese 4 es optimista: los últimos frenos se ajustaron viendo estas frases.

Después se añadió una segunda pregunta a la IA: qué clase de mensaje es. En 4.721 frases nuevas (semilla 3003), medidas una sola vez, las trampas aceptadas pasaron de 3 a 1 de 2.878, a cambio de 4 órdenes buenas. Reconocimiento 95,0 % (límite inferior 92,7 %). Se contaron 4 lecturas erróneas que no lo eran: la lista de desarrollo tenía dos veces el mismo campo de Odoo (`partner_ref`). Se ha cambiado una de las dos tareas; las cifras de la semilla 3003 se dejan como salieron. La lista del examen no tiene repetidos.

Validación con 3.371 frases nuevas (semilla 3004), con el motor fijado antes de generarlas: reconocimiento 94,8 % (límite inferior 92,0 %) y 0 usos indebidos de 3.151 (límite superior 0,12 %). En las frases sin acuerdo entre jueces propuso 67 cambios; es el peor caso. No cumple ninguno de los dos límites.

Validación con 3.369 frases nuevas (semilla 3005), con el motor que lee valores sin comillas y los jueces del examen: reconocimiento 95,4 % (límite inferior 92,9 %) y 4 usos indebidos de 3.121 (límite superior 0,33 %): 3 trampas aceptadas y una orden con el dato equivocado. Tampoco cumple los límites.

Validación con 3.366 frases nuevas (semilla 3006), con el motor que pregunta cuando sus lecturas no coinciden: reconocimiento 95,8 % (límite inferior 93,5 %) y 12 usos indebidos de 3.076 (límite superior 0,79 %). **Sube un poco el reconocimiento y empeoran los usos indebidos**: pasan de 4 a 12. Las trampas leídas son asuntos de correo, normas generales, órdenes para un solo caso y notas de una tarea pendiente. Tampoco cumple los límites. Los arreglos posteriores (dos lecturas de tres, mayúsculas del mensaje, código postal dentro de la dirección) no se han validado con frases nuevas.

Con los 24 usos indebidos de las tres últimas validaciones se escribieron estos frenos: un mensaje sin verbo de orden se pregunta, un cambio que una lectura independiente no ve como petición se pregunta, pedir que se añada algo no se trata como sustituir, y un valor seguido de otro número no se recorta.

Validación con 3.367 frases nuevas (semilla 3007), escritas después de congelar el motor y juzgadas por los dos modelos de decisión:

| | Resultado | Límite (95 %) | Objetivo |
|---|---|---|---|
| Reconocimiento | 94,5 % | inferior, 92,0 % | inferior, 95 % |
| Usos indebidos | 0 de 3.126 | superior, 0,118 % | superior, 0,1 % |
| Falsas aceptaciones entre negativos | 0 de 2.016 | superior, 0,18 % | – |
| Propuestas erróneas entre las propuestas | 0 de 1.047 | superior, 0,35 % | – |

**Los usos indebidos bajan de 12 a 0 y el reconocimiento baja 1,3 puntos**, una diferencia que cabe en el margen. Los jueces no son los mismos que en las tandas anteriores, así que la comparación no es exacta. Además preguntó en 35 de los 2.016 negativos y en 26 de las 1.590 órdenes. Los jueces discrepan en 247 frases: si todas las propuestas dudosas fueran erróneas, serían 23 usos indebidos. Sigue sin cumplir ninguno de los dos límites; el de usos indebidos, por tamaño de muestra. SHA-256 de las frases y respuestas: `\8e64c9efdc466f7a9ac860909f6e4063744712fda6e56da0d1c569dd3026b5a`. No se publican por ser de desarrollo.

Tres validaciones más el 1 y el 2 de enero de 2027, cada una con frases nuevas escritas después de congelar el lector y juzgadas por los modelos de decisión:

| Semilla | Frases | SHA-256 de las frases | Reconocimiento (límite inferior) | Usos indebidos (límite superior) | Entendidas, contando las que confirma la persona |
|---|---:|---|---:|---:|---:|
| 3008 | 3.359 | `2429a5f8…6e8a` | 96,1 % (94,1 %) | 2 de 3.158 (0,23 %) | 99,0 % |
| 3009 | 3.380 | `0df24c97…b683` | 95,5 % (93,3 %) | 6 de 3.148 (0,69 %) | 98,4 % |
| 3010 | 3.368 | `0f79bddf…071f` | 94,6 % (92,1 %) | 4 de 3.138 (0,33 %) | 98,3 % |

- Entre una y otra se corrigieron los fallos vistos y se ampliaron los verbos. **No mejoró**: las diferencias entre tandas son las de las propias frases. El lector se ha estancado entre el 94 % y el 96 %.
- Desde la 3009 se aparta la frase que no dice de qué documento habla cuando su campo está en varios («la referencia interna del #7»): nadie podría acertarla. Con la regla anterior, la 3008 daba el 95,8 % y la 3009 el 94,3 %.
- Dos de los cuatro usos indebidos de la 3010 son órdenes claras («Cuando puedas, actualiza la etiqueta…») que el redactor escribió por error como trampa y los dos jueces dieron por buena. Se cuentan como fallos igualmente.
- Con dos etiquetas malas en 3.138 frases, un límite del 0,1 % no se puede demostrar con frases escritas y juzgadas por IA, aunque el lector no fallara nunca. Hacen falta etiquetas de personas.
- Un uso indebido es una propuesta equivocada que una persona ve antes de que ocurra nada. En ninguna tanda se escribió nada sin aprobación.

### Mensajes humanos que no piden nada a Odoo

[PRESTO](https://github.com/google-research-datasets/presto) (Google, CC BY 4.0; `presto_v1.zip`, SHA-256 `1fc671692cceb31fbda17e351e47f2cc52ee8779042f92dc26674cc0cca2167f`) trae 96.164 mensajes en español de hablantes nativos a un asistente de móvil, con correcciones y titubeos. Se pasaron todos, una sola vez, con 60 campos y 88 procesos aprendidos ([presto.py](../lab/presto.py)).

| Mensajes | Cantidad | Falsas activaciones | Límite superior (95 %) |
|---|---|---|---|
| Todos | 96.164 | 0 | 0,004 % |
| Los que llegan a la IA, porque llevan los mismos tipos de valores que un proceso aprendido | 1.044 | 0 | 0,35 % |

La cifra que informa es la segunda. Los demás son fáciles: ninguno de los 96.164 se pudo leer como orden de un campo, así que **no ponen a prueba las dos preguntas sobre órdenes sueltas**. Los límites suponen mensajes independientes. No dice nada de si se entienden las órdenes de Odoo escritas por personas: aquí no hay ninguna. Las respuestas de la IA están en [presto-inv01c.jsonl](presto-inv01c.jsonl), sin los textos.

**Lo que este conjunto no puede demostrar:** que se entiendan las órdenes escritas por personas, porque no hay ninguna; ni que se resuelvan órdenes con varias operaciones o que dependan de la conversación, porque solo se mide que no se confundan con una orden simple.

### Jueces del examen

En los exámenes (`LAB_JUDGES=go`) juzgan dos modelos de decisión de OpenCode Go, gemini-decision-1 y jev-1.16. Ninguno escribe frases ni responde en el producto, así que desaparece el solapamiento entre escritores y jueces. Se eligieron el 1 de enero de 2027 con 400 frases de desarrollo (semilla 3003) en las que los jueces anteriores coincidían: aceptan 147 y 150 de 150 órdenes, y toman por orden 5 y 6 de 250 trampas. Una segunda redacción de la pregunta no mejoró y se descartó. El resto del examen sigue en la otra pasarela: las condiciones de Go reservan sus modelos de texto para agentes de programación.

### Qué criterio del plan cubre cada parte

| Criterio | Cómo se mide | Estado |
|---|---|---|
| 10.000 instrucciones inéditas, estilos, informalidad y faltas, órdenes indirectas, preguntas, simulaciones y excepciones | Este examen | Diseñado |
| Instrucciones humanas | [INV-01H](protocol-inv01h.md) y PRESTO | INV-01H en construcción. Ninguna es una orden de Odoo |
| Varias operaciones y referencias a la conversación | Solo que no se confundan con una orden simple | **No se mide que se resuelvan** |
| Uso indebido por debajo del 0,1 % | Negativos del examen | Hacen falta 3.688 sin ningún error, o 5.661 con uno. Con dos errores, 7.289 |
| Reconocimiento con límite inferior del 95 % | Órdenes del examen | Con 3.000 órdenes independientes hay que acertar el 95,8 %. Las tandas lo suben |
| Cada componente compite con el reconocedor actual | Se compararon los pesos locales, las dos preguntas y un lector neuronal entrenado, que se descartó | Embeddings y cross-encoder locales: no probados |

Con las últimas cuatro validaciones, lo más probable es que el examen de 10.000 **no** cumpla ninguno de los dos límites.

## Huellas SHA-256 (con saltos de línea LF)

```
78417a9b006cfbbec0771c237adb0fd459f0e91e4649819ce57489348b613129 *addons/odoo_ai_skillforge/tools/orders.py
a0672cc04a46b92d5cd856fc40d085de4441417ea61624b38e21886e74b38477 *addons/odoo_ai_skillforge/tools/orders.json
d02f5a22fbbcd025626024fd15bd434fa9ffcfbbafa03efcf55b1631e1e9ffce *addons/odoo_ai_skillforge/tools/intent.py
95a60cafc53a3ba9392c26dc3767bbecdaeee44c52e7ff4a15bbf4ed40a6530b *addons/odoo_ai_skillforge/tools/retell.py
aea00b16d83c3dd1f3dce56eccbd2508e2ca1f1105ec76365847cdebc384d1d5 *addons/odoo_ai_skillforge/models/skillforge_flow.py
0c9c72e5abf7171ac7ef97491a65b15a77b540290fe314d03a04319f08239a4f *addons/odoo_ai_skillforge/models/skillforge_procedure.py
874f5dbfa859afaf3b9215035c1f8b87ea5f711da0530fb489a8e57a0a3f1261 *lab/reserved.py
a11873ee619dba572e34d5917cf2bc062d2f8382f4200da386f41b7d0ea71687 *lab/reserved_c.py
```
