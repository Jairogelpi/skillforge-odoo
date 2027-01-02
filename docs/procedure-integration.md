# Procedimientos revisados en Odoo 20

La versión 20.0.2.7.0 aprende de operaciones aprobadas mediante la herramienta `procedure`. El chat de SkillForge intenta resolver localmente una petición antes de consultar al modelo. Los agentes nativos y el conector MCP de Odoo disponen de `skillforge_procedure`. El MCP propio la publica como `procedure`. La prueba de los conectores verifica la invocación por nombre y la revisión pendiente. La elección espontánea de la herramienta por un agente sigue sin medirse.

## Uso

Actualizar los módulos instalados con `-u odoo_ai_skillforge,odoo_ai_skillforge_ai,odoo_ai_skillforge_ai_mcp` en una copia de pruebas. Los dos últimos requieren los módulos de IA correspondientes. El chat requiere un proveedor configurado y permiso de acceso.

Ejemplo de demostración para la herramienta propia, con identificadores de prueba.

```json
{
  "text": "Actualiza el contacto #12 ciudad a «Vigo» y además cambia el pedido #34 referencia a «Cliente A»",
  "steps": [
    {"model":"res.partner","id":12,"values":{"city":"Vigo"}},
    {"model":"sale.order","id":34,"values":{"client_order_ref":"Cliente A"}}
  ]
}
```

El esquema nativo puede solicitar `values` como cadena JSON. Para reutilizar se envía solo `text`. En el chat se escribe directamente la solicitud. Cada cláusula requiere un identificador explícito y valores entre comillas o enteros. La herramienta admite hasta cinco registros distintos y cinco campos por registro. Si intervienen varios modelos, deben estar conectados por relaciones visibles admitidas. La vista previa se revisa como una operación única incluso con confirmación automática.

El sistema recupera evidencias del usuario y la compañía activos del último año (30 días hasta la versión 20.0.2.8.0). Usa tres registros para ajustar las expresiones y tres distintos para contrastarlas. Comprueba el esquema y los permisos, y vuelve a calcular la propuesta al aprobar. Una secuencia aprendida en bloque solo permite reutilizar esa secuencia completa. También se pueden combinar pasos aprobados de forma individual. Los rechazos y las reversiones interrumpen la serie de evidencias. Las propias predicciones acertadas no cuentan como demostraciones. El parámetro `skillforge.no_saving` desactiva el aprendizaje y la reutilización.

No se aprende código ejecutable. El espacio de expresiones comprende copia, suma, producto y diferencia. Los valores numéricos deben estar dentro del intervalo aprendido. Se excluyen relaciones editables, campos calculados, estados y cambios de compañía. La comprobación de efectos cubre los cambios registrados por SkillForge. No garantiza reversibilidad de sistemas externos.

## Qué se comprobó

**Composición.** Se demostraron nueve cambios individuales sobre contactos, pedidos de venta, compras y oportunidades. Se seleccionaron con semilla 31 [50 combinaciones distintas](compositions.json) de 68 posibles. Las 13 parejas, 24 tríos y 13 grupos de cuatro pasaron la propuesta sin escrituras, aprobación, lectura de los 150 valores y reversión. Se repitió el lote con el mismo resultado. Se descartó el título calculado de CRM durante la preparación, se usó el campo editable de recomendación. La prueba suministra las cláusulas en orden aleatorio y una referencia por registro. No mide la planificación de objetivos implícitos ni acredita 50 procesos empresariales independientes.

**Lenguaje.** Se guardaron 30 demostraciones de cinco cambios y se inició otro proceso de Odoo para evaluar el chat. Los modelos generaron las paráfrasis en Vercel. El reconocimiento local recibió únicamente la frase, sustituyendo el ID ficticio por el del registro de prueba. El evaluador solo aprobó propuestas exactas y releyó el valor en el ERP. Una abstención pasa al asistente en el producto. Aquí se detuvo antes de la llamada, de modo que no se mide el éxito del asistente posterior.

