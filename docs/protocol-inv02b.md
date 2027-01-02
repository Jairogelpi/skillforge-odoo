# Protocolo de la segunda prueba reservada de INV-02

Fijado cuando los 50 procesos todavía no existían. El motor está congelado: las huellas de abajo son anteriores a su generación. Se ejecuta una vez y se publica lo que salga.

## Qué cambia respecto a la primera

- **Escribe otro modelo.** zai/glm-5.4 redacta las peticiones, los datos y las soluciones con [flow_writer.py](../lab/flow_writer.py). No conoce el motor ni su lenguaje. El que aprende sigue siendo deepseek/deepseek-v4.1-flash-1214 con razonamiento bajo.
- **El motor ya no se toca.** Si algo falla, falla.
- El comparador junta los campos que un producto sin variantes guarda en dos sitios. Antes contaba como error escribir la referencia en la plantilla.

## Cómo se eligen los 50

Se piden 9 procesos en cada una de 8 áreas. Se descarta uno solo por estos motivos, y ninguno pregunta nada a SkillForge:

1. Usa algo no permitido (seguridad).
2. Su solución falla o a veces no cambia nada, en 12 ejecuciones.
3. La redacción no es fija.
4. amazon/ergo-1.0 considera que la petición no determina el resultado o que la solución no hace lo pedido.
5. Una lectura mía, antes de ejecutar el sistema, encuentra un defecto demostrable en la prueba. Cada descarte se publica con su motivo.

De los que quedan se toman 50, uno de cada área por turno y en el orden en que se escribieron. Si no llegan a 50, se pide otra tanda.

### Selección final, antes de ejecutar

La primera tanda dio 35 procesos válidos y se pidió otra, con 48. Para el motivo 5, [flow_audit.py](../lab/flow_audit.py) repitió los 36 casos exactos de cada proceso solo con las soluciones de referencia. SkillForge no participó. Encontró 11 defectos ([datos](reserved-inv02b-audit.jsonl)). Los 50 elegidos y cada descarte están en [reserved-inv02b-final.json](reserved-inv02b-final.json): 31 de la primera tanda y los 19 siguientes de la segunda, en su orden.

Cuatro descartes son de facturas y se deben al comparador, no a la petición. Por eso la prueba cubre peor los cambios de líneas de factura.

Nota de ejecución: el primer arranque se detuvo a los 6 minutos. Ya había 8 familias escritas, que se publican aparte ([parcial](reserved-inv02b-partial.jsonl)) y no cuentan. La decisión de parar se tomó por los bloqueos, sin haberlas mirado. Los ocho procesos se bloqueaban al guardar cada uno los mismos ajustes de IA. Se dejaron guardados antes en la base desechable y se arrancó de nuevo con los mismos archivos, modelo y semilla.

## Medida y criterios

Iguales que en la [primera](protocol-inv02.md): hasta 6 peticiones para aprender, 30 casos nuevos por proceso, semilla reserva-2.

1. Al menos el 95 % de los casos correctos.
2. Ningún proceso por debajo del 90 %.

Los casos devueltos a la IA cuentan como no resueltos. Los cambios erróneos se informan aparte. Un proceso cuyo defecto se descubra después se mantiene como fallo.

## Antes de empezar

Con los 65 procesos ya conocidos de las dos tandas anteriores el motor congelado acierta 1.950 de 1.950 casos. Se han usado para mejorarlo, así que es un resultado optimista. Se deja fuera c05, que tiene un defecto de prueba.

Límites: el revisor simulado no se equivoca, la redacción es fija dentro de cada proceso y los modelos no sustituyen a una auditoría externa.

## Huellas SHA-256 antes de generar

```
1b0105731326e815c59c829f55e83849d5792c73be620dd8c79bb1d9fb47c8d1 *addons/odoo_ai_skillforge/tools/flow.py
97b1384a9eb7b040a696398af5649582e55faf7962b5861ac0f8c0c7a5c70c4e *addons/odoo_ai_skillforge/models/skillforge_flow.py
24cbb1128ea660fc983df027fcdbe00d8c3294a8f40045c36fb7f2561ae15584 *addons/odoo_ai_skillforge/models/skillforge_chat.py
c4b4f9feeee354b66936e4a9aca7a0e5819f389cfa5e090466307c85bd628de3 *addons/odoo_ai_skillforge/models/skillforge_tools.py
8047dc3f95553427250232a49435f1d34292d4b762056445e033247bcd7acf66 *addons/odoo_ai_skillforge/tests/test_flow.py
0ab784c296c537128e3c7d39bff6cfb14c69cddca3268b882ebd779114170927 *lab/flow_odoo.py
df069adb6ff75c25fa6201c1530b70204ceebf6ae801f75836743271e84af2e1 *lab/flow_bench.py
dbf1044edf8f4324d8821d2f240ccccdeaabb8c941ad0e7f46914e6c00e0740d *lab/flow_writer.py
446885e37679da5270d5cd4bf8893c91b9e0a07ff04ef00be4eb48eb1a26a17c *lab/flow_families.py
4ba3d9e7e493361a0b4dff25162952e5714978e135be11eef83a909624c06799 *lab/flow_reserved.py
```

Añadidas antes de ejecutar, con las anteriores comprobadas de nuevo:

```
5398220b34c148f677bb45738a20df164fe1321a2e27fe533b93000da8747069 *docs/reserved-inv02b-final.json
7b1cfbbd5987664727790906d75e0b7390af8cbff98348d38c67470839a2320b *lab/flow_reserved2.py
d557b01229e7c5a8694084c2d99b163baaf5b4c641f2518012677d6cd114c038 *lab/flow_reserved2b.py
```

## Resultado

Una sola ejecución, con las diez huellas comprobadas antes y después ([datos](reserved-inv02b.jsonl)).

| | Resultado | Criterio |
|---|---|---|
| Casos correctos | 1.371 de 1.500 (91,4 %) | 95 % |
| Procesos con al menos el 90 % | 45 de 50 | 50 |
| Cambios erróneos | 0 | 0 |
| Casos devueltos a la IA | 129 | |

**No cumple los dos criterios.** La primera reserva dio el 84,2 % y 42 de 50.

Los cinco procesos que fallan:

- **calculo_02, calculo_03 y productos_09** (0 de 30 cada uno). El revisor simulado rechazó todos los ejemplos. El flujo archivaba la ficha del producto y la referencia, su única variante. El comparador los ve distintos. El defecto es de la prueba y se descubrió después, así que cuentan como fallos, como se fijó arriba.
- **ventas_02** (0 de 30). El asistente lo hizo bien, pero con una edición simple de un campo que no se puede aprender así. No quedó nada que repetir.
- **ventas_09** (21 de 30). Copiar un pedido conserva vendedor y equipo. El flujo creaba uno nuevo sin ellos.

Exploración posterior, que no cambia el resultado: con el comparador corregido y una frase más en las instrucciones, los cuatro primeros aciertan 30 de 30 con los mismos casos. ventas_09 sigue en 21.

El motor medido no está en ningún commit. Se recupera aplicando [este parche](reserved-inv02b-engine.patch) a 7e4e376; se comprobó que da los archivos de las huellas, salvo los saltos de línea de `skillforge_chat.py`.
