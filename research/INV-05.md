# INV-05: transferencia entre empresas

**Veredicto: APROBADO en laboratorio.** Se cumplen todos los criterios del plan, también entre empresas que tienen campos y documentos propios distintos. No se ha probado en empresas reales.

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

## Empresas con campos y documentos propios

Una empresa enseña nueve procesos sobre siete campos y un documento que ha creado ella. Las otras cinco los tienen a su manera. Nadie usa IA. [Código](../lab/own_bench.py), [procesos](../docs/processes-own2-inv05.json) y [resultados](../docs/transfer-own2-inv05.jsonl).

| Cómo los tiene la otra empresa | Encajan y se usan | No encajan y se rechazan | Casos correctos |
|---|---:|---:|---:|
| Con los nombres que pone Studio | 9 | 0 | 54 de 54 |
| Con nombres en inglés y otros parecidos que engañan | 7 | 2 | 42 de 42 |
| Con otros nombres y otras etiquetas | 9 | 0 | 54 de 54 |
| Le faltan algunos | 4 | 5 | 24 de 24 |
| Algunos son de otro tipo | 5 | 4 | 30 de 30 |
| **Total** | **34** | **11** | **204 de 204** |

- Estos nueve procesos se escribieron con el motor congelado (huella `798ca900…`) y se ejecutaron una vez. Antes solo se comprobó que estaban bien escritos en la empresa que enseña. Con otros nueve se ajustó el producto, también con [204 de 204](../docs/transfer-own-inv05.jsonl) al final.
- El producto propuso 38 equivalencias y las 38 eran correctas. En otros 36 casos no propuso ninguna: o la rellena quien conoce la empresa, o no existe y el proceso se rechaza.
- Ningún proceso llegó a usar un campo equivocado.
- Con 204 aciertos sin fallos, el error real es inferior al 1,5 % con una confianza del 95 %.

## Qué hay en el producto

- Exportación sin datos: lo que es de la empresa se cambia por un hueco que rellena quien lo recibe. Si no se puede quitar, no se exporta.
- Dependencias, equivalencias de modelos y campos, versión, retirada y nueva validación cuando cambia el esquema.
- Un proceso recibido está en pruebas hasta que una persona aprueba un caso en su empresa.
- El archivo lleva una huella que descubre cambios. **No demuestra quién lo escribió:** no hay firma.

## Errores encontrados al medir

- Los mensajes de la rama «si no» hacían fallar la exportación.
- Una cantidad que nunca cambió en los ejemplos se perdía al exportar. Ahora viaja, y el proceso solo se usa con esa misma cantidad.
- Algunas facturas se rechazaban con un falso «ha cambiado desde que se mostró».
- **El asistente fallaba con cualquier documento creado por la propia empresa**, por ejemplo con Studio: buscaba el icono de un módulo que no existe.
- Un nombre técnico parecido ganaba a la etiqueta exacta, y podía proponer el campo equivocado.
- Las etiquetas de los campos propios viajaban sin comprobar si decían el nombre de un cliente.

## Límites

- 3 de los 45 procesos no se exportan, porque dependen de datos que no se pueden separar.
- La primera medición descubrió los errores anteriores. Esta se hizo después, con otros datos pero con los mismos procesos.
- El ahorro cuenta la IA necesaria para aprender, no el tiempo de quien rellena los huecos: 2 procesos los necesitan en cada instalación.
- Las instalaciones son de laboratorio, no empresas.
- Los procesos sobre campos propios están escritos a mano, no por una IA: miden la transferencia, no el aprendizaje.
- Los escribió quien hizo el motor, no un tercero.
