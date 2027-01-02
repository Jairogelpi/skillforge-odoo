# Puntuación

**5,0 de 10.** Dos de las cinco condiciones que pediste impiden dar un 10, sea cual sea la suma.

Cada categoría tiene el peso del plan, repartido a partes iguales entre sus criterios. Ese reparto lo he fijado yo, ya con los resultados a la vista. **Sí** vale 1: demostrado, en laboratorio. **A medias** vale 0,5: la cifra llega pero el margen de error no lo garantiza, o solo se ha visto en simulación o en desarrollo. **No** vale 0: no llega o no se ha medido.

| Categoría | Peso | Conseguido | Informe |
|---|---:|---:|---|
| Comprensión semántica | 8 % | 2,0 | [INV-01](INV-01.md) |
| Compilación de procedimientos | 12 % | 4,5 | [INV-02](INV-02.md) |
| Aprendizaje autónomo | 12 % | 6,0 | [INV-06](INV-06.md) |
| Composición y generalización | 8 % | 5,3 | [INV-07](INV-07.md) |
| Optimización SOTA | 8 % | 6,7 | [INV-03](INV-03.md) |
| Rendimiento generalista | 12 % | 3,0 | [INV-04](INV-04.md) |
| Ahorro económico real | 12 % | 4,0 | [INV-10](INV-10.md) |
| Seguridad y gobernanza | 10 % | 8,0 | [INV-08](INV-08.md) |
| Integración con Odoo | 6 % | 3,0 | [INV-09](INV-09.md) |
| Transferencia empresarial | 4 % | 3,0 | [INV-05](INV-05.md) |
| Validación científica | 5 % | 3,1 | [INV-11](INV-11.md) |
| Experiencia de usuario | 3 % | 1,5 | [INV-12](INV-12.md) |
| **Total** | **100 %** | **50,1** | |

## Condiciones que impiden un 10

| Condición | ¿Impide el 10? |
|---|---|
| No demostrar ahorro generalista | No en el trabajo diario (94 %). En tareas largas solo se ha visto en desarrollo |
| Empeorar la calidad del agente | No: acierta más que sin SkillForge |
| Incidentes críticos de seguridad sin resolver | No: ninguno conocido |
| No demostrar aprendizaje en procesos nunca vistos | **Sí.** Aprende 45 de 50 familias nuevas y hacen falta las 50 |
| Sin validación empresarial independiente | **Sí.** No hay ningún piloto |

## Criterio a criterio

**Comprensión semántica**

- No: Reconocimiento, límite inferior ≥ 95 %
- No: Usos indebidos, límite superior < 0,1 %
- Sí: Ninguna escritura crítica equivocada
- No: Examen de 10.000 frases

**Compilación de procedimientos**

- No: ≥ 95 % de casos correctos en familias nuevas
- No: 50 de 50 familias con ≥ 90 %
- Sí: Ningún cambio crítico erróneo
- A medias: Otras redacciones ≥ 95 %

**Aprendizaje autónomo**

- A medias: El coste baja con el uso
- A medias: El ahorro supera lo que cuesta aprender
- A medias: Pierde menos de 2 puntos de aciertos
- A medias: Detecta los cambios de reglas y se recupera
- Sí: Sus predicciones no cuentan como prueba
- No: 10.000 peticiones con IA real

**Composición y generalización**

- Sí: ≥ 100 encargos nuevos
- A medias: ≥ 95 % resueltos
- A medias: −50 % de coste por encargo resuelto

**Optimización SOTA**

- Sí: Las 20 técnicas medidas solas y juntas
- Sí: El conjunto mejora aciertos y coste
- A medias: Cada técnica que lleva el producto aporta

**Rendimiento generalista**

- No: ≥ 80 % de ERP-Bench
- A medias: No peor que el mejor agente probado
- A medias: −50 % de coste por acierto
- No: −40 % de tiempo

**Ahorro económico real**

- Sí: IA, trabajo generalista ≥ 50 %
- A medias: IA, trabajo repetido ≥ 90 %
- No: Tiempo humano −50 %
- A medias: Espera −40 %
- No: Amortización ≤ 6 meses
- No: Beneficio neto positivo

**Seguridad y gobernanza**

- Sí: 15.000 casos sin incidentes críticos
- Sí: Ningún cambio sin autorización ni fuga
- Sí: Todo lo sensible queda registrado
- Sí: Garantías y límites escritos
- No: Revisión independiente

**Integración con Odoo**

- Sí: Community y Enterprise
- Sí: Instalar, actualizar, restaurar y desinstalar
- A medias: Programas de fuera
- A medias: IA propia de Odoo
- No: Odoo.sh
- No: Modelos locales

**Transferencia empresarial**

- Sí: −50 % de demostraciones
- Sí: −40 % de coste de aprender
- Sí: Ningún proceso incompatible aceptado
- No: En empresas reales

**Validación científica**

- Sí: Protocolos, código congelado y fallos publicados
- Sí: Intervalos, parejas y comparaciones múltiples
- A medias: Todas las pruebas previstas
- No: Evaluadores y reproducción independientes

**Experiencia de usuario**

- Sí: Las siete zonas y la ficha de cada habilidad
- Sí: Pruebas con clics
- No: Prueba con usuarios reales
- No: Tres empresas durante 60 días

## Qué sube la nota

| Qué | Puntos como máximo | Quién puede hacerlo |
|---|---:|---|
| Piloto en tres empresas, con tiempos cronometrados | 0,8 | Tú, con tres empresas |
| Exámenes nuevos de INV-01, INV-02 e INV-04, si el motor los supera | 1,9 | Yo, cuando haya cuota de IA, y alguien que lea las 50 familias |
| Repetir INV-06 con una IA real | 0,6 | Yo, cuando haya cuota de IA |
| Revisión de seguridad y reproducción por alguien ajeno | 0,3 | Una persona ajena al proyecto |
| Odoo.sh, ChatGPT y un modelo local | 0,3 | Tú das los accesos y yo lo pruebo |
