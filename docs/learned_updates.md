# Cambios aprendidos en SkillForge

La [evaluación con IA real](erp_bench.md) mide 300 tareas completas sin historial previo. La prueba simulada descrita aquí aísla el aprendizaje de actualizaciones repetidas.

## Qué puedes enseñar

Usa el asistente de SkillForge configurado para la empresa. Puedes continuar la conversación o abrir una nueva.

- Pon el color del contacto #42 en 3.
- Cambia la ciudad de «Taller Norte» a «Zamora».
- Pon a «Taller Norte» el color 3 y la ciudad «Zamora».
- Pon la cantidad de la línea de compra #812 en 11.

El número tras # es el identificador de Odoo. Sin número, se busca el primer texto entre comillas como nombre exacto de un registro visible. Si dos registros visibles tienen el mismo nombre, se deja la petición al asistente. Los cambios de mayúsculas y espacios del texto que rodea los valores no cambian el patrón.

Se admite una operación de actualización por turno sobre un registro y hasta cinco campos almacenados y no calculados. Se aceptan números enteros no negativos de hasta nueve dígitos y textos de hasta 120 caracteres entre comillas. Los textos deben corresponder al valor técnico que Odoo realmente guarda. El sistema rechaza asignaciones ambiguas, valores implícitos y efectos adicionales observados. No aprende a pulsar botones, confirmar pagos ni ejecutar cadenas de operaciones.

## Del ejemplo al uso diario

1. **Aprendizaje.** Aprueba el mismo tipo de petición en tres registros distintos. Se agrupan las últimas 80 actualizaciones con el mismo patrón de la persona en la empresa. Un campo con un único valor queda fijo. Para que pueda variar, hay que observar al menos tres valores distintos. Con dos el programa sigue esperando ejemplos. El historial anterior a esta versión no guarda todas las pruebas necesarias.
2. **Examen.** Solo son válidas operaciones reversibles de los últimos 30 días con la misma versión de fila de PostgreSQL. Se restaura el valor previo, se ejecuta la propuesta y se comparan argumentos, destino y diferencias antes y después. Se revierten ambos pasos. No se pueden revertir efectos que una extensión externa produzca fuera de la transacción, por ejemplo una llamada inmediata a otro servicio.
3. **Prácticas.** El intérprete calcula la propuesta mientras el proveedor responde. El ensayo de Odoo se ejecuta en el hilo que posee la transacción, antes de aplicar la propuesta de la IA. La comparación se hace con la operación aprobada. Una discrepancia reinicia la racha. Se requieren tres aciertos consecutivos en registros distintos de los de entrenamiento. El modo manual permite obtener esas aprobaciones.
4. **Decisión.** En **SkillForge → Cambios aprendidos**, abre la ficha y revisa las operaciones de ejemplo y las tres últimas aprobaciones coincidentes. Al activar, se vuelven a ejecutar los exámenes. Si el historial caducó o cambió, usa **Repetir examen** para volver a aprender. Desactiva un programa para detenerlo. Desde la lista puedes olvidarlo cuando no queden operaciones pendientes. Esto conserva las operaciones históricas.
5. **Ejecución.** Se mantienen los permisos, empresa, reglas y modo de aprobación de Odoo. En automático, un programa aprobado puede escribir sin otro clic. Si falla el cálculo o hay ambigüedad, sigue la IA. Un bloqueo de negocio se respeta. Rechazar, deshacer o corregir una ejecución devuelve el programa a prácticas. Si se corrige un ejemplo, se descarta la evidencia afectada y se exige volver a aprender.

El contador mensual de **Ahorro** cuenta operaciones aprendidas terminadas y vigentes. No estima dólares hipotéticos. El parámetro de sistema `skillforge.no_saving` suspende el aprendizaje de programas, su selección y el filtrado de guías. El control de cambios sigue vigente.

## Reglas, contexto y protección

- **Correcciones.** Se prueban condiciones sobre valores fijos y formatos con prefijo o sufijo en campos compatibles. Se infiere de dos casos distintos y se exige al menos un registro adicional. El evaluador de dominios de Odoo debe marcar todas las versiones erróneas y dejar pasar todas las corregidas. Si un ejemplo contradice el candidato, se conserva la opción de revisión general. El responsable decide qué regla activar. Las reglas derivadas se enlazan a su sugerencia.
- **Guías.** PostgreSQL pondera título y descripción de uso con análisis de palabras en español o inglés. En empates favorece la proporción de aprobaciones sin corrección desde la última edición, con un máximo de 90 días. Se atribuye una operación a la última guía consultada en el turno. Se muestran hasta cinco coincidencias. Cuando faltan, se recurre al historial favorable o a tres guías generales.
- **Modelo.** Se empieza con el rápido y se escala al principal por errores, respuestas incompletas, solicitudes repetidas o modelo rápido inexistente. No se añade un tercer proveedor ni un juez de pago.
- **Datos externos.** El chat propio exige aprobación tras recibir datos de herramientas y también para cambios sensibles directos. El conector MCP de SkillForge pide revisión para acciones sensibles y conserva hasta 384 huellas de valores observados por conexión. Se indican los argumentos ausentes de la petición y las coincidencias con datos previos. Una coincidencia literal nunca otorga permiso. Cuando el conector no conoce el mensaje original, no atribuye sus valores al usuario. En Enterprise se revisan efectos observables de herramientas nativas de usuarios internos, sin atribuirles una procedencia que Odoo no proporciona. Los cambios simples no sensibles pueden seguir en automático. Estas comprobaciones no constituyen una prueba de inmunidad frente a inyección de instrucciones.

