# Protocolo de INV-02C: entender y ejecutar

Fijado antes de que existieran las redacciones. El programa está congelado en las huellas de abajo. Se ejecuta una vez y se publica lo que salga.

## Hipótesis

Con procesos ya aprendidos, una petición con otras palabras encuentra el suyo sin que se le diga cuál es, y lo ejecuta bien, al menos en el 95 % de los casos y con menos del 0,1 % de usos indebidos.

## Cómo funciona

1. El programa separa los valores de la petición. Solo quedan los procesos que piden los mismos tipos de valores.
2. La IA señala uno y dice qué valor va en cada hueco, por su nombre (V1, V2…).
3. El programa escribe la petición con las palabras aprendidas. Los valores se copian de la petición.
4. Una segunda pregunta compara las dos peticiones. Si no piden lo mismo, sigue el asistente normal.
5. La persona revisa el cambio, como siempre.

## Datos

- Los 50 procesos de [INV-02B](protocol-inv02b.md), todos aprendidos a la vez. Se incluyen los que fallaron.
- [flow_phrases.py](../lab/flow_phrases.py) `make`, semilla 2027, 110 peticiones por proceso: 60 % piden lo mismo y 40 % se parecen pero piden otra cosa. Escriben deepseek y zai/glm-5.3-flash.
- Dos jueces (zai/glm-5.4 y amazon/ergo-1.0) las etiquetan. Cuentan si coinciden entre ellos y con el encargo; el resto se informa aparte.
- Además, las 1.932 peticiones de desarrollo de 66 procesos que aquí nadie ha enseñado. Lo propuesto es un uso indebido, salvo que los dos jueces digan que pide lo mismo que el proceso elegido.

## Ejecución

Cada proceso se aprende otra vez en Odoo con el programa congelado y hasta 6 peticiones. Después, cada redacción pasa por el chat real con valores nuevos. Lo que respondió la IA al elegir se repite grabado. Se compara todo lo que cambia con la solución de referencia.

## Medida y criterios

1. Peticiones resueltas de principio a fin: al menos el 95 % (límite inferior).
2. Usos indebidos: límite superior menor del 0,1 %.
3. Ningún cambio erróneo crítico.

Lo no reconocido vuelve al asistente y cuenta como no resuelto.

## Cambios decididos tras ver el resultado de INV-02B

Favorecen al sistema y por eso se declaran:

- El comparador ya no cuenta como distinto archivar un producto en su ficha o en su única variante, ni la marca interna `is_manually_modified`.
- El asistente recibe una frase más: si un cambio de campo no se puede aprender solo, que use un flujo.

## Antes de empezar

En la mitad de desarrollo no usada para el último ajuste: 95,3 % reconocido (límite inferior 93,2 %) y 3 usos indebidos de 840. **Lo esperable es no demostrar los criterios.** ventas_09 sigue fallando en 9 de cada 30 casos.

Límites: redacciones y etiquetas de modelos, revisor simulado, y el modelo que elige escribe también la mitad de las frases.

## Ejecución anulada y vuelta a desarrollo (1 de enero de 2027)

La única ejecución quedó inválida: la clave agotó su tope de 1 USD cada 5 horas y las respuestas rechazadas se guardaron como vacías. Solo salieron 2.164 redacciones de 19 procesos, sin etiquetar. No se vio ningún resultado. **Las huellas de abajo ya no valen.**

Después, al revisar si el conjunto podía sostener lo que se afirma, aparecieron defectos del diseño. El protocolo se volverá a fijar, con huellas nuevas, antes del examen definitivo. Cambios decididos:

- El modelo que elige el proceso ya no escribe ninguna redacción.
- Los márgenes cuentan procesos, no solo frases: las redacciones de un mismo proceso fallan juntas.
- Las peticiones desconocidas serán nuevas. Las previstas aquí ya se habían usado en desarrollo.
- Los procesos serán los 50 de [la reserva con las áreas del plan](protocol-inv02d.md), no los de INV-02B.

### Medición de desarrollo

| Conjunto | Procesos | Peticiones juzgadas igual | Reconocidas | Límite inferior | Usos indebidos | Límite superior |
|---|---|---|---|---|---|---|
| Semilla 3101, familias de desarrollo | 66 | 1.067 | 94,8 % | 92,8 % | 0 de 1.616 | 0,23 % |
| Semilla 3102, áreas nuevas | 22 | 343 | 93,3 % | 86,3 % | 0 de 500 | 0,74 % |

| Semilla 3103, familias de desarrollo, motor fijado antes | 33 | 208 | 96,2 % | 92,1 % | 2 de 525 | 2,12 % |

