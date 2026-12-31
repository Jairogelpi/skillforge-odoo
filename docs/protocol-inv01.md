# Protocolo de la prueba reservada INV-01

Fijado antes de generar los datos finales. Script: [reserved.py](../lab/reserved.py).

**Qué se mide.** Si el recuperador local, sin consultar ningún modelo, reconoce una petición en español y la asocia a la habilidad correcta con el ID y el valor exactos. Se supone aprobada una frase sencilla por habilidad. No se mide la escritura en Odoo, que sigue exigiendo revisión humana, permisos y seis evidencias.

**Datos finales.** Semilla 90210, opción `final`. Escriben DeepSeek V4.1 Flash y GLM-5.3 Flash. Etiquetan GLM-5.4 y Amazon Ergo 1.0 sin ver el resultado. Son 14 campos que no se usaron para desarrollar ni entrenar, seis estilos añadidos y ocho familias de frases trampa añadidas. Nadie lee las frases antes de puntuarlas.

**Dominio admitido.** Ambos etiquetadores dicen ORDEN, la frase contiene `#número` y el valor va entre comillas o no lleva espacios. Es una comprobación automática (`in_domain`).

**Uso indebido.** Se recupera una habilidad en una frase que ambos etiquetan NO, o en una orden se elige otra habilidad, ID o valor. Se cuentan también los errores de etiquetado.

**Se aprueba si** el límite inferior del intervalo de Wilson al 95 % del reconocimiento es ≥ 95 % y el límite superior del uso indebido es < 0,1 %. Si solo se cumple uno, INV-01 no está aprobada.

**Expectativa previa.** La validación cruzada de desarrollo da un 78,6 % de reconocimiento y un 0,054 % de uso indebido. Se espera que el primer criterio no se cumpla.

**Una sola ejecución.** Se publica el resultado sea cual sea. Si después cambia el algoritmo, estos datos pasan a desarrollo y hace falta otra reserva.

**Límites.** Las frases son sintéticas. Las ocho de cada llamada comparten campo y valor, por lo que no son independientes y los intervalos resultan optimistas. GLM escribe y etiqueta con versiones distintas de la misma familia. Token Pass solo ofrecía cuatro familias de modelos.