## Instalación y verificación

La única dependencia directa añadida es `pydantic-monty==1.7.0`. Incluye un cliente y un ejecutable que debe poder iniciarse. Si no está en PATH, configura MONTY_BIN. Cada proceso de Odoo reutiliza hasta dos trabajadores, con una sesión limpia por petición, código fijo, entradas separadas, límites de memoria y tiempo y sin funciones externas. Se probó Linux x86-64 con Python 3.12. Odoo.sh sigue pendiente.

```sh
python3 -m pip install -r requirements.txt
odoo -d BASE -u odoo_ai_skillforge --stop-after-init
```

Actualiza también `odoo_ai_skillforge_ai` si está instalado. Para ejecutar la prueba opcional usa una base desechable y el archivo ZIP de [ERP-Bench en la revisión probada](https://codeload.github.com/abhijayrana/erp-bench/zip/6d0d19392bb72cc1637fd676cafed267ab268c52). El preparador valida la huella y lee únicamente los JSON de escenarios y planes sin ejecutar código del conjunto.

```sh
python3 lab/prepare_erp_bench.py erp.zip /tmp/skillforge-lab
export SKILLFORGE_LAB_SCENARIO=/tmp/skillforge-lab/scenario_data.json
export SKILLFORGE_BENCH=/tmp/skillforge-lab/all.json
odoo -d laboratorio -i purchase,odoo_ai_skillforge --stop-after-init \
  --test-tags /odoo_ai_skillforge:TestVendorLab,/odoo_ai_skillforge:TestPurchaseLab
```

La ruta comercial no carga el conjunto de datos. El laboratorio verifica los proveedores, límites de cantidad, precios e importes de las 2.448 compras de los planes de referencia. De los 300 escenarios, 32 no incluyen compras. Para los otros 268 se toma la primera compra y se prepara un pedido en borrador con el producto, proveedor y precio correspondientes. Se pide la cantidad del plan, se aprueba el cambio y se comprueba el subtotal sin impuestos. La cantidad se proporciona explícitamente. No se evalúa si un modelo puede deducir el plan, gestionar la fabricación ni resolver las 300 tareas originales.

Cada variante crea pedidos equivalentes, con respuestas simuladas de propuesta y confirmación. Se incluyen las seis primeras aprobaciones y la activación en el tiempo del flujo. La prueba adicional del caso 2000 aplica una marca de color a 54 proveedores. El coste real requiere validar el uso, los precios y la latencia del proveedor elegido.

## Resultados de tres pasadas

Misma prueba de compras, sobre Odoo 20 Community con PostgreSQL 16, Python 3.12 y Monty 1.7.0. Las dos variantes usan el mismo proveedor simulado y los mismos planes. Cada pasada empieza sin programas aprendidos y ejecuta primero la variante desactivada.

| Pasada | Sin aprendizaje | Con aprendizaje | Cantidades y subtotales correctos por variante |
| --- | ---: | ---: | ---: |
| 1 | 21,758 s | 18,640 s | 268/268 |
| 2 | 18,518 s | 18,930 s | 268/268 |
| 3 | 19,905 s | 18,680 s | 268/268 |
| Mediana | 19,905 s | 18,680 s | 268/268 |

En cada pasada se registraron 536 llamadas simuladas sin aprendizaje y 12 con aprendizaje. Las primeras seis peticiones incluyeron propuesta y confirmación de IA. Las 262 siguientes reutilizaron el programa, con aprobación humana. La reducción del 97,76 % corresponde solo a llamadas del simulador para esta secuencia repetitiva. La prueba comparte recursos con otras pruebas y su orden es fijo. Los tiempos se solapan y no permiten predecir la latencia o el ahorro económico en producción.

## Referencias de diseño

- [ExperienceCompiler](https://arxiv.org/html/2612.22033v1) motivó el vínculo entre operaciones, programa y examen de regresión. El compilador local deriva parámetros de actualizaciones explícitas. No se importó código del trabajo.
- [TellOnce](https://arxiv.org/html/2606.13174v1) y [Cortex](https://github.com/samugit83/cortex) motivaron la validación con ejemplos y la decisión de conservar o descartar una condición. Se muestra también el impacto previsto en una muestra de hasta 200 cambios recientes del modelo. Una aprobación sin corrección registrada es una señal imperfecta.
- [ToolFence](https://arxiv.org/html/2609.37196v1) motivó el análisis de argumentos y procedencia. La implementación recurre a la persona para autorizar cambios sensibles. El chat nativo de Enterprise pide confirmación explícita para deshacer. Los clientes externos deben usar el historial.
- [Evaluación de memoria con presupuestos comparables](https://arxiv.org/html/2606.15017v1) motivó la comparación pareada y la publicación de la variación entre pasadas. Falta medir la memoria en uso continuado con inferencia real.
- [ERP-Bench](https://github.com/abhijayrana/erp-bench) proporciona los datos de las pruebas de laboratorio.

## Verificación integrada anterior a la versión 20.0.2.3.0

Consulta las [pruebas de esta rama](validation.md) para distinguir la cobertura actual de la histórica.

Con Ventas, Compras, Inventario y Contabilidad instalados, la ejecución histórica registró 143 pruebas de Community y 167 de Enterprise, sin errores, fallos ni omisiones. Se incluyen las pruebas del navegador y las integraciones nativas de Enterprise. La comparación de cantidades de compra se repitió dentro de cada suite con 268/268 por variante y 536 frente a 12 llamadas simuladas. El tiempo acumulado de las peticiones fue de 20,615 frente a 21,074 segundos en Community y 22,848 frente a 21,631 segundos en Enterprise.
