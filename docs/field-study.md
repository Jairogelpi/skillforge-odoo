# Qué aprendió SkillForge con Vercel y Odoo 20

**La cuota de inferencia por acierto bajó un 72,40 % en una secuencia repetitiva de actualizaciones de dos campos.** El ensayo no mide el coste total empresarial ni resuelve la baja precisión generalista observada en [ERP-Bench](erp_bench.md).

## Dos pruebas distintas

1. **Ejecución en el ERP.** En una base desechable de Odoo 20 Enterprise con 156 módulos se crearon 1.000 registros de prueba y se ejecutaron 2.000 actualizaciones revisadas, con comprobación posterior del estado. Cada petición utilizó una respuesta previa real de GLM o el programa aprendido. El laboratorio simuló la aprobación comparando la propuesta con la solución del catálogo. La transacción se revirtió al terminar. Las respuestas de GLM se habían solicitado para todos los casos, por lo que la reutilización en esta prueba no evitó ese gasto.
2. **Uso condicional de la API.** En dos pasadas adicionales se solicitó inferencia a Vercel solo cuando el compilador se abstuvo. Se contrastó la secuencia de argumentos con las soluciones comprobadas en la primera prueba. Estas pasadas no volvieron a escribir en Odoo. La métrica económica corresponde a llamadas reales con Token Pass. No es una medición de latencia de extremo a extremo.

El [catálogo](../lab/field_tasks.py) define 50 pares de campos diferentes sobre proveedores de producto, plantillas de producto, oportunidades, puestos de trabajo, ubicaciones, contactos y asientos en borrador. Diez peticiones incluyen suma, diferencia o producto. El resto copia dos valores. Cada modelo recibe el vocabulario de campos y la petición en español. Un normalizador asocia etiquetas explícitas, conserva el orden solicitado, convierte enteros a texto para campos no numéricos y descarta repeticiones literales del catálogo. Se desarrolló tras examinar errores del primer lote. Por tanto, es un resultado exploratorio con adaptación al conjunto.

Cada ronda incluye un caso por familia. Se infiere la asignación a partir de tres aprobaciones y se contrasta en tres registros distintos. Los 700 casos siguientes usan otros identificadores y valores dentro del rango inicial. Son instancias nuevas de las mismas plantillas. El piloto previo de 50 casos y la selección posterior del formato de respuesta impiden presentar el conjunto como una prueba ciega.

## Resultados de la selección de modelos

| Estrategia | Aciertos | Llamadas | Cuota total en USD | Cuota en micro-USD por acierto |
|---|---:|---:|---:|---:|
| GLM con reintento JSON | 1.000 | 1.109 | 0,012301 | 12,301 |
| DeepSeek solo | 944 | 1.000 | 0,002772 | 2,936 |
| DeepSeek y respaldo GLM detallado | 985 | 1.056 | 0,003573 | 3,627 |
| DeepSeek y respaldo GLM estructurado | 1.000 | 1.056 | 0,003946 | 3,946 |
| Aprendizaje con respaldo detallado | 989 | 341 | 0,001262 | 1,276 |
| Aprendizaje con respaldo estructurado | 1.000 | 319 | 0,001089 | 1,089 |

Las variantes sin aprendizaje comparten las mismas respuestas iniciales de DeepSeek. Las llamadas de respaldo se suman incluso si fallan. La primera pasada condicional tuvo 11 fallos que se conservan. Se cambió el respaldo a JSON, esquema compacto y 512 tokens de salida, frente a los 160 iniciales. Al cambiar varios factores juntos no se puede atribuir la mejora a uno solo.

En la pasada corregida se consumieron 48.408 tokens de entrada, 20.864 de ellos en caché, y 8.939 de salida, incluidos 2.322 de razonamiento. Las 319 llamadas ocurrieron durante las 300 primeras solicitudes. Las 700 restantes no usaron la API. La comparación con la misma política sin aprendizaje da una reducción de cuota por acierto del 72,40 % con intervalo exploratorio del 95 % de 70,66 % a 74,15 %. Frente a DeepSeek solo, fue del 62,90 % con intervalo del 52,22 % al 70,99 %. Se remuestrearon las 50 familias emparejadas 5.000 veces con semilla 9217. Los intervalos no reflejan nuevas instalaciones, variabilidad entre días ni selección de estrategias tras observar resultados.

El conjunto registrado suma 2.977 respuestas y 0,0211815102 USD de cuota. La comprobación de conexión consumió otros 0,00000244 USD. Las tarifas de mercado comunicadas por el proveedor se conservan aparte. Las primeras respuestas de GLM no desglosan el razonamiento en el archivo guardado. La prueba no mide electricidad, amortización, licencia, trabajo humano ni costes de mantenimiento. Si se tratara la cuota como gasto variable y ambos brazos tuvieran el mismo coste adicional por petición, para conservar el 50 % de ahorro dicho coste no podría superar **0,0000017682 USD por petición**. Una diferencia en el tiempo de supervisión puede dominar por completo el gasto de inferencia.

### Qué aportó cada cambio en los primeros 50 casos

