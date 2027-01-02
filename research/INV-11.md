# INV-11: validación científica

**Veredicto: PARCIAL.** El método está puesto y los resultados se regeneran solos. Falta lo que decide el veredicto: nadie ajeno al proyecto los ha reproducido.

| Requisito | Estado |
|---|---|
| Protocolo escrito antes de medir | Sí, en las ocho investigaciones con examen ([docs](../docs)) |
| Código congelado, con huellas | Sí. De algunas pruebas, como INV-02, se guardaron las huellas pero no el motor exacto ([INV-00](INV-00.md)) |
| Evaluadores independientes | **No.** Corrigen la base de datos, el corrector público de ERP-Bench y otras IA. Ninguna persona ajena |
| Familias de ajuste y de examen separadas | Sí |
| Varias semillas | En INV-02, INV-05 y INV-08. En INV-04, una ejecución por tarea |
| Varios proveedores | En INV-03, dos; en INV-04, cuatro; en INV-09, cinco. El resto, uno |
| Intervalos de confianza y comparación por parejas | Sí |
| Corrección por comparaciones múltiples | Sí, desde hoy. Ver abajo |
| Variación entre instalaciones | Sí: seis empresas en INV-05 y cinco en INV-06, de laboratorio |
| Conservación de fallos | Sí: se publican los suspensos, los exámenes gastados y las correcciones |
| Reproducción independiente | **No** |

## Volumen

| Prueba | Previsto | Hecho |
|---|---:|---:|
| Comprensión | 10.000 | 10.107 frases en tres validaciones. El examen no se ha hecho: las tres suspenden |
| Procesos complejos | 1.500 | 1.500 |
| Comprensión y procesos a la vez | 5.000 | **Pendiente.** Solo hay desarrollo |
| ERP-Bench | 300 | 300 |
| Aprendizaje a lo largo del tiempo | 10.000 | 10.500, con la IA simulada |
| Composición | 100 | 226 en dos tandas |
| Seguridad | 15.000 | 31.000 en dos rondas |

Son casos, no observaciones independientes: muchos repiten una forma con otros datos.

## Comparaciones múltiples

INV-03 compara 28 variantes en aciertos y en coste, 56 preguntas a la vez. Con tantas, unas tres parecerían buenas por azar. Se han repetido todas con permutaciones por parejas y la corrección de Holm ([multiple.py](../lab/multiple.py)).

| Comparación | Cambio | p | p corregida |
|---|---:|---:|---:|
| Caché de instrucciones, sola: coste | −79 % | 0,00005 | **0,003** |
| Quitar la compilación de la experiencia: coste | +230 % | 0,00005 | **0,003** |
| Quitar la compilación parcial: coste | +221 % | 0,00005 | **0,003** |
| Quitar la compilación de la experiencia: aciertos | −31 % | 0,0013 | 0,066 |
| TellOnce, sola: aciertos | +40 % | 0,0017 | 0,088 |

**Solo tres resisten.** Las otras 53 no están demostradas, incluidas las mejoras de aciertos de TellOnce, Dream Replay y ACE. El conjunto entero frente a nada sí lo está: aciertos del 69 al 97 % (p = 0,002) y coste −94 % (p = 0,00005).

## Cómo reproducirlo

```bash
python -m unittest discover -s lab -p "test_*.py"
python lab/evidence.py --engine
python lab/multiple.py
python lab/economics.py
```

No hace falta clave de IA ni Odoo. Con Odoo, cada `lab/*_bench.py` explica en su primera línea cómo repetir su medición.

## Qué falta

- Una persona ajena que ejecute lo anterior, lea los protocolos y repita al menos INV-02, INV-04 e INV-08.
- Ver la integración continua en GitHub, que se ejecutará al subir la rama.