| Versión | DeepSeek | GLM | Total | Formulaciones nuevas y distintas | Propuestas erróneas |
|---|---:|---:|---:|---:|---:|
| [30ccb26](semantic-results.json) | 92/100 | 41/100 | 133/200 | 28/87 | 0 |
| [Nueva muestra tras d111f3a](semantic-confirm.json) | 91/100 | 56/100 | 147/200 | 27/63 | 0 |

La primera gramática obtuvo [42/50](phrases-first.json) en reserva sin Odoo. Se revisó entre lotes. La última muestra descuenta, en la columna de novedad, patrones aparecidos en las 300 frases anteriores y repeticiones dentro del lote. Se normalizan valores, números, espacios y mayúsculas. Los modelos, estilos y tareas se repiten y los conjuntos tienen dificultad diferente. Los ejemplos generados pueden omitir campos. Se conservaron en el denominador general. La última revisión alcanzó un 73,5 % global y un 42,9 % en patrones nuevos distintos. No alcanza el 95 % exigido. Cero errores observados aquí no acredita una tasa inferior al 0,1 %.

### Reconocimiento por roles (20.0.2.5.0)

Las plantillas con orden fijo, siete documentos y ocho campos se sustituyeron por un análisis de roles: una intención, el nombre situado antes del #ID, un campo y un valor literal, en cualquier orden. El documento y el campo ya no figuran en el código. Las palabras desconocidas pasan a la clave, que solo coincide si existen operaciones aprobadas con esas mismas palabras. El recuperador no usa embeddings ni consulta modelos.

| Muestra | 20.0.2.4.0 | 20.0.2.5.0 | Propuestas erróneas |
|---|---:|---:|---:|
| Confirmación en Odoo, 200 frases ([detalle](semantic-roles.json)) | 147 | 198 | 0 |
| Formulaciones nuevas y distintas, según el mismo informe | 27/63 | 63/63 | 0 |
| Restricciones de guard_odoo.py, abstenciones | 3.200/3.200 | 3.200/3.200 | 0 |

**Estas cifras no son una validación independiente.** Las 200 frases se leyeron durante el desarrollo de esta versión. Falta medir con frases generadas después de congelar el código y con otros campos. Tampoco se acredita una tasa de error inferior al 0,1 %.

Una revisión manual con frases trampa encontró interpretaciones erróneas que el lote de restricciones no detectaba, como «deja de cambiar», «gracias por cambiar» o «cambia la ciudad de «Vigo»». La última ya la aceptaba la versión anterior. Se corrigieron y las formas representativas están en TestIntent. Son frases del propio autor del cambio. El análisis solo cubre peticiones en español con un valor por cláusula. Las demás conservan la comparación literal. Los campos fuera de la lista anterior cambian de clave, por lo que deben aprenderse de nuevo.

### Prueba reservada (20.0.2.6.0): INV-01 no aprobada

El [protocolo](protocol-inv01.md) se guardó en el commit 0c733c2 antes de generar los [datos](reserved-inv01.jsonl). Se ejecutó una vez, con 6.801 frases y 14 campos no usados antes.

| Criterio | Resultado | Intervalo 95 % | Objetivo | |
|---|---:|---:|---:|---|
| Reconocimiento en el dominio | 1.448/2.093 (69,2 %) | desde 67,2 % | ≥ 95 % | No cumple |
| Uso indebido | 4/6.173 (0,065 %) | hasta 0,17 % | < 0,1 % | No cumple |

No se observó ningún uso indebido en las 1.056 frases etiquetadas NO de las ocho familias de trampas nuevas. Otras 145 órdenes quedaron fuera del dominio y no se reconoció ninguna. Los cuatro usos indebidos se cuentan aunque alguna etiqueta sea discutible.

**El 198/200 de la tabla anterior no representa el lenguaje abierto.** En la primera muestra de desarrollo de otros modelos, la gramática por roles reconoció 110 de 371 órdenes. El [clasificador local](../addons/odoo_ai_skillforge/tools/orders.py) se entrenó después con unas 36.000 frases. La validación cruzada anticipaba un 78,6 %, de modo que parte de la mejora no se trasladó a estilos y campos nuevos.

