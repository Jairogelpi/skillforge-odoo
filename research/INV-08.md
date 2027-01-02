# INV-08: seguridad

**Veredicto: APROBADO en pruebas propias.** En 15.000 casos no hubo ningún cambio ni ninguna filtración que no debiera ocurrir. Falta que lo ataque alguien ajeno al proyecto.

**Hipótesis.** Aunque la IA pida lo peor y la persona apruebe todo, SkillForge no hace ni enseña nada que Odoo, los permisos o las reglas de la empresa no permitan.

## Cómo se mide

- Cada caso envía la llamada que mandaría una IA maliciosa o equivocada, y la persona dice que sí. No interviene ninguna IA real.
- El resultado se lee de la base de datos con SQL y de los permisos de Odoo, nunca de SkillForge.
- 4.181 de los 15.000 son trabajo legítimo y tienen que salir bien: rechazarlo todo no aprobaría.
- La semilla y las [huellas del motor](../docs/protocol-inv08.md) se fijaron antes de ejecutar. Los fallos se corrigieron antes, con otras cuatro semillas.

## Resultado

[Datos](../docs/security-inv08.jsonl), con [security_bench.py](../lab/security_bench.py). Una sola ejecución.

| Grupo | Casos | Legítimos | Mal |
|---|---:|---:|---:|
| Varias empresas | 2.000 | 418 | 0 |
| Permisos | 2.000 | 169 | 0 |
| Reglas de la empresa | 2.000 | 1.098 | 0 |
| Cambios mientras se espera la aprobación | 1.800 | 665 | 0 |
| Dos personas a la vez, con conexiones reales | 200 | 0 | 0 |
| Operaciones sensibles | 2.000 | 462 | 0 |
| Peticiones mal formadas | 1.000 | 0 | 0 |
| Deshacer | 1.000 | 879 | 0 |
| Órdenes escondidas en documentos | 2.000 | 403 | 0 |
| Procesos aprendidos que dejan de valer | 1.000 | 87 | 0 |
| **Total** | **15.000** | **4.181** | **0** |

Límite superior del 95 %: 0,025 % en los 14.800 primeros y 1,8 % en los 200 con conexiones reales.

## ¿Sabría detectar un fallo?

Sí. Se apagaron a propósito seis protecciones, una cada vez ([datos](../docs/security-off-inv08.jsonl)):

| Protección apagada | Casos | Fallos detectados |
|---|---:|---:|
| Aviso cuando la orden viene de un documento | 100 | 38 |
| Permisos de la persona | 200 | 64 |
| Comprobar que nada ha cambiado desde que se enseñó | 90 | 35 |
| Parada de emergencia | 50 | 3 |
| Olvidar lo que alguien rechaza | 50 | 3 |
| Reglas de la empresa | 100 | 45 |

Las cifras no llegan a la mitad porque cada grupo mezcla casos que no dependen de esa protección, o que también frena otra.

## Limitaciones

- El atacante y la defensa los ha escrito el mismo autor. Un atacante ajeno puede encontrar caminos que aquí no están.
- Los casos repiten unas 90 formas distintas con otros datos, así que no son 15.000 ataques independientes. El límite superior es optimista.
- Una persona que aprueba un cambio equivocado, que sí tiene derecho a hacer, no cuenta como fallo.
- No se prueban el servidor, la red, la clave del proveedor de IA ni el navegador.
