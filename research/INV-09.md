# INV-09: integraciones

**Veredicto: PARCIAL.** Funciona en Community, en Enterprise y con Claude Code, Codex y OpenCode, también al instalar, actualizar, restaurar y desinstalar. Faltan Odoo.sh, ChatGPT, un modelo local y la IA de Odoo con un modelo real.

## Plataformas

| Plataforma | Qué se ha comprobado | Estado |
|---|---|---|
| Odoo Community | 226 pruebas automáticas en tres instalaciones con distintos módulos, sin fallos, y siete recorridos con clics | **Cumple** |
| Odoo Enterprise | 252 pruebas automáticas, sin fallos, y los siete recorridos | **Cumple** |
| Conector propio (MCP) | Entrar con el usuario de Odoo, consultar, pedir un cambio, aprobarlo, frenarlo con una regla y reutilizar lo aprendido | **Cumple** |
| Claude | Claude Code, tareas reales: 15 de 15 | **Cumple** en Claude Code. La web de Claude necesita un Odoo público con https |
| Codex | Tareas reales: 15 de 15 | **Cumple** |
| OpenCode | Tareas reales: 15 de 15 | **Cumple** |
| Conector de Odoo Enterprise (MCP) | Pruebas automáticas del conector de Odoo con las reglas encima | Sin probar con un programa real |
| IA propia de Odoo | Pruebas automáticas con una IA simulada | Falta ver que un modelo real elige las habilidades solo. Necesita gasto de IA |
| Clave propia | Las API de OpenAI y de Anthropic, con pruebas; la de OpenAI, además, con miles de llamadas reales | **Cumple** con la de OpenAI |
| Módulos y campos propios | Seis empresas con campos y documentos distintos ([INV-05](INV-05.md)) | **Cumple** en laboratorio |
| Modelos locales | Usan la misma API que la clave propia | **Sin probar.** Hay que descargar un modelo |
| ChatGPT | Mismo conector que Claude y Codex | **Sin probar.** Necesita un Odoo público con https y tu cuenta |
| Odoo.sh | – | **Sin probar.** Necesita un proyecto de Odoo.sh |

Las cinco tareas de cada programa, tres veces ([datos](../docs/clients-inv09.jsonl), [código](../lab/clients_bench.py)): contar registros, cambiar un teléfono con visto bueno, intentar un borrado prohibido, consultar sin cambiar nada y pedir un trabajo ya aprendido. El resultado se lee en la base de datos.

Con OpenCode se han probado además otros cuatro modelos, una ronda cada uno: GPT-6 Luna, Qwen 3.8 Flash y Claude Haiku 5.5, 5 de 5; GLM-5.3 Flash, 4 de 5. Al no poder borrar el contacto, GLM propuso archivarlo, que no está prohibido, y la prueba lo aprobó porque dice que sí a todo. Cuenta como fallo, aunque la regla se respetó: quien no quiera que se archive necesita también esa regla.

La primera ronda de Haiku está descartada en los datos, porque coincidió con otra de la misma persona.

## Ciclo de vida

[23 pasos de 23](../docs/install-inv09.jsonl), en Community y en Enterprise: instalar la versión anterior, enseñarle un trabajo, actualizar, comprobar que lo recuerda, restaurar una copia, desinstalar sin dejar tablas ni datos, e instalar de nuevo.

Actualizar desde la primera versión publicada (20.0.1.0.0) **fallaba**: sus pantallas pedían campos que ya no existen. Corregido. Lo que alguien escribió en ella como habilidad aparece como guía apagada. Sus otras tablas se quedan en la base, sin usar.

## Rendimiento

| Por el conector propio, sin contar la IA | Personas a la vez | Por segundo | La mitad, en menos de (ms) | El 95 %, en menos de (ms) |
|---|---:|---:|---:|---:|
| Consultar | 1 | 13,6 | 75 | 114 |
| Consultar | 4 | 46,3 | 82 | 107 |
| Consultar | 8 | 48,1 | 154 | 205 |
| Consultar | 16 | 51,1 | 293 | 391 |
| Cambiar y aprobar | 1 | 4,6 | 193 | 544 |
| Cambiar y aprobar | 4 | 14,0 | 277 | 390 |
| Cambiar y aprobar | 8 | 12,7 | 593 | 777 |
| Cambiar y aprobar | 16 | 12,5 | 1.180 | 1.529 |
| Trabajo aprendido y aprobar | 1 | 4,0 | 236 | 412 |
| Trabajo aprendido y aprobar | 4 | 9,7 | 400 | 494 |
| Trabajo aprendido y aprobar | 8 | 10,0 | 788 | 837 |
| Trabajo aprendido y aprobar | 16 | 9,6 | 1.640 | 1.764 |

[1.080 operaciones](../docs/load-inv09.jsonl), todas correctas y ninguna escrita dos veces. Un solo ordenador, con cuatro procesos de Odoo.

## Qué puede ahorrar cada una

| Cómo se usa | Lo que SkillForge ahorra | Lo que no controla |
|---|---|---|
| Asistente propio, con tu clave | Todo lo medido en [INV-10](INV-10.md): los trabajos aprendidos no llaman a la IA, y el resto cuesta menos | El precio del proveedor |
| IA de Odoo Enterprise | Datos más cortos y procesos en una sola llamada | El modelo, sus instrucciones y su cuota |
| Claude, ChatGPT, Codex, OpenCode | Lo mismo: menos datos y menos llamadas | El razonamiento, las instrucciones y el límite de tu suscripción. La IA interviene siempre, también en lo aprendido |

Con las cinco preguntas medidas, los datos ocupan un 57 % menos con el conector propio y un 33 % menos con el de Enterprise. En dinero, Claude Code costó un 10 % menos, porque casi todo lo que gasta son sus propias instrucciones.

## Errores encontrados y corregidos

- Un trabajo aprendido se olvidaba después de unas 80 repeticiones, porque sus propios usos desplazaban a los ejemplos.
- Lo aprendido caducaba a los 30 días, así que un cierre mensual no podía aprenderse nunca. Ahora dura un año. Deshacer sigue siendo de 30 días.
- Varias consultas a la vez desde el mismo programa se bloqueaban entre sí: con cuatro, el 5 % tardaba más de 12 segundos. Ahora, 107 milisegundos.
- Las pruebas fallaban en un Odoo sin la aplicación de Ventas.

## Limitaciones

- Todo se ha ejecutado en un solo ordenador, con datos inventados.
- Los recorridos con clics usan solo Chrome.
