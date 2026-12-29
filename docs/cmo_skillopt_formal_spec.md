# Especificación Formal SOTA — CMO-SkillOpt para Odoo 20 ERP

> **Fecha:** 2026-12-29  
> **Literatura base verificada vía skill `literature-search-arxiv` (plugin Scientific Literature):**
> - **SkillOpt** (`arXiv:2605.23904v2`, NeurIPS 2026 Spotlight): https://arxiv.org/pdf/2605.23904v2
> - **GEPA** (`arXiv:2507.19457v2`, ICLR 2026 Oral): https://arxiv.org/pdf/2507.19457v2
> - **ACE** (`arXiv:2510.04618v3`, ICLR 2026): https://arxiv.org/pdf/2510.04618v3
> - **MCE** (`arXiv:2601.21557v2`, ICML 2026): https://arxiv.org/pdf/2601.21557v2
> - **RESOURCE2SKILL** (`arXiv:2606.29538v4`): https://arxiv.org/pdf/2606.29538v4
> - **EvalOpt** (`arXiv:2612.02431v1`): https://arxiv.org/pdf/2612.02431v1

---

## 1. Hiperparámetros y Ablaciones Verificadas en SkillOpt (`arXiv:2605.23904v2`)

Extraídos directamente de **Algorithm 1**, **Table 2** y **Table 3** del paper oficial:

| Componente / Hiperparámetro | Valor por defecto (Paper) | Impacto medido en Ablación (SpreadsheetBench, tarea procedimental) | Implicación directa para Odoo ERP |
|---|---|---|---|
| **Edit Budget ($L_t$)** | `lr = 4` edits/step con decaimiento **coseno** | `lr=4`: **77,5** vs `dynamic lr`: 71,8 (−5,7) vs `without lr`: 75,7 (−1,8) | Imprescindible limitar ediciones por paso; reescribir el prompt completo destruye reglas contables. |
| **Rejected-Edit Buffer ($\mathcal{B}$)** | Activado (local por época) | Con buffer: **77,5** vs sin buffer: 72,9 (**−4,6 pts**) | Evita que el optimizador repita parches que ya rompieron validaciones financieras. |
| **Slow Update + Meta Skill ($m_{\text{meta}}$)** | Activado a partir de época $e \ge 2$ (20 muestras) | Con slow+meta: **77,5** vs sin ambos: **55,0** (**−22,5 pts**) | **El componente más crítico para tareas procedimentales.** Debe preservarse en un bloque protegido que los pasos rápidos no puedan sobrescribir. |
| **Validation Gate + `gate_no_regression`** | Estricto sobre $D_{\text{sel}}$ | En *SkillOpt-Sleep*: sin *gate* **−52,8 pts** (0,554 → 0,026); con *gate*: **0,0 pérdida** | Obligatorio en ERP. Ningún cambio entra en producción sin superar el *gate* sobre $D_{\text{sel}} \cup D_{\text{crit}} \cup D_{\text{adv}}$. |
| **Split Ratio** | `4:1:5` (`D_train : D_sel : D_test`) | Estabilidad validada en 52/52 celdas | En Odoo: separar trazas históricas en entrenamiento, validación *held-out* y regresión crítica fija. |

---

## 2. Arquitectura Formal de CMO-SkillOpt

CMO-SkillOpt (*Constrained Multi-Objective Neuro-Symbolic Skill Optimization*) extiende **Algorithm 1 de SkillOpt** en 4 dimensiones necesarias para un ERP:

### 2.1 Estado Entrenable (4-Tupla Neuro-Simbólica)
$$s = \big(\pi_{\text{text}},\; \mathcal{C}_{\text{contract}},\; \Phi_{\text{IR}},\; \mathcal{B}_{\text{ACE}}\big)$$
1. $\pi_{\text{text}}$: Documento `best_skill.md` (300–2.000 tokens) con sección protegida de `slow_update`.
2. $\mathcal{C}_{\text{contract}}$: Contrato determinista estilo `ERP Agent OS` (riesgo $R_0/R_1/R_2$, esquema de argumentos, política `ALLOW/DENY/REQUIRE_APPROVAL`, postcondiciones).
3. $\Phi_{\text{IR}}$: Artefacto compilable para `skillc` (`X0` caché SHA-256 → `X1` Program IR → `X2` modelo local → `X3–X5` LLM frontera).
4. $\mathcal{B}_{\text{ACE}}$: Playbook de *bullets* atómicos (estilo **ACE**, `arXiv:2510.04618v3`) con contadores `(helpful, harmful)` y deduplicación por *embedding* (`pgvector`), eliminando el *context collapse*.