| Variante | Aciertos | Tokens de entrada | Cuota en USD |
|---|---:|---:|---:|
| GLM con esquema detallado | 50 | 23.826 | 0,000902 |
| GLM compacto con esfuerzo solicitado mínimo | 44 | 7.479 | 0,000540 |
| GLM compacto con esfuerzo predeterminado | 1 | 7.479 | 0,000950 |
| DeepSeek compacto | 46 | 7.660 | 0,000156 |

El esquema compacto reduce la entrada pero pierde seis aciertos frente al detallado. Con el esfuerzo predeterminado de GLM, 7.975 de 7.996 tokens de salida fueron de razonamiento bajo el límite de 160 por solicitud. Esta comparación no permite generalizar a otros límites. Se observó el uso de caché del proveedor, sin poder controlar su estado. Quedan pendientes las ablaciones de las demás técnicas, incluidas SkillOpt, GEPA, ACE y destilación.

## Qué se probó en Odoo

El [adaptador privado](../addons/odoo_ai_skillforge/tools/procedures.py) usa las herramientas y aprobaciones de SkillForge. Todas las operaciones de una secuencia se ejecutan dentro de un punto de restauración. El adaptador solo funciona con revisión manual y un llamador de servidor de confianza. No está publicado por RPC ni activado en el chat. La memoria de la sesión es volátil. El llamador debe descartarla si se revierte la transacción exterior. No se garantiza la reversión de efectos sobre servicios externos.

- En el primer piloto, cuatro cambios de peso o volumen fueron rechazados porque Odoo actualizó la variante del producto. Se añadió una opción restringida a una única variante con acceso de escritura y el mismo valor y campo. Un quinto caso se rechazó por una respuesta de modelo inválida.
- En la secuencia final se verificaron 1.000 de 1.000 resultados, con una mediana de 0,436 segundos para aplicar y comprobar los dos pasos, sin contar la llamada a Vercel ni la intervención humana. Las 50 familias alcanzaron la reutilización. Cero errores observados en 700 reutilizaciones no prueban una tasa inferior al 0,1 %. Incluso bajo independencia, el límite superior unilateral del 95 % es aproximadamente 0,427 %.
- Se ejecutaron 10.000 comprobaciones negativas en el adaptador sobre 1.000 contactos. Cubrieron otra identidad, contexto elevado, invitado, destino distinto, modelo distinto, lote, campo repetido, cambio de empresa, campo retirado y relaciones anidadas. Se exigió el motivo de rechazo esperado antes de la revisión. Se comprobaron color y referencia al terminar. Son diez clases repetidas. Quedan pendientes carreras entre transacciones, ataques de instrucciones de extremo a extremo, permisos contables completos y efectos externos.
- Una prueba separada entre dos empresas de la misma base transfirió solo operadores e índices. Las dos plantillas compartían la misma estructura de copia. Se exigieron tres aprobaciones locales antes de proponer la combinación de cuatro pasos. Se rechazó el cuarto paso y se comprobó la reversión completa. Después se aprobaron los cuatro y se verificó el registro. Este caso utilizó ejemplos preparados, el mismo administrador y dos prefijos de idioma. No acredita aprendizaje más rápido entre clientes reales.

## Qué falta para aceptar el producto

Las 50 combinaciones no equivalen a 50 procesos complejos independientes. El adaptador cubre actualizaciones ordenadas sobre un registro y composición explícita. Faltan creación de documentos, consultas y relaciones entre modelos, bucles, ramas, adaptación semántica y persistencia de los planes compuestos. El enrutamiento del ensayo no equivale a una integración de chat generalista.

No se demostró no inferioridad frente al mejor agente externo, ahorro total generalista del 50 %, ahorro total repetitivo del 90 %, compatibilidad de esta ampliación con Community y clientes reales, ni beneficio longitudinal en Esenssi. La auditoría independiente sigue abierta. No se modificaron empresas operativas.

## Reproducción sin consumo de API

Desde la raíz del repositorio con Python 3.12 o posterior.

```sh
python lab/field_report.py docs/field-results.json.gz
python -m unittest discover -s lab -p test_research.py
```

El [archivo de evidencia](field-results.json.gz) contiene los valores normalizados devueltos por los modelos, los consumos por llamada, resultados de Odoo, controles y pasadas condicionales. No contiene claves, registros empresariales ni texto de razonamiento. El análisis reconstruye las predicciones en orden, rechaza secuencias incompletas y contrasta los resultados con el [resumen](field-summary.json). La reproducción verifica los cálculos, no demuestra por sí sola el origen de las respuestas.

Para repetir la ejecución completa, usar exclusivamente una base desechable llamada forge con los módulos indicados en [validación](validation.md), el directorio lab en PYTHONPATH y SF_DISPOSABLE=forge. Desde la consola de Odoo ejecutar por separado field_odoo.py, field_guard.py y field_transfer.py. El primer script lee /tmp/answers.json, que corresponde al objeto inference descomprimido. Las trazas FIELD alimentan field_online.py. Este último y field_inference.py consumen cuota de Vercel mediante AI_GATEWAY_API_KEY y requieren directorios nuevos para evitar reutilizar respuestas de ejecuciones anteriores.
