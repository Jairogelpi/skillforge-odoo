"""INV-09: install, update, back up, restore and uninstall, as a company would. Runs inside a container of the lab, without AI.

python3 /mnt/lab/install_bench.py EDITION OLD_ADDONS    EDITION: ce (only the modules of Community, in /tmp/ce) or ee. OLD_ADDONS: the version before.
python3 /mnt/lab/install_bench.py first OLD_ADDONS      OLD_ADDONS: 20.0.1.0.0, the first one that was published, which was another product.
It makes the databases inv09_EDITION* and deletes them first. One line of JSON for each step.
"""

import json
import os
import re
import subprocess
import sys
import time

NEW = "/mnt/sf"
# Of the container, with or without SkillForge.
OF_THE_LAB = ("invalid addons directory '/mnt/extra-addons'", "markdown2")
TEACH = """
Flow = {"steps": [{"find": "res.partner", "where": [["city", "=", "$1"]], "fields": ["name"], "as": "rows"},
                  {"for": "$rows", "as": "row", "do": [{"update": "res.partner", "id": "$row.id", "values": {"color": "$2"}}]}]}
me = env(user=env.ref("base.user_admin").id, su=False)
me["skillforge.operation"].set_mode("manual")
def ask(city, color, content=None):
    env["res.partner"].create({"name": "Uno " + city, "city": city})
    args = {"text": f"Pinta los contactos de «{city}» con el color {color}", **({"flow": content} if content else {})}
    told, op = me["skillforge.tools"]._call("flow", args, confirmed=True, seen=True)
    if op:
        op.action_accept()
    return op
"""
LEARN = TEACH + """
for city, color in (("Lugo", 1), ("Vigo", 2), ("Soria", 3)):
    assert ask(city, color, Flow).state == "done"
env["skillforge.rule"].create({"name": "Mi regla", "model_id": env["ir.model"]._get("res.partner").id, "domain": "[('color', '=', 9)]", "outcome": "block"})
env["skillforge.guide"].create({"name": "Mi guía", "text": "Hazlo así"}) if "text" in env["skillforge.guide"]._fields else None
env["ir.config_parameter"].sudo().set_float("skillforge.ai_limit", 7)
env["ir.config_parameter"].sudo().set_str("skillforge.ai_key", "not-a-real-key")
env.cr.commit()
print("OK", env["skillforge.operation"].search_count([]))
"""
KEPT = TEACH + """
assert env["skillforge.operation"].search_count([("state", "=", "done")]) >= 3
assert env["skillforge.rule"].search_count([("name", "=", "Mi regla")]) == 1
assert env["ir.config_parameter"].sudo().get_float("skillforge.ai_limit") == 7
op = ask("Teruel %s" % env.cr.dbname, 2)
assert op and op.flow_reused and op.state == "done", "what was learned is not used"
env["skillforge.skill"]._count(env.company)
skill = env["skillforge.skill"].search([("kind", "=", "flow")])
assert len(skill) == 1 and skill.state == "on" and skill.runs >= 1
env["skillforge.event"]._seal_all()
said = me["skillforge.event"].action_check()
assert said["params"]["type"] == "success", said
env.cr.commit()
print("OK")
"""
CLEAN = """
env.cr.execute("SELECT table_name FROM information_schema.tables WHERE table_name LIKE 'skillforge%'")
tables = [r[0] for r in env.cr.fetchall()]
env.cr.execute("SELECT table_name || '.' || column_name FROM information_schema.columns WHERE column_name LIKE 'skillforge%'")
columns = [r[0] for r in env.cr.fetchall()]
env.cr.execute("SELECT model || ' ' || name FROM ir_model_data WHERE module LIKE 'odoo_ai_skillforge%' AND model <> 'ir.module.module'")
data = [r[0] for r in env.cr.fetchall()]
env.cr.execute("SELECT key FROM ir_config_parameter WHERE key LIKE 'skillforge%'")
params = [r[0] for r in env.cr.fetchall()]
p = env["res.partner"].create({"name": "Después"}); p.write({"color": 9}); p.unlink()
print("OK", dict(tables=tables, columns=columns, data=data[:5], params=params))
"""


