# SkillForge en 300 tareas de ERP-Bench

**La variante mejorada fue más rápida en 206 de 300 tareas. No demostró una mejora de precisión y consumió más cuota de Vercel.** La diferencia fue un acierto. La puntuación parcial media bajó. Conviene mantener la aprobación humana y evaluar el coste con el proveedor de cada instalación.

| Métrica | Base | Con mejoras |
|---|---:|---:|
| Tareas aprobadas | 31/300 | 32/300 |
| Porcentaje de aciertos | 10,33 % | 10,67 % |
| Puntuación media sobre 100 | 17,945 | 15,482 |
| Mediana por tarea | 194,594 s | 139,704 s |
| Tiempo acumulado del agente | 62 012,651 s | 55 298,898 s |
| Pausas explícitas del proveedor, aparte | 180 s | 360 s |
| Cuota Token Pass consumida, USD | 0,470829 | 0,569917 |
| Tarifa de mercado informada, USD | 4,708286 | 4,309095 |
| Llamadas de IA | 4744 | 4688 |
| Tokens de entrada, incluida caché | 104 836 812 | 75 326 507 |
| Tokens de salida | 5 123 883 | 4 258 976 |

Las dos variantes aprobaron 20 tareas. Solo la base aprobó 11 y solo la mejorada aprobó 12. Ambas suspendieron 257. La prueba exacta bilateral de McNemar sobre los 23 desacuerdos da p = 1. Es una pasada por variante, con tareas relacionadas entre sí. No demuestra equivalencia ni superioridad.

La mediana bajó un 28,2 % y la suma de tiempos un 10,8 %. La tarea 2046 tardó 5843,888 s con mejoras y se conserva en el total. La tarifa de mercado bajó un 8,5 %, pero el consumo efectivo de cuota subió un 21,0 %. Los modelos tienen distintos descuentos y costes de caché. Los importes de cuota no son cargos adicionales ni incluyen la mensualidad, la máquina o la electricidad. Véanse [Token Pass](https://vercel.com/docs/ai-gateway/token-pass) y el [registro de uso](https://vercel.com/docs/ai-gateway/observability-and-spend/usage).

## Alcance y límites

- Se usó [ERP-Bench en la revisión fijada](https://github.com/abhijayrana/erp-bench/tree/6d0d19392bb72cc1637fd676cafed267ab268c52) con Odoo 20 Community y su ORM local. Se adaptó el transporte de Odoo 19. Se conservaron los escenarios, los controles y la puntuación del repositorio. Es una adaptación de laboratorio.
- La base desactiva el ahorro y usa DeepSeek V4.1 Flash 1214. La variante con ahorro puede usar GLM 5.3 Flash y escalar al mismo DeepSeek. Hubo 1679 llamadas a GLM. Se permitieron hasta 4096 tokens por respuesta. El chat conserva el límite de 16 pasos. Se aprobaron las propuestas dentro de transacciones desechables. No se usaron las soluciones para guiar al agente.
- El resultado mide el estado de Odoo. En 10 aciertos de la base y 8 de la variante mejorada el chat acabó con un aviso de fallo pese a conseguir el estado exigido. En 282 y 278 intentos, respectivamente, se registraron 16 llamadas. Una respuesta rápida también puede significar abandono temprano.
- Cada tarea empieza sin historial. La comparación conjunta incluye selección de modelo, contexto y compactación. Mantiene las protecciones en ambos brazos. No mide la rentabilidad de Monty con trabajo repetido, ni aísla el efecto de cada cambio.
- Cuatro trabajadores ejecutaron las tareas alternando el orden de las variantes. Los tiempos incluyen la espera de inferencia y herramientas, excluyen preparación, verificación y pausas explícitas de cuota. Su suma excede el tiempo de reloj. No se controló la carga de los proveedores.

## Controles e incidencias

Las 300 tareas se ejecutaron también en blanco y con su solución de referencia. Ninguna aprobó en blanco. La referencia aprobó 299. En la 2283 obtuvo 98,5 frente al mínimo de 99 por la regla de trazabilidad de origen de compra. El resultado se repitió. Al excluirla quedan 31 y 32 aciertos sobre 299.

Se repitieron intentos interrumpidos por la red y consultas SQL lentas. Durante la prueba se incorporó un límite de 15 segundos por consulta de búsqueda o resumen en los trabajadores reiniciados. Los primeros siguieron con su configuración original. Una asignación solapada en 2250 se detuvo y se añadió exclusión por tarea al ejecutor. Al excluir 2283 y las 20 tareas con intentos repetidos o solapados quedan 31 y 32 aciertos sobre 279, con medianas de 183,617 y 135,441 segundos.

Se cotejaron 9432 llamadas de los resultados finales por identificador de generación y consumo. Otras 70 respuestas registradas en intentos descartados sumaron 0,005879 USD de cuota. En total constan 1,046625 USD en registros del laboratorio. Una solicitud sin respuesta registrada puede aparecer solo en el saldo del proveedor.

[Resultados de las 600 ejecuciones](erp_bench.csv) · [Procedimiento y auditoría](../lab/README.md)
