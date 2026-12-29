{
    "name": "SkillForge AI — Governed Self-Evolving Agents",
    "version": "20.0.1.0.0",
    "category": "Productivity/AI",
    "summary": "Versioned agent skills, automatic human-correction harvesting (mail.tracking.value), validation-gated nightly proposals, and 1-click rollback for Odoo 20.",
    "description": """
SkillForge AI (odoo_ai_skillforge)
==================================
Thin, production-safe Odoo 20.0 governance and evolution layer for AI agents:
- Versioned skill registry (best_skill.md, protected slow_update_block, risk class R0-R2, execution tier X0-X3, SHA-256).
- Silent daytime trace logging and automatic human-correction diff capture from mail.tracking.value.
- Validation-gated nightly proposal review (Wilson LB, critical regressions, unauthorized mutations) with hard-coded deployment guard.
- 1-click rollback and Owl 3 Morning Supervisor Dashboard.
    """,
    "author": "SkillForge AI",
    "license": "LGPL-3",
    "depends": ["base", "mail"],
    "data": [
        "security/ir.access.csv",
        "data/ir_cron_data.xml",
        "views/skillforge_views.xml",
        "views/res_config_settings_views.xml",
    ],
    "assets": {
        "web.assets_backend": [
            "odoo_ai_skillforge/static/src/components/skillforge_dashboard.scss",
            "odoo_ai_skillforge/static/src/components/skillforge_dashboard.js",
            "odoo_ai_skillforge/static/src/components/skillforge_dashboard.xml",
            "odoo_ai_skillforge/static/src/components/skillforge_systray.js",
            "odoo_ai_skillforge/static/src/components/skillforge_systray.xml",
        ],
    },
    "installable": True,
    "application": True,
}