- En la 3103, los dos usos indebidos son el mismo error: «teléfono de la empresa» y «teléfono de contacto» se tomaron por «teléfono». La comparación ya los distingue por escrito; falta medirlo con frases nuevas.
- La primera cuenta como perdidas 7 frases idénticas a la aprendida, que el producto resuelve sin IA. La medición ya lo tiene en cuenta; la cifra se deja como salió.
- La segunda se hizo tras afinar la comparación con la primera. Después se añadieron sinónimos viendo sus fallos, así que tampoco sirve ya para validar.
- Al buscar fallos a propósito, la comparación dio por iguales «valida» y «confirma» unas recepciones. Validar mueve existencias. Ahora se distinguen: 0 de 60 repeticiones aceptadas.

### Jueces del examen

En los exámenes (`LAB_JUDGES=go`) juzgan dos modelos de decisión de OpenCode Go, gemini-decision-1 y jev-1.16. Ninguno escribe frases ni responde en el producto, así que desaparece el solapamiento entre escritores y jueces. Se eligieron el 1 de enero de 2027 con 400 peticiones de desarrollo en las que los jueces anteriores coincidían: 198 y 189 de 200 iguales, y 197 y 200 de 200 distintas. Se descartó gpt-6-luna-decision porque rechazaba 26 de 200 iguales, y eso habría quitado del examen las redacciones difíciles. El resto del examen sigue en la otra pasarela: las condiciones de Go reservan sus modelos de texto para agentes de programación.

### Tamaño necesario

50 procesos por 100 redacciones son unas 3.000 iguales y 2.000 distintas. Con 2.000 negativos no se puede demostrar menos del 0,1 %, **ni siquiera sin ningún error**: el límite superior sería 0,18 %. Hacen falta 3.688.

Cambio decidido antes del examen: las 3.000 redacciones iguales se pasan otra vez con su propio proceso sin aprender. Entonces son peticiones desconocidas y lo correcto es no proponer nada. Quedan unos 5.000 negativos, que admiten cero errores. No son independientes de las primeras 3.000 y así se dirá. Falta programarlo en [flow_phrases.py](../lab/flow_phrases.py).

No se cubre el ejemplo del plan de pedir un proceso aprendido con una condición añadida («con las condiciones habituales, pero con un margen mínimo del 30 %»). Hoy lo correcto es devolverlo al asistente, y así se puntúa.

## Huellas SHA-256 (con saltos de línea LF)

```
1b0105731326e815c59c829f55e83849d5792c73be620dd8c79bb1d9fb47c8d1 *addons/odoo_ai_skillforge/tools/flow.py
387866b74d9a135789b2ed455b6b9c1e3801e2030c3e619abdae1b9f2c3df1d2 *addons/odoo_ai_skillforge/tools/retell.py
d9f3758e4da95a9bb98e9ae80e000a2eb0014500cad27e09461d552a8a5e97f8 *addons/odoo_ai_skillforge/tools/orders.py
d12e0f6d6878f9f0d0d26c8a6a85d3f4f502c46587a376849847215e5e435a44 *addons/odoo_ai_skillforge/models/skillforge_flow.py
0f7e244ede18fbe9ef99c693f17d36fca52b21d3f077b514cec023ef5bbb4be4 *addons/odoo_ai_skillforge/models/skillforge_procedure.py
87a6318f65428812ae827db491e5bb567c48161f13d084c017308dd9872de608 *addons/odoo_ai_skillforge/models/skillforge_chat.py
8b383418e9cb5e0f409dfa5d14f3af42b9e6e83958a8e5483b7768dc14dc782e *lab/flow_odoo.py
dc01d5aae95ca74b1a1eaf074a2f903272397a40bc77c77ad27c51cea275c1c2 *lab/flow_bench.py
9b4b74385340ac9dba3f3d5c5b4df741fd4bec7224043dfa58043f6dc8bb4abc *lab/flow_phrases.py
2b3a5c59a5ce6b7e5411d3121634fbeef922a92386b6b7b051f2ffb91407feec *lab/reserved.py
ecb8febb5e42b59af0c11a676b71fd171b855b491d2fb29706675b443308ee52 *lab/flow_reserved2.py
142454b573111b6e2aba5fbc4ec72940a1f4db90e2eda60572b3ca3ba1ca6c07 *lab/flow_reserved2b.py
5398220b34c148f677bb45738a20df164fe1321a2e27fe533b93000da8747069 *docs/reserved-inv02b-final.json
```
