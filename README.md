<p align="center">
  <img src="addons/odoo_ai_skillforge/static/description/icon.png" alt="SkillForge AI for Odoo 20" width="112" />
</p>

<h1 align="center">SkillForge AI for Odoo 20</h1>

<p align="center">
  <strong>Self-evolving, validation-gated, compiled AI agents for Odoo 20 Community &amp; Enterprise.</strong><br/>
  Turns daily human ERP corrections into mathematically verified, zero-token deterministic skills.
</p>

<p align="center">
  <a href="docs/esenssi_real_company_pilot_report.md">Real-Data Pilot Report</a> ·
  <a href="docs/cmo_skillopt_formal_spec.md">Formal Specification</a> ·
  <a href="addons/odoo_ai_skillforge/INSTALL_PARTNERS.md">Partner Install Guide</a> ·
  <a href="promo/dist/skillforge_odoo20_trailer.mp4">60s Launch Trailer (MP4)</a>
</p>

---

## Visual Overview (60s HyperFrames Trailer · 1920×1080)

![SkillForge AI Trailer QA Contact Sheet](promo/dist/qa_contact_sheet.png)

---

## What SkillForge AI Solves Beyond Native Odoo 20

| Capability | Odoo 20 Native AI | Odoo 20 + SkillForge AI |
|---|---|---|
| Query records & run tools | Yes | Yes |
| Capture human corrections silently (`mail.message` tracking) | Limited | **Yes (batched, zero-friction + ambient Chatter feedback)** |
| Nightly isolated evaluation (`SkillOpt-Sleep` + PG clone) | No | **Yes (offline sidecar, zero impact on production workers)** |
| Statistical deployment gate (Wilson 95% LB, McNemar, 0 regressions) | No | **Yes (Approve button hard-locked in code until gate passes)** |
| Hybrid Program-LLM Compilation (**SkillCompiler**, X0–X3) | No | **Yes (`0,02 ms` & `0 €` tokens for compiled rules; LLM preserved for reasoning)** |
| Hard governance (PDP + CATTS + 2PC + SHA-256 hash-chained audit) | No | **Yes (10/10 posted `account.move` unlink attempts blocked)** |
| Anonymized Partner Packs (`.skillforge.json` signed SHA-256) | No | **Yes (validate on Client A, deploy to 30+ clients in 1 click, 0 PII)** |
| Weekly CFO ROI Digest + Calm Canvas Owl 3 UI + `bus.bus` Systray | No | **Yes** |

---

## Verified Real-Data Pilot Results (`esenssi_prueba`, Read-Only, 0 PII)

Audited on **786 real `sale.order` records**, **599 vendor bills**, **2,446 active products**, and **5,073 posted journal entries**:

- **Real commercial exposure detected in 188 ms (0 LLM tokens):** **1,083** sale order lines with discount `> 15%`, totaling **34,718.60 €** in excess discount above policy.
- **Live LLM Head-to-Head (`zai/glm-5.3-flash` via Vercel AI Gateway, 6 real lines):**
  - Native Agent: `2/6 (33.3%)` · `0.000449 €/verified success` · `p50 = 1,809.5 ms`
  - SkillOpt + Immutable Prefix + `CacheSafeRTKFilter`: `3/6 (50.0%)` · **`-39.4%` cost per verified success** · **`-24.1%` median latency**
- **SkillForge Compiled `X1` + PDP (55 real records):**
  - **55 / 55 (100.0%) verified** · **Wilson 95% LB = `95.31%`** · **Exact zero-regression upper bound ($1 - 0.05^{1/55}$) = `<= 5.30%`**
  - **10 / 10** unauthorized `unlink` attempts on posted `account.move` blocked (`0` unauthorized mutations)
  - **0 LLM tokens (`0.00 €`)** · **`p50 = 0.020 ms`** · **`p95 = 0.046 ms`**

Full reproducible methodology and numbers: [docs/esenssi_real_company_pilot_report.md](docs/esenssi_real_company_pilot_report.md).

---

## Repository Structure

```text
skillforge-odoo/
├── addons/
│   ├── odoo_ai_skillforge/              # Core Odoo 20.0 module (Community & Enterprise)
│   │   ├── models/                      # Skills, Traces, Proposals, 2PC, Audit, pgvector ACE, CFO Digest, Partner Packs, Shadow A/B
│   │   ├── lib/                         # Deterministic PDP + CATTS uncertainty engine
│   │   ├── controllers/                 # Odoo 20 JSON-RPC API + formatted_read_group aggregator
│   │   ├── static/src/components/       # Owl 3 Calm Canvas Dashboard + bus.bus Systray
│   │   ├── sidecar/                     # CMO-SkillOpt Sleep Engine, SkillCompiler (Oct 2026), Cost Engineering, BYOK Adapter
│   │   └── tests/                       # 25 Python SOTA tests + Odoo 20.0+e live integration suite
│   └── odoo_ai_skillforge_enterprise/   # Auto-installed invisible bridge intercepting native ai.tool in Odoo 20 Enterprise
├── docs/                                # Scientific research, formal CMO-SkillOpt spec, and real-data pilot reports
├── promo/                               # Apple-style HyperFrames 1080p motion graphics studio + ElevenLabs MCP setup
└── LICENSE
```

---

## Quick Installation (Odoo 20.0)

1. Mount `addons/odoo_ai_skillforge` (and optionally `addons/odoo_ai_skillforge_enterprise` on Enterprise) into your Odoo 20 `addons_path`.
2. Install **SkillForge AI** from Odoo Apps (or via CLI: `odoo -d <db> -i odoo_ai_skillforge`).
3. Open **Settings → SkillForge AI** to configure your BYOK provider (Vercel AI Gateway, OpenAI, Anthropic, or local Ollama) and test the connection in 1 click.
4. Open **SkillForge AI** from the app switcher and load the Quickstart templates or import a signed `.skillforge.json` Partner Pack.

For Docker deployment, production staging playbooks, and partner rollout instructions, see:
- [addons/odoo_ai_skillforge/INSTALL_PARTNERS.md](addons/odoo_ai_skillforge/INSTALL_PARTNERS.md)
- [addons/odoo_ai_skillforge/ESENSSI_PRODUCTION_PILOT_PLAYBOOK.md](addons/odoo_ai_skillforge/ESENSSI_PRODUCTION_PILOT_PLAYBOOK.md)

---

## Verification Suites

```bash
# Python 3.14 SOTA engine tests (PDP, SkillOpt, ValidationGate, SkillCompiler Oct 2026, Cost Engineering)
python addons/odoo_ai_skillforge/tests/test_pdp_sota.py
python addons/odoo_ai_skillforge/tests/test_pieza3_adapter.py
python addons/odoo_ai_skillforge/tests/test_pieza456_sota.py
python addons/odoo_ai_skillforge/tests/test_pieza7_compiler.py
python addons/odoo_ai_skillforge/tests/test_cost_engineering_sota.py

# Live Odoo 20.0 integration tests
odoo -d <test_db> --test-tags /odoo_ai_skillforge,/odoo_ai_skillforge_enterprise --stop-after-init
```