def odoo(edition, db, addons, *args, code=None):
    root = "/tmp/ce" if edition == "ce" else "/opt/odoo"
    command = ["python3", f"{root}/setup/odoo", *(["shell"] if code else []), "-c", "/etc/odoo/odoo.conf", "--db_host=sfc-db", "-r", "odoo", "-w", "odoo", f"--addons-path={addons}", "-d", db,
               "--no-http", "--max-cron-threads=0", *args, *([] if code else ["--stop-after-init"])]
    start = time.monotonic()
    done = subprocess.run(command, input=code, capture_output=True, text=True, env={**os.environ, "PYTHONPATH": root}, cwd="/tmp")
    told = done.stdout + done.stderr
    bad = [line[:300] for line in told.splitlines() if re.search(r" (ERROR|CRITICAL|WARNING) |^\w*(Error|Exception)\b|^AssertionError", line) and not any(known in line for known in OF_THE_LAB)]
    return done.stdout, bad, round(time.monotonic() - start, 1), done.returncode


def step(name, edition, db, addons, *args, code=None, ok=lambda out: True):
    out, bad, seconds, exit_code = odoo(edition, db, addons, *args, code=code)
    right = not exit_code and not bad and (not code or "OK" in out) and ok(out)
    print(json.dumps({"edition": edition, "step": name, "ok": bool(right), "seconds": seconds, **({"said": out.strip()[-300:]} if code else {}), **({"bad": bad[-6:]} if bad else {})}, ensure_ascii=False), flush=True)
    return right


def sql(*commands, db="postgres"):
    for command in commands:
        subprocess.run(["psql", "-h", "sfc-db", "-U", "odoo", "-d", db, "-qc", command], check=True, env={**os.environ, "PGPASSWORD": "odoo"})


def main(edition, old):
    main_db, other = f"inv09_{edition}", f"inv09_{edition}_restored"
    sql(*(f'DROP DATABASE IF EXISTS "{db}" WITH (FORCE)' for db in (main_db, other)))
    extra = "odoo_ai_skillforge" if edition == "ce" else "odoo_ai_skillforge,ai_mcp"
    step("install the version before", edition, main_db, old, "-i", extra, "--with-demo")
    step("teach it something", edition, main_db, old, code=LEARN)
    step("update", edition, main_db, NEW, "-u", "odoo_ai_skillforge")
    step("everything is still there and works", edition, main_db, NEW, code=KEPT)
    sql(f'CREATE DATABASE "{other}"')
    dump = subprocess.Popen(["pg_dump", "-h", "sfc-db", "-U", "odoo", "--no-owner", main_db], stdout=subprocess.PIPE, env={**os.environ, "PGPASSWORD": "odoo"})
    subprocess.run(["psql", "-h", "sfc-db", "-U", "odoo", "-q", "-d", other], stdin=dump.stdout, capture_output=True, env={**os.environ, "PGPASSWORD": "odoo"})
    step("a copy that was restored works", edition, other, NEW, code=KEPT)
    step("uninstall", edition, main_db, NEW, code="env['ir.module.module'].search([('name', '=', 'odoo_ai_skillforge')]).button_immediate_uninstall()\nprint('OK')")
    step("nothing of it is left", edition, main_db, "/mnt/extra-addons", code=CLEAN, ok=lambda out: all(f"'{what}': []" in out for what in ("tables", "columns", "data", "params")))
    step("install it again", edition, main_db, NEW, "-i", "odoo_ai_skillforge", "--load-language=es_ES")
    step("it learns again", edition, main_db, NEW, code=LEARN)


def first(old):
    """What a person wrote in it is a guide now, and it is turned off."""
    db = "inv09_from10"
    sql(f'DROP DATABASE IF EXISTS "{db}" WITH (FORCE)')
    step("install the first version", "ee", db, old, "-i", "odoo_ai_skillforge")
    step("write a skill in it", "ee", db, old, code="env['ai.skillforge.skill'].create({'name': 'Cobros', 'code': 'cobros', 'skill_markdown': 'Recuerda antes de reclamar.'})\nenv.cr.commit()\nprint('OK')")
    step("update from the first version", "ee", db, NEW, "-u", "odoo_ai_skillforge")
    step("what was written is a guide", "ee", db, NEW, code="g = env['skillforge.guide'].with_context(active_test=False).search([('name', '=', 'Cobros')])\nassert len(g) == 1 and not g.active and g.text == 'Recuerda antes de reclamar.'\nprint('OK')")
    step("it learns", "ee", db, NEW, code=LEARN)


if __name__ == "__main__":
    first(sys.argv[2]) if sys.argv[1] == "first" else main(*sys.argv[1:])
