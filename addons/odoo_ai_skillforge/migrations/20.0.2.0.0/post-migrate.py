# Copyright 2026 jairogelpi
from odoo import SUPERUSER_ID, api


def migrate(cr, version):
    """What people wrote as skills in the first version are guides now. Turned off, until somebody reads them."""
    cr.execute("SELECT to_regclass('ai_skillforge_skill')")
    if not cr.fetchone()[0]:
        return
    cr.execute("""
        SELECT DISTINCT ON (company_id, code) name, skill_markdown, company_id FROM ai_skillforge_skill
         WHERE skill_markdown IS NOT NULL AND skill_markdown <> '' ORDER BY company_id, code, version DESC""")
    env = api.Environment(cr, SUPERUSER_ID, {})
    env["skillforge.guide"].create([{"name": name, "text": text, "company_id": company, "active": False} for name, text, company in cr.fetchall()])
