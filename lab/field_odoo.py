"""Run only with an expendable, isolated, freshly installed database via Odoo shell."""

import json
import os
import time
import traceback
from pathlib import Path

from field_tasks import proposal, trial
from odoo.addons.odoo_ai_skillforge.tools.procedures import ProcedureSession, Rejected


def fixtures(env):
    partner = env["res.partner"].create({"name": "Fixture"})
    product = env["product.template"].create({"name": "Fixture"})
    journal = env["account.journal"].create({"name": "Lab", "type": "general", "code": "SFLAB"})
    return {
        "res.partner": {"name": "Fixture"},
        "crm.lead": {"name": "Fixture", "type": "opportunity"},
        "product.supplierinfo": {"partner_id": partner.id, "product_tmpl_id": product.id},
        "product.template": {"name": "Fixture"},
        "hr.job": {},
        "stock.location": {"location_id": env.ref("stock.stock_location_stock").id},
        "account.move": {"journal_id": journal.id, "move_type": "entry"},
    }


def run(superenv):
    if os.getenv("SF_DISPOSABLE") != "forge" or superenv.cr.dbname != "forge":
        raise RuntimeError("Requires disposable forge database")
    admin = superenv.ref("base.user_admin")
    env = superenv(
        user=admin,
        su=False,
        context={
            "allowed_company_ids": superenv.company.ids,
            "tracking_disable": True,
            "mail_create_nosubscribe": True,
        },
    )
    setup = fixtures(superenv)
    env["skillforge.operation"].set_mode("manual")
    history = ProcedureSession(env, variant_measures=True)
    inputs = json.loads(Path("/tmp/answers.json").read_bytes())
    for i in range(int(os.getenv("SF_COUNT", "1000"))):
        t = trial(i % 50, i // 50)
        model = t["model"]
        info = {"uid": i + 1, "model": model, "family": i % 50, "turn": i // 50, "success": False}
        try:
            with env.cr.savepoint():
                vals = dict(setup[model])
                if model in ("hr.job", "stock.location"):
                    vals["name"] = f"Lab {i}"
                target = superenv[model].with_context(tracking_disable=True).create(vals)
                text = t["text"].replace(f"#{i + 1} ", f"#{target.id} ")
                start = time.perf_counter()
                prediction = history.predict(env, model, text)
                info["route_s"] = time.perf_counter() - start
                info["reused"] = bool(prediction)
                base = inputs[f"compact-{i + 1}"]
                answer = inputs.get(f"retry-{i + 1}", base)
                if os.getenv("SF_MODEL") == "router":
                    answer = inputs[f"router-{i + 1}"]
                info["inference"] = answer["mode"]
                original = proposal(t, answer)
                info["base_match"] = original == t["expected"]
                if not original and not prediction and os.getenv("SF_FALLBACK") == "1":
                    fallback = inputs.get(f"router-{i + 1}")
                    if fallback:
                        info["fallback"] = True
                        original = proposal(t, fallback)
                actions = prediction or [
                    {"model": model, "ids": target.ids, "values": {k: v}} for k, v in original.items()
                ]
                proposed = {k: v for step in actions for k, v in step["values"].items()}
                info["match"] = proposed == t["expected"] and len(actions) == 2
                if not info["match"]:
                    raise Rejected("review declined")
                start = time.perf_counter()

                def approve(op, expected=t["expected"]):
                    # Independent simulated reviewer, never fed back as corrected values.
                    return all(expected.get(k) == v for k, v in op.sudo().arguments["values"].items())

                history.apply(env, model, text, actions, approve, learn=not prediction)
                info["apply_s"] = time.perf_counter() - start
                info["success"] = all(target[k] == v for k, v in t["expected"].items())
        except Exception as exc:  # noqa: BLE001 - record each failed trial and continue
            info["error"] = type(exc).__name__ + " " + str(exc)[:160]
            if i < 50 and not isinstance(exc, Rejected):
                traceback.print_exc()
        print("FIELD", json.dumps(info), flush=True)
    env.cr.rollback()


if __name__ == "__main__" or "env" in globals():
    run(globals()["env"])
