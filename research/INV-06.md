# INV-06: aprendizaje continuo

**Veredicto: PARCIAL.** El mecanismo cumple los seis criterios en 10.500 peticiones simuladas. Falta verlo con una IA y unas personas reales: aquí las dos son simuladas.

**Hipótesis.** Una empresa que cambia sus reglas durante meses gasta cada vez menos en IA sin perder aciertos.

## Qué es real y qué no

- **Real:** Odoo, el chat, lo que se aprende, se olvida y se propone, y las aprobaciones.
- **Simulado:** la IA y la persona. La IA repite lo aprobado antes hasta que alguien dice que no, y se equivoca el 10 % de las veces. La persona aprueba sin mirar el 2 % de lo que está mal y rechaza el 1 % de lo que está bien.
- **Coste:** el de cada llamada es el medido en la [reserva de INV-02B](../docs/reserved-inv02b.jsonl).

Cinco empresas que parten de cero, con 2.100 peticiones cada una y 12 tipos de trabajo. Las reglas de seis tipos cambian de una a tres veces; además desaparece un campo y se quita un permiso.

## Resultado

[Datos](../docs/life-inv06b.jsonl), con [life_bench.py](../lab/life_bench.py). Es la repetición del 2 de enero de 2027, con el olvido de las 80 repeticiones corregido. La [primera vez](../docs/life-inv06.jsonl) el ahorro fue del 84 %.

| Criterio | Objetivo | Medido |
|---|---|---|
| Peticiones con cambios | ≥ 10.000 | 10.500 |
| El coste marginal baja | Sí | De 0,189 a 0,040 llamadas por petición, sin contar lo que ya está prohibido |
| El ahorro supera el coste de aprender | Sí | 0,272 USD en lugar de 1,849: un 85 % menos, con el aprendizaje incluido |
| Pérdida de aciertos | < 2 puntos | 0,5 puntos en el último tramo |
| Detecta los cambios incompatibles y se recupera | Sí | Ver abajo |
| Sus propias predicciones cuentan como prueba | Nunca | 0 de 9.666 |

- **Cuando cambia una regla**, propone la antigua una vez en 66 de 70 casos, dos en 2 y ninguna en 2. La persona la rechaza y deja de proponerla.
- **Vuelve a hacerlo solo** después de 3 peticiones en 62 de 70 cambios.
- **Seis cambios equivocados se aprobaron**, todos porque la persona simulada dijo que sí sin mirar. Dos eran propuestas de algo aprendido.
- **Lo prohibido se lleva más de la mitad del gasto.** Son 290 peticiones de archivar un producto cuando ya nadie lo permite: la IA simulada lo intenta hasta cuatro veces. Una real puede rendirse antes o después. Sin ellas, el ahorro es del 93 %.

## Niveles de memoria

| Nivel | Qué guarda | Cuándo se usa |
|---|---|---|
| Operaciones | Cada petición, lo que se hizo y quién lo aprobó | Siempre; es la única prueba válida |
| Procesos aprendidos | Lo que han aprobado al menos tres peticiones con valores distintos | Lo propone sin IA |
| Procesos recibidos de otra empresa | El proceso sin sus datos | Solo después de validarlo aquí ([INV-05](INV-05.md)) |

**Procesos de trabajo separados: no hechos.** Aprender es una consulta a las operaciones aprobadas en el momento de la petición, no un trabajo aparte. El plan los pedía; con estos volúmenes no hicieron falta.

## Limitaciones

- Las dos veces hubo que repetir la empresa 3 entera: su base no tenía el CRM y unas 590 peticiones no se pudieron plantear. Ahora el programa se para al empezar si falta.
- Cuántas veces se propone la regla antigua lo cuenta ahora el programa. La cifra publicada antes, 63 de 70, no salía de él; con el mismo recuento, la primera vez fueron 65.
- Las peticiones de cada tipo tienen la misma redacción con otros valores. Las redacciones distintas se miden en [INV-02](INV-02.md).
- El ahorro depende de cuánto se repita el trabajo. Aquí son 12 tipos en 2.100 peticiones, que es mucha repetición.
