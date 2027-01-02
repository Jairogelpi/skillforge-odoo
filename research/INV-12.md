# INV-12: experiencia de usuario y empresas reales

**Veredicto: INCONCLUSO.** La interfaz está hecha y probada con clics en un navegador. No hay ningún piloto ni ninguna prueba con usuarios, que es lo que pide el plan para aprobar.

## Interfaz

| Zona del plan | En el producto |
|---|---|
| Inicio | Lo que espera un visto bueno, lo último hecho y por dónde seguir |
| Asistente | Hablar con Odoo |
| Habilidades | Lo que sabe hacer, respuestas sin IA, cambios aprendidos y procesos compartidos |
| Aprendizaje | Correcciones repetidas y guías |
| Aprobaciones | Lo que espera y las reglas |
| Ahorro | Gasto, ahorro y de dónde sale |
| Auditoría | Todo lo que se ha hecho, sellado |

Cada habilidad enseña lo que pide el plan: qué hace, de quién aprendió, cuántas veces ha funcionado y fallado, cuándo falló, qué condiciones necesita, qué dinero y tiempo ha ahorrado, un botón para apagarla y otro para volver a una versión anterior.

## Pruebas

- Siete recorridos con clics en Chrome, en Community y en Enterprise: elegir reglas, pedir un cambio, aprobarlo y deshacerlo, guardar una respuesta, ver el ahorro, consultar la auditoría, apagar y encender una habilidad y toparse con una regla. Todos pasan.
- Textos en español e inglés, sin ninguno pendiente.

Un recorrido comprueba que los botones funcionan. No dice si una persona los entiende.

## Qué falta

| Requisito | Estado |
|---|---|
| Tres empresas independientes | 0 |
| 60 días de uso | 0 |
| Beneficio económico neto | Sin medir ([INV-10](INV-10.md)) |
| Empleados que lo usan sin ayuda constante | Sin medir |
| Prueba de usabilidad con usuarios reales | Sin hacer |
| Cero incidentes críticos | Solo en laboratorio ([INV-08](INV-08.md)) |

Los dos informes de piloto que hay en `docs/` son de la primera versión, que era otro producto. No cuentan aquí.

## Siguiente paso

El [protocolo del piloto](../docs/protocol-inv12.md) ya está escrito: calendario, qué se cronometra, cinco tareas para los usuarios y con qué cifras se aprueba. Falta la primera empresa.
