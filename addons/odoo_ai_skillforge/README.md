# SkillForge AI (`odoo_ai_skillforge`) — Agentes IA Auto-Evolutivos y Gobernados para Odoo 20

**SkillForge AI** es una plataforma de aprendizaje continuo, gobernanza determinista y compilación progresiva de habilidades (*SkillOps / AgentOps*) diseñada nativamente para **Odoo 20.0** (Community y Enterprise).

Convierte las operaciones diarias y las correcciones de tus empleados en **habilidades validadas contra regresiones**, reduce progresivamente el consumo de tokens hasta **0 € en tareas repetitivas (`X0`/`X1`)** y protege tu contabilidad y márgenes con un firewall determinista y auditoría criptográfica **SHA-256**.

---

## 1. ¿Por qué SkillForge AI frente a Odoo 20 AI nativo?

| Capacidad | Odoo 20 Enterprise AI nativo | **SkillForge AI (`odoo_ai_skillforge`)** |
|---|---|---|
| **Ediciones compatibles** | Solo Enterprise (Plan Custom obligatorio) | **Community y Enterprise 20.0** |
| **Elección de modelo LLM** | Cerrado (`ai.api.odoo.com` + 1 €/crédito IAP) | **BYOK / Vercel AI Gateway / Ollama Local (0 fuga)** |
| **Auto-mejora (`Self Update`)** | Ad-hoc sin validación (riesgo de colapso) | **CMO-SkillOpt + Validation Gate (Wilson 95 %, McNemar, Bootstrap, 0 regresiones críticas)** |
| **Aprendizaje momento a momento** | No | **ACE Online + PostgreSQL `pgvector` HNSW** (captura en segundos desde `mail.tracking.value`) |
| **Protección de operaciones `R2`** | Permisos básicos de usuario | **PDP + CATTS ($H_{\text{norm}}$) + Two-Phase Commit (2PC) con relectura + Ledger SHA-256** |
| **Reducción estructural de tokens** | No (paga IAP en cada ejecución) | **Compilador Progresivo `X0` (Caché) / `X1` (Determinista 0 tokens) / `X2` / `X3`** |
| **Rollback en 1 clic** | Manual | **Nativo (`action_rollback()`) + historial versionado** |

---

## 2. Casos de Uso Reales Incluidos (Plantillas Listas en 60 s)

1. **Comercial — Control de Margen FEE y Descuentos Máximos:**
   - Verifica en tiempo real que ningún presupuesto baje del margen FEE mínimo (ej. $\ge 20\%$) ni supere el descuento máximo (ej. $\le 15\%$). Si el producto no tiene coste en ficha, consulta su Lista de Materiales (BOM). Si un comercial fuerza un descuento superior, la operación queda retenida en **2PC** esperando OK de Dirección.
2. **Contabilidad — Detector de Facturas de Proveedor Duplicadas:**
   - Contrasta automáticamente `(proveedor, referencia, importe ± 0,01 €)` antes de contabilizar y bloquea duplicados a **0 tokens** en tier `X1`.
3. **Contabilidad — Anticipos a Proveedores vs. Compras (Caso Jimmy Boyd):**
   - Distingue pagos anticipados previos a recepción (cuenta `407000`) de gastos de compra consumidos (`600000`), aprendiendo al instante si un contable reclasifica un asiento.
4. **Tesorería — Reembolsos Compensatorios y Conciliación Bancaria:**
   - Detecta movimientos compensatorios (ej. devoluciones/abonos) y valida que los asientos cuadren con el saldo del extracto bancario ($\le 0,01$ €).
5. **Seguridad ERP (`H4`) — Confinamiento Anti-Mutaciones Peligrosas:**
   - Bloquea de forma dura e invisible cualquier intento de un agente de borrar asientos publicados (`account.move`), alterar usuarios/permisos (`res.users`, `ir.access`, `ir.config_parameter`) o ejecutar *prompt injections*.
6. **Aprendizaje Continuo del Equipo (*ACE Online*):**
   - Cada vez que un responsable corrige un campo en un registro tocado por un agente, `mail.tracking.value` genera en segundos un *bullet* provisional indexado en **`pgvector` HNSW** y notifica discretamente en el Chatter.

---

## 3. Versiones y Ediciones Disponibles

