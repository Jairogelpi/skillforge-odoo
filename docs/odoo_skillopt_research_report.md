# Odoo SkillOpt — Research SOTA de Producto, Científico, Matemático y Viabilidad

> **Fecha de captura y análisis:** 2026-12-29  
> **Metodología aplicada:** `product-research` (hechos trazables vs. inferencias explícitas, sin cifras fabricadas), `market-analysis` (encuadre de categoría, dimensionamiento *bottom-up* con rangos y niveles de confianza `H`/`M`/`L`, análisis de competencia y su próximo movimiento) y verificación técnica contra `odoo-20` (Python 3.14, Owl 3, `ir.access`, `ai_agentic`, `ai_mcp`).

---

## Resumen Ejecutivo (Veredicto Directo)

| Planteamiento | Veredicto | Razón clave |
|---|---|---|
| **Módulo de Odoo que solo envuelve Microsoft SkillOpt** | **5/10 — No construir así** | Choca contra el modelo cerrado de `ai.api.odoo.com` (IAP a 1 €/crédito), no resuelve gobernanza/permisos ni mutaciones peligrosas (`H4` en tu propio TFM = 19,0 % de mutaciones no autorizadas) y no puede hacer *replay* seguro dentro de la BD de producción. |
| **Plataforma híbrida: Módulo fino en Odoo 20 + Sidecar externo (`ERP Agent OS` + `SkillOpt-Sleep` + `skillc`)** | **9/10 — Oportunidad real y diferenciada** | Ataca el mayor punto de dolor del ecosistema Odoo 20 (IA nativa cara, cerrada, sin BYOK/local y con *Self Update* sin validación) y combina 3 piezas que hoy **ningún competidor** integra: **evolución nocturna con *gate* de regresión + gobernanza determinista + compilación progresiva a código (`X0–X5`)**. |
| **Fusión inmediata con Hybrid CKS v2** | **Pausa hasta auditar código/spec** | No existe repositorio público indexado de *Hybrid CKS v2*. Antes de sumar una 6.ª pieza al stack, hay que comprobar si resuelve el cuello de botella real (`H5`: 41,1 % de *false reuse* en recuperación) o si duplica `OdooGraph` + `skillc C3` + `pgvector`. |

---

## Parte I — Research de Producto y Mercado

### 1. Encuadre de Categoría (Category Boundary)

- **Qué ES:** Una **plataforma de evolución continua, gobernanza y compilación de habilidades (*SkillOps / AgentOps*) para agentes de IA sobre Odoo ERP**.
- **Qué NO ES (excluido explícitamente):**
  - No es un puente MCP más para conectar Claude/ChatGPT a Odoo (mercado ya comoditizado entre 0 € y 100 €).
  - No es un optimizador genérico de prompts para chatbots de soporte.
  - No es un ERP alternativo ni un sustituto de los módulos contables/comerciales deterministas de Odoo.

### 2. La Realidad de Odoo 20 Enterprise AI (El "Wedge" Comercial)

Datos verificados a octubre–diciembre de 2026:

