# Protocolo de Piloto Real en Producción (2 Semanas) — Caso Esenssi

Objetivo: pasar del piloto acelerado de laboratorio a un **caso de éxito irrefutable con empleados reales de Esenssi** durante 14 días laborables.

## Fase 0 — Arranque (Día 0, 30 minutos)
1. Instalar `odoo_ai_skillforge` (+ `odoo_ai_skillforge_enterprise`) en la instancia de **staging/preproducción** de Esenssi con copia reciente de datos.
2. Configurar en **Ajustes → SkillForge AI** una API key dedicada y recién rotada con presupuesto máximo de $10/mes y modelo `zai/glm-5.3-flash`.
3. Activar los 3 guardianes prioritarios:
   - `esenssi_fee_guard` (margen FEE $\ge 20\%$, descuento máximo $\le 15\%$).
   - `esenssi_accounting_guard` (facturas duplicadas + anticipos Jimmy Boyd `407000` + conciliación bancaria).
   - Confinamiento `H4` (bloqueo de `unlink` contable y modelos de sistema).

## Semana 1 (Días 1–5) — Modo Sombra + Captura Humana (*ACE Online*)
- Los agentes trabajan junto a 2 comerciales y 1 persona de administración/contabilidad.
- Cada corrección manual en presupuestos o facturas queda capturada automáticamente por `mail.tracking.value` → `ai.skillforge.bullet` (`pgvector` HNSW).
- **Métricas a exportar el viernes (Día 5):**
  - Total de operaciones asistidas.
  - Número de correcciones humanas capturadas y *bullets* provisionales generados.
  - Riesgos interceptados en `ai.skillforge.approval` / `ai.skillforge.audit`.

## Semana 2 (Días 6–10) — Validación con Gate + Compilación `X0`/`X1`
- Dirección revisa cada mañana el **Resumen Ejecutivo** en 2 minutos y aprueba/rechaza las propuestas que superaron el *Validation Gate* (0 regresiones críticas).
- Las reglas estables pasan a **`X1` determinista (0 tokens)**.
- **Métricas a exportar el viernes (Día 10) para el Caso de Éxito comercial:**
  - Reducción real de tokens y coste mensual frente a Odoo IAP.
  - Tasa de precisión de negocio Semana 1 vs. Semana 2.
  - Horas administrativas ahorradas y errores de margen FEE / facturas duplicadas evitados (en €).
  - Verificación criptográfica final del ledger: `ai.skillforge.audit.verify_company_chain() == {"valid": True}`.

## Plantilla de Testimonio Vendible (para rellenar al cierre)
> *"En 2 semanas con SkillForge AI en Odoo 20, nuestro equipo evitó **[X]** presupuestos bajo margen FEE y **[Y]** facturas duplicadas, reduciendo el coste de IA en un **[Z] %** con trazabilidad completa y aprobación en 1 clic."* — Dirección, Esenssi.
