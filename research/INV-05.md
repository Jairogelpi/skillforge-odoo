# INV-05: transferencia entre empresas

**Veredicto: PARCIAL.** En las cinco instalaciones se cumplen los cuatro umbrales. Falta probarlo entre empresas con campos propios distintos: la quinta instalación no tiene ninguno, y esa adaptación solo la cubre una prueba unitaria.

## Cómo se ha medido

Los procesos son los que aprendió una instalación en [INV-02](INV-02.md). El producto los exporta a un archivo y se instalan en cinco Odoo nuevos que no han aprendido nada. En cada uno, una persona aprueba una demostración y después llegan seis peticiones con datos que nadie ha visto. El resultado se compara con el de la misma operación escrita a mano con el ORM. [Código](../lab/transfer_bench.py), [procesos](../docs/processes-inv05.json) y [resultados](../docs/transfer-inv05.jsonl).

| Instalación | Compatibles | Incompatibles, todos rechazados | Casos correctos |
|---|---:|---:|---:|
| Distribución | 42 | 0 | 252 de 252 |
| Fabricación | 42 | 0 | 252 de 252 |
| Comercio | 32 | 10 | 192 de 192 |
| Servicios | 38 | 4 | 228 de 228 |
| A medida | 42 | 0 | 252 de 252 |
| **Total** | **196** | **14** | **1.176 de 1.176** |

| Criterio | Objetivo | Medido |
|---|---:|---:|
| Demostraciones | −50 % | **−67 %** (588 → 196) |
| Coste de IA para aprender | −40 % | **−100 %** (0,0987 USD → 0) |
| Nombres u otros datos de la empresa en el archivo | 0 | **0** |
| Procesos incompatibles aceptados | 0 | **0 de 14** |

Con 1.176 aciertos sin fallos, la tasa real de error es inferior al 0,26 % con una confianza del 95 %, para procesos y datos como estos.

## Qué hay en el producto

- Exportación sin datos: lo que es de la empresa se cambia por un hueco que rellena quien lo recibe. Si no se puede quitar, no se exporta.
- Dependencias, equivalencias de modelos y campos, versión, retirada y nueva validación cuando cambia el esquema.
- Un proceso recibido está en pruebas hasta que una persona aprueba un caso en su empresa.
- El archivo lleva una huella que descubre cambios. **No demuestra quién lo escribió:** no hay firma.

## Errores encontrados al medir

- Los mensajes de la rama «si no» hacían fallar la exportación.
- Una cantidad que nunca cambió en los ejemplos se perdía al exportar. Ahora viaja, y el proceso solo se usa con esa misma cantidad.
- Algunas facturas se rechazaban con un falso «ha cambiado desde que se mostró».

## Límites

- 3 de los 45 procesos no se exportan, porque dependen de datos que no se pueden separar.
- La primera medición descubrió los errores anteriores. Esta se hizo después, con otros datos pero con los mismos procesos.
- El ahorro cuenta la IA necesaria para aprender, no el tiempo de quien rellena los huecos: 2 procesos los necesitan en cada instalación.
- Las cinco son instalaciones de laboratorio, no empresas.