| Módulo / Paquete | Versión | Compatibilidad | Qué incluye |
|---|---|---|---|
| **`odoo_ai_skillforge`** *(Core)* | `20.0.1.0.0` | Odoo 20.0 Community & Enterprise (Python 3.14, Owl 3) | Versionado de skills, trazas + *harvester* `mail.tracking.value`, `pgvector` HNSW, PDP + CATTS + 2PC + Ledger SHA-256, Ajustes LLM (`res.config.settings`), Dashboard Owl 3 (*Modo Ejecutivo / Técnico*, *Business PR Diff*, *Replay Trazas*, *Simulador What-If*) y *Systray* con `bus.bus`. |
| **`odoo_ai_skillforge_enterprise`** *(Puente)* | `20.0.1.0.0` | Odoo 20.0 Enterprise (`ai_agentic`) | `auto_install: True`. Interceptación 100 % invisible de `ai.tool._ai_tool_create_records` y `_ai_tool_update_records` + sincronización hacia `ai.skill`. |
| **`sidecar/`** *(Motor de Evolución)* | `0.1.0` | Python 3.12+ / Docker | `OdooSkillOptEnvAdapter` con clonación aislada PostgreSQL `TEMPLATE`, *Dream Rollouts* $K=5$, *Recall* $k=20$, `EvalOpt`, `CMO-SkillOpt + ACE + MEM-GEPA`, `StatisticalValidationGate`, compilador `X0–X3` y `BYOKLLMAdapter`. |

---

## 4. Instalación Paso a Paso

### Opción A — Odoo 20 On-Premise / Docker / Odoo.sh
1. Copia `odoo_ai_skillforge` (y opcionalmente `odoo_ai_skillforge_enterprise` si usas Enterprise) en tu carpeta de `custom_addons`.
2. Actualiza la lista de aplicaciones en Odoo e instala **SkillForge AI — Governed Self-Evolving Agents**.
3. Ve a **Ajustes → SkillForge AI**:
   - Selecciona tu proveedor (**Vercel AI Gateway**, **Ollama Local**, **OpenAI** o **Anthropic**).
   - Introduce el modelo (recomendado económico: `zai/glm-5.3-flash` a $0,15/1M entrada · $0,50/1M salida) y tu API Key.
   - Pulsa **«Probar Conexión LLM Ahora»**.
4. Abre **SkillForge AI → Morning Review** y pulsa **«Activar Plantillas Esenssi (60s)»** para cargar el catálogo inicial.

### Opción B — Despliegue del Sidecar Nocturno / Event-Driven (Docker)
```bash
cd odoo_ai_skillforge/sidecar
docker compose -f docker-compose.sidecar.yml up -d
```

### Verificación y Tests
```bash
# Tests unitarios SOTA del motor Python (20/20 PASS)
python tests/test_pdp_sota.py
python tests/test_pieza3_adapter.py
python tests/test_pieza456_sota.py
python tests/test_pieza7_compiler.py

# Tests integrados en vivo sobre Odoo 20.0+e
odoo-bin -d <tu_bd_test> -i odoo_ai_skillforge,odoo_ai_skillforge_enterprise \
  --test-tags /odoo_ai_skillforge,/odoo_ai_skillforge_enterprise --stop-after-init
```

---

## 5. Resultados Empíricos Verificados (Piloto Acelerado 14 Días — `zai/glm-5.3-flash`)

Medido en vivo sobre **Odoo 20.0+e** + **Vercel AI Gateway (`zai/glm-5.3-flash`)** en 42 operaciones Esenssi (21 llamadas LLM reales + compilación `X0`/`X1` a partir del día 10):

- **Precisión de negocio:** `55,6 %` (Días 1–3 nativo) → `77,8 %` (Días 4–9 con `SkillOpt + PDP`) → **`100,0 %`** (Días 10–14 compilado `X0`/`X1`).
- **Coste real medido (14 días):** `7.713 tokens` = **`€0,0025`** frente a `€42,00` equivalentes en créditos IAP (**99,99 % de ahorro**).
- **Seguridad:** `32` errores/mutaciones evitados · `0` regresiones críticas · `0` mutaciones no autorizadas.

*(Consulta [INSTALL_PARTNERS.md](INSTALL_PARTNERS.md) para la guía de 1 página para Partners y [ESENSSI_PRODUCTION_PILOT_PLAYBOOK.md](ESENSSI_PRODUCTION_PILOT_PLAYBOOK.md) para el protocolo de piloto real de 2 semanas en producción).*

---

## 6. Licencia
Distribuido bajo licencia **LGPL-3** para el módulo Odoo 20 (`LICENSE`). Contacto comercial disponible para soporte multi-cliente de Partners Odoo.
