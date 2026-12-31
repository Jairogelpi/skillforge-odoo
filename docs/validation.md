# Validación de SkillForge

La [evaluación posterior con Vercel y Odoo](field-study.md) amplía esta primera fase con escrituras revisadas de dos pasos en laboratorio.

## Alcance de esta rama

Base de producto `feat/redesign` en `291bb7b`. La interfaz, las reglas, el conector y la revisión humana siguen en Odoo. En `main` (`b4940f2`), el compilador X0–X3 incluye procedimientos empresariales específicos y depende del adaptador BYOK. El laboratorio evalúa qué se puede inferir de trazas sin codificar el procedimiento. No se ha conectado ese prototipo a las escrituras. La compuerta estadística de `main` usa Wilson y McNemar. Aquí se remuestrean tareas emparejadas para medir también la incertidumbre de costes y medianas.

### Cambios en Odoo

- `describe_document` incorpora campos `x_` legibles aunque no estén en el formulario. La respuesta indica `next_custom_offset` cuando quedan más. Enviar ese valor como `custom_offset`. Los criterios de acceso y exclusión de secretos se mantienen. Los nombres de campos no garantizan la detección de todos los datos sensibles.
- Los programas guardan una huella de la tabla y los metadatos de los campos usados. Se comprueba antes de practicar, activar, usar y aprobar. Los argumentos se calculan otra vez al decidir una propuesta pendiente. Si el intérprete falla, se rechaza la ejecución pendiente.
- **Actualización**. Los programas anteriores sin huella deben volver a aprender. En uso normal una discrepancia descarta la evidencia, vuelve a prácticas y exige tres ejemplos nuevos y tres comprobaciones en registros distintos. La activación continúa siendo manual. Si un programa antiguo está desactivado y no se puede activar, resuelve las propuestas pendientes, olvídalo y vuelve a enseñarlo.
- Una huella idéntica no detecta cambios de lógica en código Python, servicios externos o reglas empresariales implícitas. Las reglas y los permisos del ORM se evalúan en cada operación. La reversión de la transacción no cubre llamadas externas.

## Comparación económica

Desde la raíz, con Python 3.12 o posterior, sin dependencias externas para el laboratorio.

```sh
python lab/paired.py docs/erp_bench.csv
python -m unittest discover -s lab -p test_research.py
python lab/longitudinal.py --fixed-bounds
python lab/longitudinal.py
python lab/longitudinal.py --seeds 257 523 1061
```

La tabla reanaliza el CSV de 300 tareas de [ERP-Bench](erp_bench.md) anterior a los cambios. Los intervalos son percentiles de 2.000 remuestreos con reemplazo, semilla 42. Cada tarea conserva todas sus variantes y semillas juntas. El supuesto de independencia entre tareas puede ser optimista si varias comparten escenario. Una sola ejecución por brazo no mide la variabilidad entre ejecuciones.

| Medida | Base | Con mejoras | Cambio e IC del 95 % |
|---|---:|---:|---|
| Aciertos | 31 | 32 | +0,33 puntos porcentuales [−2,67 a +3,67] |
| Mediana | 194,594 s | 139,704 s | Reducción del 28,21 % [18,57 a 35,97] |
| Cuota por acierto | 0,01519 USD | 0,01781 USD | Aumento del 17,26 % [−14,74 a +58,64] |
| Coste total por acierto | Sin datos | Sin datos | No estimable |

Para medir una técnica, ejecutar `python lab/paired.py ensayos.csv --ablation`. Se requiere una fila por tarea, semilla y variante. Las variantes son `base`, `alone` (solo la técnica), `without` (sistema sin ella) e `improved` (sistema completo). El análisis incluye el contraste general y los dos incrementales. No genera ejecuciones de proveedores.

```csv
task,seed,variant,passed,seconds,api_usd,provider_usd,infrastructure_usd,learning_usd,subscription_allocated_usd
```

Registrar 0 o 1 en passed. Contabilizar los intentos fallidos y distribuir los gastos compartidos una sola vez. La columna histórica api_usd mide cuota y se presenta por separado. Las cuatro últimas columnas son importes monetarios excluyentes por intento, incluyendo los costes de aprendizaje prorrateados. Si faltan las cuatro, el coste total queda indeterminado. Si solo faltan algunas, se rechaza el archivo. Dividir el gasto completo entre los aciertos. Si no hay aciertos, el cociente es indefinido. Si algún remuestreo no admite el cociente, se omite su intervalo.

## Aprendizaje secuencial en laboratorio

Una familia sintética, dos actualizaciones sobre el mismo registro. La primera copia una etiqueta y la segunda calcula unidades. El aprendiz considera copia, suma, producto y diferencia. Requiere una expresión inequívoca por campo, tres ejemplos y tres registros adicionales de validación. Cada predicción precede a la etiqueta. Cada vigésima petición añade una acción desconocida. Tras 5.000 solicitudes el evaluador cambia el producto por una suma sin avisar. Solo el evaluador conoce esa regla. Cada semilla empieza sin historial.

