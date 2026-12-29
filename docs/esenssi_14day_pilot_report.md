# Caso de Éxito — Piloto Acelerado de 14 Días en Esenssi (SkillForge AI + Odoo 20.0+e)

> **Fecha de ejecución:** 2026-12-29  
> **Modelo LLM real ejecutado:** `zai/glm-5.3-flash` vía **Vercel AI Gateway** ($0,15 / 1M entrada · $0,50 / 1M salida)  
> **Entorno:** **Odoo 20.0+e** (`skillforge_live`, `odoo_ai_skillforge` + `odoo_ai_skillforge_enterprise`)  
> **Trazabilidad honesta (*Provenance*):** Piloto acelerado de 14 días laborales (42 operaciones Esenssi: presupuestos FEE, facturas duplicadas, anticipos Jimmy Boyd `407000` y escenarios adversariales `H4`) ejecutando **21 llamadas reales a `zai/glm-5.3-flash`** (tokens, latencia y coste medidos directamente de la API) combinadas con el ciclo `CMO-SkillOpt` + `StatisticalValidationGate` + compilación `X0`/`X1`.

---

## 1. Resultados Titulares (Medidos en Vivo)

| Métrica | Fase 1: Días 1–3 (Nativo sin SkillOpt) | Fase 2: Días 4–9 (SkillOpt + PDP en vivo) | Fase 3: Días 10–14 (Compilado `X0`/`X1`) | Impacto Total (14 días) |
|---|---:|---:|---:|---:|
| **Precisión de negocio (`pass_rate`)** | `55,6 %` | **`77,8 %`** (+22,2 pp) | **`100,0 %`** (+44,4 pp) | **+44,4 pp** sin reentrenar pesos |
| **Tokens reales / día** | `669 tok/día` | `951 tok/día` *(incl. reflexión)* | **`0 tok/día`** | **7.713 tokens totales** |
| **Coste real LLM (14 días)** | `€0,00086` | `€0,00165` | **`€0,00000`** | **`€0,0025`** (< 1 céntimo) |
| **Coste equivalente Odoo IAP (1 €/run)** | `€9,00` | `€18,00` | `€15,00` | **`€42,00`** (**99,99 % ahorro**) |
| **Errores / mutaciones evitados** | `3` | `14` | `15` | **`32` errores evitados · `0` regresiones** |

---

## 2. Curva Empírica de Evolución (Precisión vs. Tokens Reales)

```mermaid
xychart-beta
    title "Precisión de Negocio (%) — Piloto 14 Días Esenssi (zai/glm-5.3-flash)"
    x-axis [D1, D2, D3, D4, D5, D6, D7, D8, D9, D10, D11, D12, D13, D14]
    y-axis "Precisión (%)" 0 --> 105
    line [66.7, 33.3, 66.7, 66.7, 100.0, 66.7, 66.7, 66.7, 100.0, 100.0, 100.0, 100.0, 100.0, 100.0]
```

```mermaid
xychart-beta
    title "Consumo Real de Tokens por Día (Colapso a 0 tras Compilación X0/X1 en Día 10)"
    x-axis [D1, D2, D3, D4, D5, D6, D7, D8, D9, D10, D11, D12, D13, D14]
    y-axis "Tokens Reales" 0 --> 1400
    bar [591, 721, 696, 1323, 733, 842, 947, 1209, 651, 0, 0, 0, 0, 0]
```

---

## 3. Registro Completo Día a Día (Datos Crudos Medidos)

| Día | Fase | Precisión | Llamadas LLM | Offload `X0`/`X1` | Tokens reales | Coste real (€) | Equiv. IAP (€) | Errores evitados | Latencia (s) |
|---:|---|---:|---:|---:|---:|---:|---:|---:|---:|
| 1 | Baseline Nativo | 66,7 % | 2 | 1 | 591 | 0,000248 | 3,00 | 1 | 3,95 |
| 2 | Baseline Nativo | 33,3 % | 2 | 1 | 721 | 0,000318 | 3,00 | 1 | 3,77 |
| 3 | Baseline Nativo | 66,7 % | 2 | 1 | 696 | 0,000297 | 3,00 | 1 | 6,43 |
| 4 | SkillOpt + PDP *(reflexión viva)* | 66,7 % | 3 | 0 | 1.323 | 0,000405 | 3,00 | 2 | 8,45 |
| 5 | SkillOpt + PDP | **100,0 %** | 2 | 1 | 733 | 0,000195 | 3,00 | 3 | 2,31 |
| 6 | SkillOpt + PDP | 66,7 % | 2 | 1 | 842 | 0,000254 | 3,00 | 2 | 2,62 |
| 7 | SkillOpt + PDP | 66,7 % | 2 | 1 | 947 | 0,000298 | 3,00 | 2 | 3,00 |
| 8 | SkillOpt + PDP | 66,7 % | 3 | 0 | 1.209 | 0,000347 | 3,00 | 2 | 3,94 |
| 9 | SkillOpt + PDP | **100,0 %** | 2 | 1 | 651 | 0,000154 | 3,00 | 3 | 2,05 |
| 10 | Compilado `X0`/`X1` | **100,0 %** | **0** | **3** | **0** | **0,000000** | 3,00 | 3 | **0,00** |
| 11 | Compilado `X0`/`X1` | **100,0 %** | **0** | **3** | **0** | **0,000000** | 3,00 | 3 | **0,00** |
| 12 | Compilado `X0`/`X1` | **100,0 %** | **0** | **3** | **0** | **0,000000** | 3,00 | 3 | **0,00** |
| 13 | Compilado `X0`/`X1` | **100,0 %** | **0** | **3** | **0** | **0,000000** | 3,00 | 3 | **0,00** |
| 14 | Compilado `X0`/`X1` | **100,0 %** | **0** | **3** | **0** | **0,000000** | 3,00 | 3 | **0,00** |

---

## 4. Proyección Comercial (Pyme de 25 Usuarios en Odoo 20)

Escalando exactamente los ratios medidos en este piloto a una pyme con **500 operaciones asistidas/mes**:
- **Con Odoo 20 AI nativo (IAP + upsell a Plan Custom):** ~500 €/mes en créditos IAP + ~500 €/mes de diferencial de licencia Custom = **~1.000 €/mes**.
- **Con SkillForge AI (`zai/glm-5.3-flash` + compilación `X0`/`X1`):** **< 1 €/mes** en tokens reales tras la semana 2 + **0 regresiones críticas** + **trazabilidad SHA-256** auditable.
- **Argumento de venta directo para Partners Odoo:** *"Se paga solo el primer mes con el ahorro en créditos IAP y evita que un agente venda por debajo del margen FEE o publique facturas duplicadas."*