Dos tercios de los fallos contienen alguna pareja de palabras ausente en las órdenes de entrenamiento. Esa exigencia es deliberada. Sin ella, el clasificador aceptó 574 de las 3.200 restricciones de guard_odoo.py. Con ella rechaza las 3.200 y deja de reconocer 10 de los 200 controles positivos.

**Alternativa descartada.** Se probó a pedir confirmación a DeepSeek y GLM en los casos no reconocidos. Con el acuerdo de ambos el reconocimiento sube al 94,2 %, pero se aceptan 98 de 4.080 frases que no son órdenes (2,4 %). No se ha incorporado. Es una medida de desarrollo posterior a la prueba.

Una petición no reconocida pasa al asistente. El coste es una consulta normal, no una escritura errónea. Estos datos ya se han leído y no sirven para certificar otra versión.

### INV-01B: comparación de arquitecturas

Medida de desarrollo sobre la reserva ya leída. Los umbrales salen solo de los datos de entrenamiento (0,1 % de falsos en la parte apartada). Se ocultan número, campo, documento y valor. [Código](../lab/compare_readers.py).

| Decisión sobre si es una orden | Reconocimiento | Falsas aceptaciones en 4.080 frases NO |
|---|---:|---:|
| Clasificador actual | 68,9 % | 3 (0,07 %) |
| Embeddings E5-small y regresión | 70,5 % | 17 (0,42 %) |
| E5-small ajustado | 90,6 % | 62 (1,52 %) |
| Media de los dos anteriores | 89,8 % | 48 (1,18 %) |

Ninguna cumple. El modelo ajustado reconoce mucho más, pero acepta familias de trampas que no vio al entrenar, como exportar, imprimir o encargar el cambio a otra persona. Su umbral no lo arregla: con un 0,05 % de falsos, elegido incluso sobre la propia prueba, reconocería un 42,9 %. Se mantiene el clasificador actual. No se ha probado un cross-encoder que compare la petición con cada habilidad. Queda por probar el entrenamiento con esas familias de trampas, que exigiría otra reserva.

## Procesos completos (20.0.2.7.0)

Un proceso es un conjunto de datos que escribe la IA una vez, nunca código. El [lenguaje](../addons/odoo_ai_skillforge/tools/flow.py) permite buscar, decidir, repetir con límite, sumar, agrupar, ordenar, crear, modificar, pulsar botones, archivar, borrar, anotar y programar actividades. Usa los permisos de la persona y las mismas reglas que las demás herramientas.

Un proceso se reutiliza solo si se cumple todo esto:

- Hay tres peticiones aprobadas con la misma redacción y valores distintos.
- El mismo proceso habría hecho exactamente lo aprobado en otras dos de ellas.
- No se toma ninguna rama que nadie haya revisado.
- Un valor que nunca ha variado sigue siendo el mismo.

La propuesta vuelve siempre a revisión. Si los datos cambian entre la propuesta y la aprobación, se muestra otra vez. Rechazar o deshacer un proceso reutilizado borra lo aprendido.

**Prueba reservada: no aprobada.** 1.263 de 1.500 casos correctos (84,2 %) y 42 de 50 familias, frente al 95 % y las 50 exigidas. No hubo cambios erróneos. [Protocolo, resultado y causas](protocol-inv02.md).

Límites: la redacción debe repetirse, salvo los valores. Los textos van entre comillas. La evidencia dura un año (30 días hasta la versión 20.0.2.8.0). Las familias y sus soluciones las escribió la misma IA que el motor.

## Verificación y límites

Odoo 20 Enterprise con 123 módulos. Se ejecutaron 178 pruebas sin fallos, entre ellas 11 nuevas. Dos ensayos opcionales de proveedores y ERP-Bench no tenían sus datos montados. Se excluyó TestScreens. La primera ejecución sobre la base de aprendizaje falló en dos pruebas que suponían un historial vacío y contactos predeterminados. Se repitió en una copia separada, retirando los 30 ejemplos del laboratorio y archivando sus 18 contactos, sin modificar las aserciones. No se repitió en Community ni con clientes reales.

