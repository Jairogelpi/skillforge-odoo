# INV-00: infraestructura científica

**Veredicto: PARCIAL.** Las cifras publicadas se regeneran desde los datos y una regresión del lector se detecta sola. La integración continua pasa en GitHub. El motor exacto de algunas pruebas no se guardó.

**Hipótesis.** Las cifras de cada experimento se pueden volver a obtener desde sus datos, con el código exacto que se midió.

**Protocolo.** [registry.json](registry.json) guarda la huella de cada archivo de datos, el commit del motor, el uso del conjunto y el resultado. [evidence.py](../lab/evidence.py) lo recalcula todo y falla si algo cambia. Con `--engine` mide también el lector de la copia de trabajo y falla si empeora.

**Referencia.** Commit 7e4e376, versión 20.0.2.7.0.

**Conjuntos.**

| Uso | Regla |
|---|---|
| Desarrollo | Se puede mirar y usar para ajustar |
| Confirmación | Se genera después de congelar el programa, se ejecuta una vez y se publica |
| Confirmación gastada | Pasa a desarrollo y no vuelve a servir para aprobar nada |

Cada criterio de aprobación:

| Criterio | Estado |
|---|---|
| Los resultados se regeneran desde la evidencia | Sí, los registrados |
| Ningún experimento usa por error soluciones reservadas | Los protocolos fijan huellas antes de generar los datos. Es una regla de trabajo, no un bloqueo técnico |
| Cada cambio del motor muestra qué mejora o empeora | Solo el lector local, de forma automática. Los flujos necesitan Odoo y se miden a mano |
| Una ejecución se reproduce desde el commit exacto | INV-01, sí. INV-02B, con un parche publicado. **INV-02, no**: se publicó ya con correcciones y la versión medida se ha perdido, aunque aquí ponía que sí. Las cifras de las demás se recalculan desde sus datos, pero no todas guardaron el motor exacto |

**Limitaciones.** El flujo de trabajo [evidence.yml](../.github/workflows/evidence.yml) [pasa en GitHub](https://github.com/Jairogelpi/skillforge-odoo/actions/runs/53322877565) desde el 2 de enero de 2027. No ejecuta las pruebas de Odoo, que se pasan a mano. Las cifras con IA se recalculan desde las respuestas guardadas; repetir las llamadas puede dar otras.
