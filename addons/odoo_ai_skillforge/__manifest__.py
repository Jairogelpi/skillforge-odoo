# Copyright 2026 jairogelpi

{
    "name": "SkillForge",
    "summary": "AI in your Odoo, for less money and with your OK",
    "version": "20.0.2.8.0",
    "category": "Productivity",
    "author": "jairogelpi",
    "website": "https://github.com/Jairogelpi/skillforge-odoo",
    "license": "LGPL-3",
    "depends": ["base_setup", "mail"],
    "data": [
        "security/skillforge_groups.xml",
        "security/ir.access.csv",
        "data/ir_cron.xml",
        "data/mail_activity_type.xml",
        "views/skillforge_operation_views.xml",
        "views/skillforge_rule_views.xml",
        "views/skillforge_guide_views.xml",
        "views/connect_templates.xml",
        "views/skillforge_usage_views.xml",
        "views/res_config_settings_views.xml",
        "views/res_users_views.xml",
        "views/skillforge_process_views.xml",
        "views/skillforge_menus.xml",
    ],
    "assets": {
        "web.assets_backend": ["odoo_ai_skillforge/static/src/**/*"],
        "web.assets_tests": ["odoo_ai_skillforge/static/tests/tours/**/*"],
    },
    "images": ["static/description/savings.png"],
    "application": True,
}