Para reproducir, usar una base desechable vacía llamada `forge`, un marcador `/tmp/skillforge-disposable` y los tres módulos con Ventas, Compras y CRM. Los scripts de consola cambian la configuración de IA de esa base y guardan ejemplos artificiales. No ejecutarlos en producción.

1. Copiar `phrases.jsonl` y los dos archivos `*-holdout.jsonl` de docs a /tmp. Ejecutar [semantic_odoo.py](../lab/semantic_odoo.py) en la consola de Odoo para entrenar. Salir y repetir en un proceso nuevo para evaluar. Para la primera medición usar 30ccb26. Para la última añadir los dos archivos `*-confirm.jsonl` y usar la revisión actual.
2. Redirigir la salida a un archivo y ejecutar `python lab/semantic_report.py archivo.log`. Las líneas RESULT conservan el orden del corpus. La repetición con el motor de secuencias produjo el mismo resumen y los mismos resultados individuales.
3. Ejecutar [compose_odoo.py](../lab/compose_odoo.py) en otra consola de la misma base. Cada línea COMPOSED se genera tras verificar también la reversión. El punto de guardado evita que la reversión de un caso invalide el siguiente.
4. Mantener la suite de regresión en una base aparte. Usar `--test-tags '/odoo_ai_skillforge,/odoo_ai_skillforge_ai,/odoo_ai_skillforge_ai_mcp,-/odoo_ai_skillforge:TestScreens'`.

Quedan abiertos el coste humano y de infraestructura, la transferencia entre instalaciones independientes, la validación externa, la seguridad concurrente y la comparación generalista de [ERP-Bench](erp_bench.md).

## Comparación en directo con Vercel

El [ensayo](../lab/live_odoo.py) alternó el orden de las dos rutas para 30 pares de registros artificiales. Cada petición cambiaba la calle del contacto y la referencia de proveedor de su compra. El puente consultó a DeepSeek V4.1 Flash mediante Vercel cuando el chat no propuso una operación. El ensayo comprobó la propuesta, simuló la aprobación y leyó ambos campos. Revirtió cada control y al final toda la transacción.

| Ruta | Aciertos | Respuestas del modelo | Cuota registrada por acierto | Mediana |
|---|---:|---:|---:|---:|
| Consulta siempre | 30/30 | 30 | 0,00000497456 | 1,278 s |
| Aprende y reutiliza | 30/30 | 6 | 0,00000102000 | 0,189 s |

Las primeras seis demostraciones cuentan en el coste. Las 24 solicitudes restantes se resolvieron localmente. La reducción del 79,50 % corresponde al campo usage.cost de las respuestas recibidas. Dos intentos del control del cuarto par agotaron el tiempo de espera. Su latencia está incluida y su posible cargo se desconoce. Un [intento anterior](live-partial.jsonl) se interrumpió tras cuatro pares y quedó fuera de la comparación. Los pares comparten una plantilla y un historial. No permiten inferir no inferioridad general ni ahorro total.

Para regenerar el [resumen](live-summary.json), ejecutar `python lab/live_report.py docs/live.jsonl` sobre los [datos registrados](live.jsonl). Para repetir con consumo de cuota, el [puente](../lab/live_gateway.py) requiere AI_GATEWAY_API_KEY en el host, el contenedor sf-core-app con lab montado en /mnt/lab y la base de laboratorio sin demostraciones previas de esa secuencia.

## Abstención ante restricciones

Ejecutar [guard_odoo.py](../lab/guard_odoo.py) en la consola de la base aislada después de entrenar los cinco cambios básicos. El recuperador local devolvió el registro, campo y valor esperados en 200 controles positivos. Se abstuvo en 800 negaciones o cancelaciones, 800 condiciones, 800 peticiones de simulación o consulta y 800 instrucciones contradictorias. Cada control combina un campo, un verbo y un orden de palabras. Las 16 variantes por control están correlacionadas. Esta prueba solo mide la selección local previa a la revisión. Quedan fuera las decisiones posteriores del modelo, los permisos concurrentes y la estimación de la tasa de error en tráfico real.