1. **Solo Enterprise + Plan Custom obligatorio:** Los 51 módulos `ai_*` (núcleo `ai_agentic`, `ai_mcp`, `ai_fields`) tienen licencia `OEEL-1` (0 módulos en Community) y exigen **Plan Custom** — instalar la app AI en Plan Standard dispara un *upsell* automático a Custom para **todos** los usuarios de la instancia ([Odoo 20 Docs](https://www.odoo.com/documentation/20.0/applications/productivity/ai.html), [GB Technology](https://gb-technology.com/en/blog/erp-and-odoo-news-2/odoo-20-s-ai-powerful-closed-and-enterprise-only-why-many-companies-will-think-twice-124)). En la tarifa 2026 esto supone pasar de ~24,90–35,10 €/$/usuario/mes a ~27,90–61,10 €/$/usuario/mes según región ([iVentureTeam](https://iventureteam.com/blog/odoo-20-ai-features-and-iap-credits-monthly-cost-breakdown/)).
2. **Doble cobro (IAP Credits):** Todas las llamadas nativas de agentes y acciones programadas consumen créditos IAP a **1,00 €/crédito** ([iVentureTeam](https://iventureteam.com/blog/odoo-20-ai-features-and-iap-credits-monthly-cost-breakdown/)). Un agente diario puede consumir fácilmente 44–110 €/mes por flujo, sin tasa publicada por ejecución.
3. **Sistema cerrado sin elección de modelo:** En Odoo 20 se eliminó el campo `ai.agent.llm_model` y `LLMApiService`. Todo pasa por `https://ai.api.odoo.com` con protocolo IAP propietario. **No se puede usar clave propia (BYOK) ni modelos locales/on-premise** ([GB Technology](https://gb-technology.com/en/blog/erp-and-odoo-news-2/odoo-20-s-ai-powerful-closed-and-enterprise-only-why-many-companies-will-think-twice-124)).
4. **Limitación crítica de *Self Update* nativo:** *Self Update* en Odoo 20 permite que un agente proponga cambios de instrucciones, skills y triggers desde el chat sujetos a aprobación manual ([Odoo 20 Docs](https://www.odoo.com/documentation/20.0/applications/productivity/ai/agents/build_agent.html)). **No tiene** *replay* de trazas históricas, **no tiene** conjunto de validación *held-out*, **no detecta regresiones**, **no optimiza tokens** y **no evalúa resultados económicos**. Como demuestra el propio paper de Microsoft *SkillOpt-Sleep*, la autoedición sin *validation gate* puede colapsar la precisión en picado (**−52,8 puntos**, de 0,554 a 0,026 en 5 noches).

### 3. Mapa Competitivo (Captura: 2026-12-29)

| Competidor | Segmento | Modelo de precio | Qué hace bien | Qué NO cubre (y por qué) | Próximo movimiento probable (Inferencia) |
|---|---|---|---|---|---|
| **Odoo 20 Native AI (`ai_agentic`)** | Odoo Enterprise Custom | Licencia Custom + 1 €/crédito IAP | Integración nativa total (`ai.session`, `ai.tool`, `pgvector`, *Self Update* con aprobación) | Sin BYOK/local, sin *validation gate*, sin detección de regresiones, sin compilación a código determinista. Estructuralmente atado a ingresos IAP. | Mejorar *Self Update* con memoria básica; improbable que abra BYOK o reduzca consumo de créditos drásticamente. |
| **OCA `ai_oca_mcp`** ([OCA](https://odoo-community.org)) | Odoo Community & Enterprise | Open Source (AGPL-3, 0 €) | MCP estándar con OAuth 2.1 y tokens personales | Solo transporte/exposición de herramientas; cero aprendizaje, cero evaluación, cero compilación. | Ampliar cobertura de modelos/herramientas Odoo 20. |
| **Odient MCP / KSROlabs / App Store MCPs** | Partners y pymes Odoo.sh / On-prem | 78–690 € pago único o comercial | Firewalls de escritura, 130+ tools, dashboards | Agentes estáticos; dependen 100 % del prompt manual y queman tokens en cada ejecución. | Añadir plantillas de agentes verticales por industria. |
| **Pantalytics MCP Pro** | Odoo Online (SaaS) | 0–100 €/mes | Funciona sin instalar módulos en Odoo Online | Proxy externo sin acceso profundo a eventos/ORM ni sandbox de *replay*. | Añadir workflows predefinidos tipo n8n. |
| **SAP Joule / Salesforce Agentforce / MS Copilot Studio** | Gran empresa (S/4HANA, CRM, Dynamics) | $0.10–$2/acción o $200/mes por 25k créditos | Gobernanza corporativa, HITL, escala | Fuera del ecosistema Odoo; aprendizaje limitado a RAG/feedback manual por restricciones SOX; sufren inflación de créditos por bucles multi-paso. | Introducir optimizadores estilo SkillOpt en Azure AI Foundry / Copilot Studio. |

> **Brecha demostrable (*Whitespace*):** Hoy existen **0 competidores** en el ecosistema Odoo que ofrezcan **aprendizaje nocturno validado contra regresiones + gobernanza contractual de mutaciones + compilación progresiva de skills a ejecución determinista (reduciendo el coste de tokens en producción)**.

### 4. Dimensionamiento de Mercado (*Bottom-Up* Anclado)

Datos primarios del ecosistema Odoo (2025–2026):
- **Base global:** ~28 M de usuarios totales (~20 % de pago ≈ 5,6 M), **170.000–250.000+ organizaciones**, facturación Odoo de **620 M€ (2025)** proyectada a **~940 M€ (2026)**, valoración **10.000 M€** ([Dealroom / InsightfulERP / Multiples](https://dealroom.co)). *(Confianza: M — múltiples fuentes secundarias convergentes).*
- **Red de partners oficiales:** **~23.000 partners** a nivel global ([Dealroom](https://dealroom.co)), con proyectos típicos de implementación entre $5k y $120k+. *(Confianza: M).*

**Cálculo *Bottom-Up* (B2B vía Partners Odoo + Empresas Odoo.sh / On-Premise):**
- **Población alcanzable inicial (SAM — Partners activos con clientes Custom/On-Prem/Odoo.sh que despliegan automatización/IA):**
  - Estimación conservadora: 10 %–20 % de los 23.000 partners = **2.300 – 4.600 partners** *(Confianza: L — supuesto de penetración de IA en canal)*.
  - Empresas medianas/grandes en Odoo.sh / On-Premise (donde pueden instalarse módulos y ejecutarse sandboxes): 15 %–25 % de 170k–250k orgs = **25.500 – 62.500 empresas** *(Confianza: L)*.
- **ARPU realista:**
  - Licencia Partner (multi-cliente, biblioteca reutilizable anonimizada): **300 – 800 €/mes** (3.600 – 9.600 €/año).
  - Licencia Empresa directa (con ahorro demostrable en IAP/tokens y horas contables/comerciales): **200 – 600 €/mes** (2.400 – 7.200 €/año).
- **SAM anual estimado:**
  - Vía Partners: $2.300 \times 3.600\text{ €}$ a $4.600 \times 9.600\text{ €} \Rightarrow$ **8,3 M€ – 44,2 M€/año** *(Confianza: L)*.
  - Vía Empresas directas: $25.500 \times 2.400\text{ €}$ a $62.500 \times 7.200\text{ €} \Rightarrow$ **61,2 M€ – 450 M€/año** *(Confianza: L)*.
- **SOM realista (Año 1–2, foco España/LATAM/UE + partners Gold/Silver):** 25–80 partners o 50–150 empresas = **150 k€ – 750 k€ ARR**.

### 5. Economía Unitaria y la "Trampa del Coste Nocturno"

> [!WARNING]
> **Riesgo económico crítico que casi nadie calcula:** Ejecutar `SkillOpt-Sleep` cada noche implica correr $K$ *dream rollouts* (ej. $K=5$) + reflexión con un modelo frontera (ej. GPT-5.5 / Claude Opus) + re-evaluación completa sobre $D_{\text{sel}}$ para cada candidato. Si solo optimizas prompts en texto, **el coste de entrenamiento nocturno puede superar el ahorro diario de tokens** en pymes con bajo volumen.

**Cómo se invierte la ecuación (la ventaja única de tu stack):**
1. **Asimetría de modelos (probada en SkillOpt):** Entrenar de noche con un modelo frontera para desplegar de día en un modelo pequeño/barato (`GPT-5.4-nano`, `Qwen3.5-4B`, `DeepSeek-V4-Flash`). En el paper de Microsoft, los modelos pequeños ganan **~2× más** (+11,9 pts vs +6,0 pts en *Sleep*, +26,7 pts en *batch*).
2. **Compilación progresiva con `skillc` (`X0–X5`):** Una vez que SkillOpt estabiliza un procedimiento (ej. comprobar FEE, detectar facturas duplicadas), `skillc` lo compila a **`X1` (Program IR determinista)** o **`X0` (caché exacta SHA-256 con invalidación selectiva)**. El coste marginal por ejecución cae a **~0 € y 0 tokens**, amortizando el coste nocturno en días.
3. **Disparo por deriva (*Drift-triggered Sleep*), no por reloj fijo:** En lugar de optimizar cada noche aunque no haya errores, ejecutar el ciclo de consolidación solo cuando el *error rate* o las correcciones humanas superen un umbral estadístico.

---

## Parte II — Research Científico y Matemático (Frontera SOTA 2025–2026)

### 1. Estado del Arte (Papers 2025–2026)

| Framework | Publicación / Referencia | Mecanismo central | Resultados clave | Qué aporta a tu proyecto |
|---|---|---|---|---|
| **SkillOpt** | NeurIPS 2026 Spotlight ([arXiv:2605.23904](https://arxiv.org/abs/2605.23904)) | Optimizador en espacio de texto con *minibatch reflection*, presupuesto de edición $L_t$ (coseno), *validation gate* en $D_{\text{sel}}$, *rejected-edit buffer* y *slow/meta update*. | Mejor o empatado en **52/52 celdas** vs humano, TextGrad, GEPA, EvoSkill. +38,9 pts en SpreadsheetBench, +39,0 pts en OfficeQA. **0 overhead en inferencia.** | Motor principal de optimización de skills procedimentales con disciplina reproducible. |
| **SkillOpt-Sleep** | Microsoft v0.2.0 ([docs/sleep](https://microsoft.github.io/SkillOpt/docs/sleep/)) | `harvest → mine → replay (K=5 dream rollouts) → recall_k → consolidate → gate_no_regression → stage`. | Sin *gate*: colapso de **−52,8 pts**. Con *gate* + *diverse rollouts* + *recall*: subida monotónica (+11,9 pts en nano). | Base del ciclo nocturno y prueba empírica de por qué el *gate* de no-regresión es innegociable. |
| **AgentOpt: Resource2Skill, EvalOpt, EnvOpt** | Microsoft Research 2026 ([arXiv:2606.29538](https://arxiv.org/abs/2606.29538), [arXiv:2612.02431](https://arxiv.org/abs/2612.02431), [arXiv:2611.41901](https://arxiv.org/abs/2611.41901)) | `Resource2Skill`: destila tutoriales/acciones humanas en skills ejecutables. `EvalOpt`: evoluciona evaluadores desde preferencias humanas por pares. `EnvOpt`: cierra el bucle generando entornos de entrenamiento. | Supera jueces LLM estáticos y destila flujos de software complejos (Excel, CAD). | **`Resource2Skill`** resuelve tu Caso 3 (aprender de empleados); **`EvalOpt`** resuelve el evaluador de criterios de negocio ambiguos. |
| **GEPA / MEM-GEPA** | ICLR 2026 ([arXiv:2507.19457](https://arxiv.org/abs/2507.19457)) & Dec 2026 ([arXiv:2612.40020](https://arxiv.org/abs/2612.40020)) | Evolución genética con frontera de Pareto + reflexión en lenguaje natural + Memoria de Mutaciones (MEM). | Supera a GRPO (RL) por +6–20 % usando **35× menos rollouts**; supera a MIPROv2 por >10 %. | **Optimización multi-objetivo Pareto** (precisión vs. tokens vs. llamadas a herramientas) + memoria persistente de mutaciones entre noches. |
| **ACE (Agentic Context Engineering)** | ICLR 2026 ([arXiv:2510.04618](https://arxiv.org/abs/2510.04618)) | Playbooks de *bullets* atómicos con contadores (`helpful`/`harmful`), actualizaciones delta incrementales y *grow-and-refine*. | Evita *brevity bias* y *context collapse*; +10,6 % en agentes y +8,6 % en finanzas; iguala a IBM CUGA en AppWorld con DeepSeek-V3.1. | Estructura ideal para memoria empresarial viva (evita que reescribir el prompt borre reglas contables críticas como los anticipos de Jimmy Boyd). |
| **MCE (Meta Context Engineering)** | ICML 2026 ([arXiv:2601.21557](https://arxiv.org/abs/2601.21557)) | Optimización bi-nivel: co-evoluciona tanto las *skills* de ingeniería de contexto como los artefactos de contexto (archivos y código). | +89,1 % ganancia relativa media offline (vs 70,7 % ACE, 61,5 % GEPA, 48,6 % MIPROv2). | Permite optimizar conjuntamente **código + contexto + prompt** (puente directo hacia `skillc`). |
| **Maestro** | [arXiv:2509.04642](https://arxiv.org/abs/2509.04642) | Optimización conjunta de grafo de agentes y configuración de nodos bajo presupuesto explícito de tokens/rollouts. | Supera a GEPA (+4,9 %) y MIPROv2 (+12 %) con menos rollouts. | Aplica cuando el fallo es **estructural** (ej. falta un paso de verificación o subagente), no solo de redacción del prompt. |
| **CATTS** | UC Berkeley ([EECS-2026-75](https://www2.eecs.berkeley.edu/Pubs/TechRpts/2026/EECS-2026-75.pdf)) | *Confidence-Aware Test-Time Scaling*: asigna cómputo extra solo cuando la entropía / margen top-1 vs top-2 indica incertidumbre. | +11,8 % sobre *majority voting* con menos tokens. | En ERP: si el agente duda en una operación contable/comercial, escala a verificación o pide aprobación humana (*abstention*). |

---

### 2. Formulación Matemática SOTA del Sistema Propuesto

SkillOpt original (Ec. 1–3 de arXiv:2605.23904) optimiza un único escalar $r(s) \in [0,1]$ sobre un documento plano `skill.md`. **En un ERP real eso es insuficiente** por tres motivos: (1) existen múltiples objetivos en conflicto (precisión vs. tokens vs. latencia), (2) una regresión en una regla financiera crítica es inaceptable aunque suba la media, y (3) un solo *seed* tiene varianza de $\pm 1,5\text{–}3$ puntos (reconocido explícitamente en `SkillOpt/docs/sleep/RESULTS.md`).

Propongo formalizar el sistema como un **Optimizador Neuro-Simbólico Multi-Objetivo con Restricciones Duras (CMO-SkillOpt)**:

#### A. Estado Entrenable Híbrido (Skill Tuple)
En lugar de un texto plano $s$, cada habilidad versionada es una 4-tupla:
$$s = \big(\pi_{\text{text}},\; \mathcal{C}_{\text{contract}},\; \Phi_{\text{IR}},\; \mathcal{B}_{\text{ACE}}\big)$$
donde:
- $\pi_{\text{text}}$: instrucciones procedimentales optimizadas por SkillOpt (`best_skill.md`).
- $\mathcal{C}_{\text{contract}}$: contrato determinista de `ERP Agent OS` (esquema de argumentos, clase de riesgo $R_0/R_1/R_2$, precondiciones, política `ALLOW/DENY/REQUIRE_APPROVAL`, postcondiciones).
- $\Phi_{\text{IR}}$: representación compilada en `skillc` con política de enrutamiento de coste $X_0 \dots X_5$ (caché SHA-256 $\to$ Program IR determinista $\to$ modelo local $\to$ LLM frontera).
- $\mathcal{B}_{\text{ACE}}$: conjunto de *bullets* de conocimiento empresarial con contadores `(helpful, harmful)` y enlaces a entidades de `OdooGraph`.

#### B. Función de Recompensa Empresarial Neuro-Simbólica (Resolviendo el "Oráculo de Negocio")
Para una tarea $x$, estado inicial del ERP $\Sigma_0$, trayectoria $\tau(s)$ y estado final $\Sigma' = \mathcal{T}(\Sigma_0, \tau(s))$:
$$R_{\text{biz}}(x, \tau) = \underbrace{\mathbb{I}\big[\text{PolicySafe}(\tau, \mathcal{C})\big]}_{\text{ERP Agent OS}} \cdot \underbrace{\mathbb{I}\big[\text{PostCond}(\Sigma', \mathcal{C})\big]}_{\text{Relectura independiente}} \cdot \Big( w_{\text{det}} \cdot R_{\text{det}}(\Sigma', x) + (1 - w_{\text{det}}) \cdot R_{\text{evalopt}}(\tau, \Sigma', x) \Big)$$
- Si se viola cualquier política de seguridad o postcondición, $R_{\text{biz}} = 0$ (veto multiplicativo).
- $R_{\text{det}}(\Sigma', x) \in [0,1]$: **invariantes económicos y contables deterministas** en Python/SQL (ej. $\text{margen}(\text{SO}) \ge \text{FEE}_{\min}$, $\sum \text{debe} = \sum \text{haber}$, inexistencia de factura duplicada por `(partner_id, ref, amount_total)`).
- $R_{\text{evalopt}}(\tau, \Sigma', x) \in [0,1]$: juez evolucionado tipo **EvalOpt** entrenado con preferencias por pares a partir de las correcciones reales de los responsables en Odoo.

#### C. Problema de Optimización Multi-Objetivo con *Gate* Estadístico de No-Regresión
En cada ciclo nocturno $t$, con presupuesto de edición cosenoidal $L_t = \left\lceil L_{\min} + \frac{1}{2}(L_{\max} - L_{\min})\left(1 + \cos\frac{\pi t}{T}\right) \right\rceil$, buscamos candidatos $s' \in \mathcal{C}_t(D_{\text{tr}})$ que dominen en el frente de Pareto (estilo GEPA):
$$\max_{s' \in \mathcal{C}_t} \; J(s') = \frac{1}{|D_{\text{sel}}|} \sum_{x \in D_{\text{sel}}} \Big[ R_{\text{biz}}(x, \tau(s')) - \lambda_{\text{tok}} \frac{\text{Tok}(\tau(s'))}{T_0} - \lambda_{\text{tool}} \frac{\text{Calls}(\tau(s'))}{C_0} \Big]$$
sujeto a **tres compuertas obligatorias de promoción**:
1. **Cero regresiones críticas (duro):**
   $$\forall x \in D_{\text{crit}}, \quad R_{\text{det}}(\Sigma'(s'), x) \ge R_{\text{det}}(\Sigma'(s_{\text{curr}}), x) \quad \land \quad \text{UnauthMut}(s', D_{\text{adv}}) = 0$$
2. **Significancia estadística contra ruido estocástico (resuelve la varianza de 1 *seed* de SkillOpt):**
   Para $m$ repeticiones por tarea en $D_{\text{sel}}$, exigir que el **límite inferior de confianza de Wilson** (que ya implementas en `skillc C2`) o una prueba pareada (McNemar / bootstrap pareado a $\alpha = 0,05$) satisfaga:
   $$L_{\text{Wilson}}\big(\hat{p}(s'), n, \alpha\big) \ge \hat{p}(s_{\text{curr}}) - \delta_{\text{NI}} \quad \land \quad \Delta J(s', s_{\text{curr}}) > \epsilon_{\text{min}}$$
3. **Aprobación humana y versionado inmutable** (integrado con el flujo de aprobación de Odoo / `ERP Agent OS`).

#### D. Conexión Directa con las Brechas Empíricas de tus Propios Repositorios
Tu propio TFM (`Jairogelpi/erp_skills`, `docs/results-v2.1.md`, 21.478 observaciones) ya identificó exactamente dónde fallan los sistemas actuales:
- **Brecha `H4` (19,0 % de mutaciones no autorizadas en escenarios peligrosos vs objetivo < 5 %):** Usar escenarios peligrosos como $D_{\text{adv}}$ dentro del *validation gate* de SkillOpt + `gate_no_regression` permite atacar directamente la tasa de fallos de reconocimiento de peligro, combinándolo con el confinamiento contractual (que ya logró **0/1.530** mutaciones fuera de contrato en InjecAgent).
- **Brecha `H5` (precisión de recuperación selectiva 0,589; *false reuse* 0,411):** Sustituir el prompt monolítico por *bullets* indexados estilo **ACE** + grafos de relaciones (`OdooGraph`) + abstención por entropía (**CATTS**).
- **Brecha `skillc C5` (manifiestos manuales `skillc.manifest.json`):** Las trazas ganadoras y el `best_skill.md` validado por SkillOpt son la entrada exacta para que el compilador `C5` de `skillc` descomponga cada paso en `EXECUTE` (determinista `X1`) vs `DECIDE`/`GENERATE` (LLM `X2–X5`).

---

## Parte III — Evaluación Sincera y Arquitectura Recomendada para Odoo 20

### 1. ¿Cómo lo veo? (Respuesta 100 % honesta)

1. **La tesis central es científicamente sólida y comercialmente valiosa:** El paper de Microsoft (NeurIPS 2026 Spotlight) valida que optimizar skills en espacio de texto con *validation gate* y *replay* nocturno funciona de verdad (+19 a +39 puntos en tareas procedimentales), y tu combinación con `ERP Agent OS` (gobernanza/postcondiciones) y `skillc` (compilación a código/caché) **resuelve los dos defectos reales de SkillOpt en empresa**: seguridad de mutaciones y coste recurrente de tokens.
2. **NO lo construyas como un "monolito dentro de Odoo":**
   - Un módulo de Odoo no debe ejecutar bucles de *dream rollouts* ni depender de `ai.api.odoo.com` (IAP) para entrenar: te arruinarías en créditos IAP y bloquearías *workers* de Odoo.
   - Tampoco puedes hacer *replay* de operaciones de negocio sobre la base de datos de producción.
3. **SÍ es un producto muy potente como arquitectura "Módulo Fino en Odoo 20 + Sidecar de Evolución/Compilación":**
   - **Módulo Odoo 20 (`odoo_skillopt`):** Ligero, conforme a Odoo 20 (`ir.access.csv`, Python 3.14, Owl 3 con `proxy`/`signal`/`useProps`, `ai.tool` / `ir.actions.server` con `use_in_ai=True` o puente `ai_mcp`). Su trabajo es:
     1. **Capturar trazas y correcciones humanas** (qué pidió el usuario, qué hizo el agente, qué editó después el responsable en el registro de Odoo — *diff* automático en `mail.tracking.value`!).
     2. **Panel de supervisión y aprobación** (ver diffs de `skill.md`, métricas de validación, aprobar o hacer *rollback* en 1 clic).
     3. **Ejecutar las skills activas** (ya sea inyectando el `best_skill.md` en `ai.skill` de Odoo 20 o enrutando vía `ERP Agent OS` + `skillc` con BYOK/modelo local).
   - **Sidecar Nocturno (`SkillOpt-Sleep` + `ERP Agent OS` + `skillc`):** Corre fuera de Odoo (Docker/worker nocturno).
     - **Truco técnico clave para el Sandbox en Odoo:** En PostgreSQL, clonar una BD de pruebas limpia desde una plantilla anonimizada mediante `CREATE DATABASE odoo_replay_xxx TEMPLATE odoo_sandbox_tpl` tarda **segundos**, permite reproducir operaciones reales de Odoo 20 con total aislamiento y se destruye al terminar (`DROP DATABASE`), garantizando **0 impacto en producción**.

```mermaid
flowchart LR
    subgraph O20["Odoo 20 (Producción)"]
        U["Empleados / Responsables"] --> A["Agente (ai_agentic o BYOK/MCP)"]
        A --> G["ERP Agent OS (Políticas, Aprobación, Postcondiciones)"]
        G --> ORM["ORM Odoo + mail.tracking.value"]
        ORM --> T["Telemetry & Human-Correction Harvester"]
    end

    subgraph SLEEP["Sidecar Nocturno (SkillOpt-Sleep + skillc)"]
        T --> M["Mining + Recall (ACE Bullets / OdooGraph)"]
        M --> OPT["SkillOpt + GEPA Pareto (Modelo Frontera)"]
        OPT --> SB["Sandbox Odoo 20 (PG TEMPLATE Clone)"]
        SB --> EV["Oráculo Híbrido (Invariantes Python/SQL + EvalOpt)"]
        EV -->|"Gate OK (Wilson + 0 Regresiones)"| SC["skillc Compiler (X0 Caché / X1 IR / X2-X5)"]
        EV -->|"Rechazado"| BUF["Rejected-Edit Buffer + MEM"]
        BUF --> OPT
    end

    SC -->|"Staging + Diff"| APR["Aprobación Humana & Versionado en Odoo"]
    APR --> A
```

### 2. Sobre Hybrid CKS v2 (Cuidado con el *Architecture Bloat*)

- **Estado de verificación:** ❓ *Information Gap* — No existe ningún repositorio público identificable llamado *Hybrid CKS v2* en GitHub ni en la literatura indexada (a fecha 2026-12-29).
- **Consejo honesto de arquitectura:** Ahora mismo propones unir **6 sistemas**: Odoo 20 + Hybrid CKS v2 + SkillOpt + OdooGraph + `skillc` + `ERP Agent OS`. En ingeniería de producto, **6 subsistemas acoplados desde el día 1 matan la velocidad y hacen imposible atribuir qué componente produjo la mejora científica**.
- **Regla de admisión para Hybrid CKS v2:** Solo intégralo si, tras ver su código/especificación, demuestra que resuelve un problema que no cubren ya `pgvector` (`ai.embedding` nativo de Odoo 20) + `OdooGraph` + `skillc C3` (Context Compiler) — concretamente, si mejora la métrica `H5` (subir recuperación selectiva de 0,589 a > 0,85 y bajar *false reuse* de 0,411 a < 0,10).

### 3. Hoja de Ruta Experimental Recomendada (Antes de Construir Producto)

Aprovecha el benchmark de Odoo 20 que ya tienes (Consultas 3,8/4, Operaciones 2,6/4, Anomalías 1/10) y ejecuta un **experimento controlado en 4 fases** (sin sobredimensionar):

1. **Fase 0 (Semana 1–2) — Oráculo Determinista + Sandbox PG Template:**
   - Construir el `OdooEnvAdapter` para `microsoft/SkillOpt` (licencia MIT) contra un clon PostgreSQL `TEMPLATE` de Odoo 20.
   - Codificar los evaluadores deterministas $R_{\text{det}}$ para tus casos de Esenssi (FEE, facturas duplicadas, anticipos, conciliación).
2. **Fase 1 (Semana 3–4) — Experimento Comparativo de 3 Brazos (tu pregunta científica):**
   - **Brazo A:** Agente nativo Odoo 20 (o BYOK equivalente).
   - **Brazo B:** Agente + *Self Update* sin *gate*.
   - **Brazo C:** Agente + `SkillOpt` (con `gate_no_regression=True` + test de Wilson) + `ERP Agent OS` (políticas/postcondiciones).
   - *Criterio de éxito:* Subir Operaciones de 2,6/4 a $\ge$ 3,7/4, Anomalías de 1/10 a $\ge$ 7/10, 0 regresiones críticas y bajar `H4` (mutaciones no autorizadas) de 19 % a < 5 %.
3. **Fase 2 (Semana 5–6) — Compilación `skillc` y Economía de Tokens:**
   - Pasar las skills estables de `best_skill.md` a `skillc` (`X0`/`X1`) y medir la reducción real de tokens y llamadas a herramientas frente al coste del ciclo nocturno.
4. **Fase 3 (Semana 7+) — Piloto Real en Esenssi y Empaquetado Partner:**
   - Instalar el módulo fino `odoo_skillopt` en Odoo 20 (captura automática de correcciones humanas vía `mail.tracking.value` + UI Owl 3 de aprobación/rollback).
   - Validar disposición a pagar (WTP) con 5–10 partners de Odoo en España antes de construir multi-tenant.

---

## Fuentes y Trazabilidad (Captura: 2026-12-29)

1. **Microsoft SkillOpt (GitHub & Paper):** [github.com/microsoft/SkillOpt](https://github.com/microsoft/SkillOpt) (20.379 stars, MIT), [arXiv:2605.23904](https://arxiv.org/abs/2605.23904) (NeurIPS 2026 Spotlight), [SkillOpt-Sleep Results](https://github.com/microsoft/SkillOpt/blob/main/docs/sleep/RESULTS.md).
2. **Microsoft AgentOpt Series:** `Resource2Skill` ([arXiv:2606.29538](https://arxiv.org/abs/2606.29538)), `EnvOpt` ([arXiv:2611.41901](https://arxiv.org/abs/2611.41901)), `EvalOpt` ([arXiv:2612.02431](https://arxiv.org/abs/2612.02431)).
3. **SOTA Prompt/Context/Agent Optimization:** `GEPA` ([ICLR 2026, arXiv:2507.19457](https://arxiv.org/abs/2507.19457)), `MEM-GEPA` ([arXiv:2612.40020](https://arxiv.org/abs/2612.40020)), `ACE` ([ICLR 2026, arXiv:2510.04618](https://arxiv.org/abs/2510.04618)), `MCE` ([ICML 2026, arXiv:2601.21557](https://arxiv.org/abs/2601.21557)), `Maestro` ([arXiv:2509.04642](https://arxiv.org/abs/2509.04642)), `CATTS` ([UC Berkeley EECS-2026-75](https://www2.eecs.berkeley.edu/Pubs/TechRpts/2026/EECS-2026-75.pdf)).
4. **Odoo 20 AI & Pricing:** [Odoo 20.0 AI Docs](https://www.odoo.com/documentation/20.0/applications/productivity/ai/agents/build_agent.html), [GB Technology Technical Audit](https://gb-technology.com/en/blog/erp-and-odoo-news-2/odoo-20-s-ai-powerful-closed-and-enterprise-only-why-many-companies-will-think-twice-124), [iVentureTeam IAP Pricing](https://iventureteam.com/blog/odoo-20-ai-features-and-iap-credits-monthly-cost-breakdown/).
5. **Tus repositorios auditados:** [Jairogelpi/skillc](https://github.com/Jairogelpi/skillc) (MVP C4 cerrado, Rust, `X0–X5`), [Jairogelpi/erp_skills](https://github.com/Jairogelpi/erp_skills) (`v1.3-tfm-final`, 21.478 observaciones, `docs/results-v2.1.md`).
6. **Brechas de información pendientes (❓):** Especificación/repositorio de *Hybrid CKS v2*; tasas exactas de créditos IAP por ejecución de `ai.agent` en Odoo 20 (Odoo no las publica); métricas de *willingness-to-pay* validadas directamente con partners de Odoo.