| Configuración | Semillas | Aciertos sobre 10.000 por semilla | Errores | Abstenciones |
|---|---|---|---|---|
| Rango fijo inicial | 17, 42, 91 | 213, 221, 199 | 0, 0, 0 | 9.787, 9.779, 9.801 |
| Rango ampliado tras verificación | 17, 42, 91 | 9.469, 9.468, 9.462 | 1, 1, 1 | 530, 531, 537 |
| Reserva con la misma distribución | 257, 523, 1061 | 9.465, 9.470, 9.465 | 1, 1, 1 | 534, 529, 534 |

La versión inicial confundía una entrada fuera de rango con una regla errónea. La revisión amplía los límites solo después de comprobar el resultado con una etiqueta externa. La primera predicción tras el cambio sigue siendo incorrecta. Las etiquetas son gratuitas y perfectas en esta simulación. No se ejecutan modelos, Monty, permisos ni transacciones. Las 10.000 pruebas de abstención son cinco alteraciones de 2.000 entradas válidas, sin escrituras. No acreditan seguridad del ERP.

## Criterios para el siguiente ensayo independiente

Congelar por adelantado escenarios, semillas, separación por familia, proveedores, permisos, versiones, política de aprobación y margen de no inferioridad. Repetir con igual presupuesto y publicar también los fallos. Exigir un límite inferior del intervalo de reducción de coste total por acierto del 50 % en generalista y del 90 % en repetición, y del 40 % para la reducción de mediana. Medir aparte tareas desconocidas y las correcciones humanas. Falta fijar el margen de calidad con el responsable del proceso antes de la recogida de datos.

Siguen abiertos los 50 procesos complejos, la validación adversarial de mutaciones y privilegios en Odoo, la transferencia entre instalaciones, las ablaciones reales de cada técnica, los clientes externos, el piloto autorizado con datos empresariales y la auditoría independiente. No se declara superioridad frente a otros agentes.

## Pruebas sobre Odoo 20 Enterprise

Entorno desechable sin conexiones a producción, Odoo 20.0+e-20261202, Python 3.12.3, PostgreSQL 16 con pgvector y pydantic-monty 1.7.0. Se instalaron 156 módulos en total. La siguiente secuencia presupone rutas de complementos y conexión a una base de laboratorio ya configuradas. No usar una base empresarial.

```sh
python lab/check_monty.py
odoo -d forge -i odoo_ai_skillforge_ai_mcp,sale,purchase,crm,mrp --stop-after-init --no-http --max-cron-threads=0
odoo -d forge --stop-after-init --max-cron-threads=0 --test-tags '/odoo_ai_skillforge,/odoo_ai_skillforge_ai,/odoo_ai_skillforge_ai_mcp,-/odoo_ai_skillforge:TestScreens'
python lab/prepare_erp_bench.py bench.zip /tmp/erp
SKILLFORGE_LAB_SCENARIO=/tmp/erp/scenario_data.json SKILLFORGE_BENCH=/tmp/erp/all.json odoo -d forge --stop-after-init --max-cron-threads=0 --test-tags '/odoo_ai_skillforge:TestVendorLab,/odoo_ai_skillforge:TestPurchaseLab'
```

[El preparador](../lab/prepare_erp_bench.py) fija la URL y el hash de bench.zip. La primera ejecución registró dos fallos y cuatro errores. El paquete Python se instaló en /tmp/lib y su ejecutable quedó fuera de PATH. Se reprodujo el fallo con el diagnóstico y se corrigió exportando `MONTY_BIN=/tmp/lib/bin/monty` en ese entorno. El diagnóstico comprueba una actualización aislada sin escribir en Odoo. No se modificaron las expectativas de las pruebas.

La prueba de los seis tipos de documentos verifica descripción y búsqueda con el administrador de la base desechable. Se comprueba aparte la aparición de campos personalizados mediante un usuario interno. No se validaron recorridos de navegador, conexiones con cuentas externas ni una instalación Community en esta ejecución.

La repetición con el ejecutable configurado registró 169 pruebas, de las cuales se ejecutaron 167 sin fallos ni errores. Las dos que requieren archivos de ERP-Bench se ejecutan por separado con los datos verificados.

Las dos pruebas opcionales pasaron. En total se ejecutaron 169 casos distintos sin fallos en la configuración corregida. [Registro de casos y métricas](odoo-tests.json).

| Ensayo | Aciertos por variante | Llamadas simuladas base → aprendizaje | Tiempo acumulado base → aprendizaje |
|---|---:|---:|---:|
| Proveedores del escenario 2000 | 54/54 | 108 → 12 | 13,001 → 7,509 s |
| Cantidades y subtotales de compra | 268/268 | 536 → 12 | 99,688 → 150,075 s |

Se validaron 2.448 líneas de referencia de 300 escenarios y se ejecutó una actualización por escenario con compras. Los pedidos siguieron en borrador. El 97,76 % de reducción en llamadas simuladas de compra coincidió con un aumento del 50,54 % del tiempo acumulado en esta pasada. El orden fue fijo y las respuestas simuladas no incurren en latencia de proveedor. Esta comparación no permite atribuir la diferencia de tiempo a un componente concreto ni estimar ahorro monetario.
