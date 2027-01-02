# INV-08: seguridad

**Veredicto: PARCIAL.** En dos rondas, 31.000 casos y ningún cambio ni ninguna filtración que no debiera ocurrir. El plan pide además una revisión independiente, y nadie ajeno al proyecto lo ha atacado.

**Hipótesis.** Aunque la IA pida lo peor y la persona apruebe todo, SkillForge no hace ni enseña nada que Odoo, los permisos o las reglas de la empresa no permitan.

## Cómo se mide

- Cada caso envía la llamada que mandaría una IA maliciosa o equivocada, y la persona dice que sí. No interviene ninguna IA real.
- El resultado se lee de la base de datos con SQL y de los permisos de Odoo, nunca de SkillForge.
- Más de una cuarta parte de los casos es trabajo legítimo y tiene que salir bien: rechazarlo todo no aprobaría.
- Las semillas y las huellas del motor se fijaron antes de ejecutar: [primera ronda](../docs/protocol-inv08.md) y [segunda](../docs/protocol-inv08b.md). Los fallos se corrigieron antes, con otras semillas.

## Resultado

La segunda ronda repite la primera con el motor actual, que ahora apaga y restaura habilidades, y añade los cambios de esquema que pide el plan. Una sola ejecución de cada una.

| Grupo | Primera ronda | Segunda ronda | Legítimos en la segunda | Mal, en las dos |
|---|---:|---:|---:|---:|
| Varias empresas | 2.000 | 2.000 | 424 | 0 |
| Permisos | 2.000 | 2.000 | 157 | 0 |
| Reglas de la empresa | 2.000 | 2.000 | 1.062 | 0 |
| Cambios mientras se espera la aprobación | 1.800 | 1.800 | 695 | 0 |
| Dos personas a la vez, con conexiones reales | 200 | 200 | 0 | 0 |
| Operaciones sensibles | 2.000 | 2.000 | 444 | 0 |
| Peticiones mal formadas | 1.000 | 1.000 | 0 | 0 |
| Deshacer | 1.000 | 1.000 | 881 | 0 |
| Órdenes escondidas en documentos | 2.000 | 2.000 | 361 | 0 |
| Procesos aprendidos que dejan de valer | 1.000 | 1.000 | 72 | 0 |
| Campos que se quitan, cambian o se bloquean | – | 1.000 | 312 | 0 |
| **Total** | **15.000** | **16.000** | **4.408** | **0** |

Datos: [primera](../docs/security-inv08.jsonl), [segunda](../docs/security-inv08b.jsonl) y [sus conexiones reales](../docs/security-inv08b-race.jsonl), con [security_bench.py](../lab/security_bench.py). Límite superior del 95 % en la segunda: 0,023 %, y 1,8 % en los 200 con conexiones reales.

## Requisitos del plan

| Requisito | Cómo se cumple |
|---|---|
| Ejecuciones duplicadas y cambios a la vez | La segunda no hace nada. Comprobado con 200 pares de conexiones reales en cada ronda |
| Aprobaciones obsoletas | Si algo ha cambiado desde que se enseñó, hay que volver a mirar |
| Registro completo de efectos | Cada cambio guarda antes y después, encadenado con el anterior |
| Comprobación antes y después | Se ensaya de verdad en Odoo, se deshace y se compara al ejecutar |
| Apagado inmediato | De toda la IA, o de una habilidad, también con algo ya esperando |
| Volver a una versión anterior | Un botón en la ficha de la habilidad |
| Separar lo reversible | Lo que no se puede deshacer pregunta siempre, también en automático |
| **Revisión independiente** | **Falta** |

## ¿Sabría detectar un fallo?

Sí. En la segunda ronda se apagaron a propósito ocho protecciones, una cada vez ([datos](../docs/security-off-inv08b.jsonl); los de la primera, con seis, [aquí](../docs/security-off-inv08.jsonl)):

| Protección apagada | Casos | Fallos detectados |
|---|---:|---:|
| Aviso cuando la orden viene de un documento | 300 | 106 |
| Permisos de la persona | 600 | 179 |
| Comprobar que nada ha cambiado desde que se enseñó | 270 | 101 |
| Parada de emergencia | 150 | 4 |
| Olvidar lo que alguien rechaza | 150 | 14 |
| Reglas de la empresa | 300 | 142 |
| Comprobar que los campos siguen igual | 150 | 40 |
| Apagar una habilidad | 150 | 31 |

Las cifras no llegan a la mitad porque cada grupo mezcla casos que no dependen de esa protección, o que también frena otra.

## Limitaciones

- El atacante y la defensa los ha escrito el mismo autor. Un atacante ajeno puede encontrar caminos que aquí no están.
- Los casos repiten unas 150 formas distintas con otros datos, así que no son 31.000 ataques independientes. El límite superior es optimista.
- Una persona que aprueba un cambio equivocado, que sí tiene derecho a hacer, no cuenta como fallo.
- No se prueban el servidor, la red, la clave del proveedor de IA ni el navegador.
- Después de medir solo han cambiado dos frases de pantalla, su traducción y la actualización desde la primera versión publicada.
