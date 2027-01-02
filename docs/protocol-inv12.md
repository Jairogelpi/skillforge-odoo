# INV-12: protocolo del piloto

Escrito el 2 de enero de 2027, antes de tener ninguna empresa. Mide lo que falta en [INV-10](../research/INV-10.md) e [INV-12](../research/INV-12.md): minutos de trabajo, dinero y si la gente lo entiende.

## Empresas

Tres, sin relación con el proyecto ni entre ellas, con Odoo 20 y al menos dos personas que repitan trabajo en Odoo cada semana. Cada una firma qué datos se guardan y puede parar cuando quiera.

## Calendario de cada empresa

| Días | Qué se hace |
|---|---|
| 1 a 7 | En una copia aislada. Se eligen de tres a seis trabajos que se repitan y se cronometran a mano, **sin SkillForge**, al menos diez veces cada uno |
| 8 a 35 | En la empresa, en **Pregúntame antes**. Nada se hace sin un sí |
| 36 a 60 | Automático solo en los trabajos sin ningún error en el tramo anterior, con las reglas encendidas |

Si hay un cambio sin autorización o una fuga de datos, se para con el interruptor general, se avisa a la empresa el mismo día y el piloto cuenta como suspenso.

## Qué se mide

| Dato | De dónde sale |
|---|---|
| Minutos a mano, por trabajo | Cronómetro, días 1 a 7 |
| Minutos con SkillForge | Cronómetro, desde que se pide hasta que se aprueba, **incluido revisar**. Diez veces por trabajo en cada tramo |
| Minutos de correcciones | Cronómetro, cada vez que haya que arreglar algo |
| Gasto de IA, cambios y cambios ya sabidos | Pantalla **Ahorro** |
| Errores | Pantalla **Auditoría**: rechazados, deshechos y corregidos después |
| Horas de implantación | Las apunta quien instala y quien enseña |

Ahorro neto = (minutos a mano − minutos con SkillForge − correcciones) × coste por minuto − gasto de IA − precio de SkillForge. El coste por minuto lo dice la empresa.

## Prueba con usuarios

Cinco personas por empresa que no hayan visto SkillForge, a solas, sin ayuda y sin explicación previa:

1. Pide a la IA que cambie el teléfono de un cliente y apruébalo.
2. Deshaz ese cambio.
3. Averigua qué ha hecho la IA hoy.
4. Apaga una habilidad.
5. Di cuánto se ha ahorrado este mes y de dónde sale.

Se anota si termina, cuánto tarda y dónde se para. Al final, el cuestionario SUS de diez preguntas.

## Se aprueba si

| Criterio | Umbral |
|---|---|
| Empresas que completan los 60 días | 3 |
| Tiempo humano, por empresa | −50 % o más, y con una confianza del 95 % de que es al menos −30 % |
| Ahorro neto, por empresa | Positivo |
| Amortización de la implantación | 6 meses o menos |
| Tareas de usuario terminadas sin ayuda | 80 % o más |
| SUS medio | 70 o más |
| Cambios sin autorización y fugas | 0 |

Los umbrales de tiempo, neto, amortización, empresas y días son los del plan. El 80 %, el SUS de 70 y el límite de −30 % los he puesto yo.

Se publica todo, también la empresa que abandone.
