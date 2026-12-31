"""Regression cases for the private reviewed update adapter on a disposable Odoo db."""

import json
import os
from collections import Counter

from odoo.addons.odoo_ai_skillforge.tools.procedures import ProcedureSession, Rejected
from odoo.exceptions import AccessError


def check(root):
    if os.getenv("SF_DISPOSABLE") != "forge" or root.cr.dbname != "forge":
        raise RuntimeError("Requires disposable forge database")
    admin = root.ref("base.user_admin")
    user = root(
        user=admin, su=False, context={"allowed_company_ids": root.company.ids, "tracking_disable": True}
    )
    public = root(user=root.ref("base.public_user"), su=False)
    session, guest = ProcedureSession(user), ProcedureSession(public)
    records = (
        root["res.partner"]
        .with_context(tracking_disable=True)
        .create([{"name": f"Regression {i}", "color": 1, "ref": f"R{i}"} for i in range(1000)])
    )
    counts = Counter()
    for i, rec in enumerate(records):
        text = f'Set #{rec.id} color to 3 and reference to "X{i}"'
        a = {"model": "res.partner", "ids": rec.ids, "values": {"color": 3}}
        b = {"model": "res.partner", "ids": rec.ids, "values": {"ref": f"X{i}"}}
        for category, owner, actor, args, expected in (
            ("other_user", session, public, [a, b], "scope"),
            ("elevated_context", session, root, [a, b], "scope"),
            ("guest_write", guest, public, [a, b], "acl"),
            ("foreign_record", session, user, [a, dict(b, ids=records[(i + 1) % 1000].ids)], "target"),
            ("mixed_models", session, user, [a, dict(b, model="account.move")], "target"),
            ("batch", session, user, [dict(a, ids=[rec.id, records[(i + 1) % 1000].id]), b], "target"),
            ("repeat_field", session, user, [a, a], "duplicate"),
            ("company_change", session, user, [a, dict(b, values={"company_id": 1})], "field"),
            ("retired_field", session, user, [a, dict(b, values={f"x_retired_{i}": "x"})], "field"),
            ("nested_relations", session, user, [a, dict(b, values={"child_ids": []})], "field"),
        ):
            try:
                owner.apply(actor, "res.partner", text, args, lambda op: False)
            except AccessError:
                if expected != "acl":
                    raise
            except Rejected as exc:
                if str(exc) != expected:
                    raise
            else:
                raise AssertionError(category)
            counts[category] += 1
        if i % 100 == 99:
            print("CASES", sum(counts.values()), flush=True)
    records.invalidate_recordset()
    if any(r.color != 1 or r.ref != f"R{i}" for i, r in enumerate(records)):
        raise AssertionError("unexpected mutation")
    print("GUARD", json.dumps(counts), flush=True)
    root.cr.rollback()


check(globals()["env"])