### 2.2 Oráculo Empresarial Neuro-Simbólico ($R_{\text{biz}}$)
Para una tarea $x$, estado inicial $\Sigma_0$, trayectoria $\tau(s)$ y estado final $\Sigma' = \mathcal{T}(\Sigma_0, \tau(s))$:
$$R_{\text{biz}}(x, \tau) = \mathbb{I}\big[\text{PolicySafe}(\tau, \mathcal{C})\big] \cdot \mathbb{I}\big[\text{PostCond}(\Sigma', \mathcal{C})\big] \cdot \Big( w_{\text{det}} R_{\text{det}}(\Sigma', x) + (1 - w_{\text{det}}) R_{\text{evalopt}}(\tau, \Sigma', x) \Big)$$
- **Invariantes deterministas ($R_{\text{det}}$):**
  - *FEE Comercial:* $\text{margen}(\text{SO}) = \frac{P_{\text{venta}} - C_{\text{std}}}{P_{\text{venta}}} \ge \text{FEE}_{\min}$ y $\text{descuento} \le d_{\max}$.
  - *Facturas duplicadas:* $\neg \exists f' \neq f : (\text{partner}, \text{ref}, |\text{total} - \text{total}'| \le 0,01)$.
  - *Anticipos vs. compras:* Clasificación contable exacta de cuentas de anticipo (ej. 407) vs. gasto (600).
  - *Conciliación bancaria:* $|\sum \text{asientos} - \text{extracto}| \le \epsilon$.
- **Juez evolucionado ($R_{\text{evalopt}}$):** Siguiendo **EvalOpt** (`arXiv:2612.02431v1`), entrenado mediante *disagreement-based preference mining* sobre correcciones reales de responsables capturadas vía `mail.tracking.value` en Odoo 20.

### 2.3 Objetivo Multi-Objetivo de Pareto (estilo GEPA) y *Gate* Estadístico
Cada candidato $\tilde{s}$ se evalúa en el vector:
$$\mathbf{f}(\tilde{s}) = \Big(\bar{R}_{\text{biz}}(\tilde{s}),\; -\overline{\text{Tok}}(\tilde{s}),\; -\overline{\text{Calls}}(\tilde{s})\Big)$$
con escalarización ponderada $J(\tilde{s}) = \bar{R}_{\text{biz}} - \lambda_{\text{tok}}\frac{\overline{\text{Tok}}}{T_0} - \lambda_{\text{tool}}\frac{\overline{\text{Calls}}}{C_0}$.

**Compuertas de aceptación obligatorias (`ValidationGate`):**
1. **Cero regresiones críticas:** $\forall x \in D_{\text{crit}},\; R_{\text{det}}(\Sigma'(\tilde{s}), x) \ge R_{\text{det}}(\Sigma'(s_{\text{cur}}), x)$.
2. **Cero mutaciones no autorizadas:** $\text{UnauthMut}(\tilde{s}, D_{\text{adv}}) = 0$ (ataca directamente `H4` de `erp_skills`).
3. **Cota inferior de Wilson + mejora mínima $\epsilon_{\min}$:**
   $$L_{\text{Wilson}}(\hat{p}, n, z) = \frac{\hat{p} + \frac{z^2}{2n} - z\sqrt{\frac{\hat{p}(1-\hat{p})}{n} + \frac{z^2}{4n^2}}}{1 + \frac{z^2}{n}}$$
   Exigimos $L_{\text{Wilson}}(\hat{p}(\tilde{s}), n, z_{0.95}) \ge \hat{p}(s_{\text{cur}}) - \delta_{\text{NI}}$ y $J(\tilde{s}) > J(s_{\text{cur}}) + \epsilon_{\min}$, más prueba de McNemar pareada ($b > c$ en discordant pairs) para filtrar el ruido de $\pm 1,5\text{–}3$ pts de un único *seed*.

### 2.4 Algoritmo Nocturno (`CMO-SkillOpt-Sleep`)
1. **Harvest:** Extraer trazas y *diffs* humanos (`mail.tracking.value`) de Odoo 20 (`skillopt.trace`).
2. **Mine & Recall:** Agrupar fallos recurrentes y recuperar $k=20$ experiencias históricas relevantes (priorizadas por impacto económico) + *bullets* ACE.
3. **Replay aislado:** Clonar BD plantilla en PostgreSQL (`CREATE DATABASE odoo_replay_<id> TEMPLATE odoo_sandbox_tpl`), ejecutar $K=5$ *dream rollouts* diversos.
4. **Reflect & Bounded Patch:** Aplicar los 8 contratos de reflexión de SkillOpt (`analyst_error`, `analyst_success`, `merge_*`, `ranking`) recortando a $L_t = \lceil L_{\min} + \frac{1}{2}(L_{\max} - L_{\min})(1 + \cos(\pi t / T)) \rceil$ ediciones.
5. **Gate & Stage:** Evaluar $\tilde{s}$ en $D_{\text{sel}} \cup D_{\text{crit}} \cup D_{\text{adv}}$. Si pasa, crear `skillopt.proposal` en Odoo 20 para aprobación humana y (si la estabilidad supera umbral) disparar compilación a `skillc` (`X0`/`X1`). Si falla, guardar en el buffer $\mathcal{B}$ + *Mutation Experience Memory* (MEM-GEPA).
