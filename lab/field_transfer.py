"""Two companies, a new language, a new combination, and rollback on the last decision."""

import json
import os

from odoo.addons.odoo_ai_skillforge.tools.procedures import ProcedureSession, Rejected


def exercise(root):
    if os.getenv("SF_DISPOSABLE") != "forge" or root.cr.dbname != "forge":
        raise RuntimeError("Requires disposable forge database")
    admin = root.ref("base.user_admin")
    second = root["res.company"].create({"name": "Field transfer lab"})
    if second not in admin.company_ids:
        admin.write({"company_ids": [(4, second.id)]})

    def actor(company):
        return root(
            user=admin,
            su=False,
            context={
                "allowed_company_ids": company.ids,
                "tracking_disable": True,
                "mail_create_nosubscribe": True,
            },
        )

    a, b = actor(root.company), actor(second)
    source, dest = ProcedureSession(a), ProcedureSession(b)
    model = "res.partner"

    def record(actor, i):
        return root[model].create({"name": f"Fixture {i}", "company_id": actor.company.id})

    def clauses(r, i, lang):
        prefix = "Change" if lang == "en" else "Actualiza"
        return [
            f'{prefix} #{r.id} address "Road {i}" and city "Town {i}"',
            f'{prefix} #{r.id} job "Role {i}" and reference "Ref {i}"',
        ]

    def approved(r, i):
        return [
            [{"model": model, "ids": r.ids, "values": {field: f"{value} {i}"}} for field, value in pair]
            for pair in [(("street", "Road"), ("city", "Town")), (("function", "Role"), ("ref", "Ref"))]
        ]

    def yes(op):
        return True

    for i in range(6):
        r = record(a, i)
        for text, actions in zip(clauses(r, i, "en"), approved(r, i)):
            source.apply(a, model, text, actions, yes)
    shapes = [source.export_shape(a, model, text) for text in clauses(r, i, "en")]
    assert shapes == [(("copy", 0), ("copy", 1))] * 2
    for i in range(10, 13):
        r = record(b, i)
        for text, actions, shape in zip(clauses(r, i, "es"), approved(r, i), shapes):
            if i == 10:
                dest.seed(b, model, text, json.loads(json.dumps(shape)))
            assert not dest.predict(b, model, text)
            dest.apply(b, model, text, actions, yes)
    r = record(b, 88)
    texts = clauses(r, 88, "es")
    try:
        source.predict(b, model, texts[0])
    except Rejected as exc:
        assert str(exc) == "scope"
    else:
        raise AssertionError("scope")
    assert not dest.predict(b, model, texts[0] + " and email everyone")
    assert not dest.predict(b, model, texts[0].replace("Road", "Street").replace("address", "billing"))
    decisions = iter([True, True, True, False])
    try:
        dest.combine(b, model, texts, lambda op: next(decisions))
    except Rejected as exc:
        assert str(exc) == "not approved"
    else:
        raise AssertionError("approval")
    r.invalidate_recordset()
    assert not any((r.street, r.city, r.function, r.ref))
    steps = dest.combine(b, model, texts, yes)
    assert steps == [step for pair in approved(r, 88) for step in pair]
    assert (r.street, r.city, r.function, r.ref) == ("Road 88", "Town 88", "Role 88", "Ref 88")
    dest.forget(b, model, texts[0])
    assert not dest.predict(b, model, texts[0])
    print(
        "TRANSFER",
        json.dumps(
            {
                "shapes": shapes,
                "local_examples": 3,
                "source_examples": 6,
                "approved_steps": len(steps),
                "rollback": True,
                "scope": True,
                "forgotten": True,
            }
        ),
        flush=True,
    )
    root.cr.rollback()


exercise(globals()["env"])
