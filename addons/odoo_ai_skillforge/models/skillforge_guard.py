# Copyright 2026 jairogelpi

from odoo import SUPERUSER_ID, api, models

from ..tools import values
from ..tools.acting import RuleStop, add_hit

MAX_FACTS = 10


class Watch:
    """One write of one model, looked at from before to after."""

    def __init__(self, guard, acting, rules, learns):
        self.guard, self.acting, self.rules, self.learns = guard, acting, rules, learns
        self.met, self.old = {}, {}
        self.corrected = {}

    def _on(self, *triggers):
        return self.rules.filtered(lambda rule: rule.trigger in triggers)

    def cares_about(self, names):
        return any(rule._watched_names() & set(names) for rule in self._on("save", "change"))

    def created(self, records, vals_list):
        if self.acting and values.is_worth_telling(records):
            for record, vals in zip(records, vals_list, strict=False):
                self.acting.rows[record._name, record.id] = {
                    "kind": "created",
                    "before": {},
                    "names": [name for name in vals if name in record._fields],
                }
        for rule in self._on("save", "create"):
            self.guard._fire(rule, rule._meets(records), self.acting)

    def before(self, records, names, written=True):
        records = records.filtered("id").sudo()
        names = [name for name in names if name in records._fields]
        if written and self.acting and values.is_worth_telling(records):
            for record in records:
                self._note(record, names)
        if written and self.learns:
            self.corrected = records.env["skillforge.operation"]._written_by_ai(records, names)
        for rule in self._on("save", "change"):
            self.met[rule] = rule._meets(records)
            watched = rule._watched_names() & set(names)
            self.old[rule] = {r.id: {name: r[name] for name in watched} for r in records}

    def _note(self, record, names):
        rows = self.acting.rows
        row = rows.setdefault(
            (record._name, record.id), {"kind": "changed", "before": {}, "names": []}
        )
        fresh = [name for name in names if name not in row["names"]]
        row["names"] += fresh
        if row["kind"] == "changed":
            row["before"].update(values.keep(record, fresh))

    def changed(self, records, names, written=True):
        records = records.filtered("id").sudo()
        if written and self.corrected:
            records.env["skillforge.correction"]._note(records, self.corrected)
        for rule in self._on("save", "change"):
            now = rule._meets(records)
            # It stops what starts to meet the rule, and what touches it when it already did.
            # Fixing a comma in an order that is already big is not stopped.
            old = self.old[rule]
            touched = now.filtered(
                lambda r, old=old: any(r[name] != value for name, value in old[r.id].items())
            )
            if not rule._watched_names():
                fires = now if written else now.browse()
            elif rule.field_ids:
                fires = touched
            else:
                fires = (now - self.met[rule]) | touched
            self.guard._fire(rule, fires, self.acting)

    def deleted(self, records):
        records = records.sudo()
        for rule in self._on("delete"):
            self.guard._fire(rule, rule._meets(records), self.acting)
        if self.acting and values.is_worth_telling(records):
            for record in records:
                key = (record._name, record.id)
                known = self.acting.rows.pop(key, None)
                if known and known["kind"] == "created":
                    continue
                self.acting.rows[key] = {
                    "kind": "deleted",
                    "before": {},
                    "names": [],
                    "name": record.display_name or "",
                }


class SkillforgeGuard(models.AbstractModel):
    """Looks at what is written and stops it when a rule says so."""

    _name = "skillforge.guard"
    _description = "SkillForge: Guard"

    @api.model
    def _who(self, acting):
        """Whether an AI works, or a person. What Odoo does by itself is not looked at."""
        if acting:
            return "ai"
        if self.env.uid == SUPERUSER_ID:
            return None
        user = self.env.user.sudo()
        if user.skillforge_robot:
            return "ai"
        return "person" if user._is_internal() else None

    @api.model
    def _watch(self, records, acting, rule_ids):
        who = self._who(acting)
        if not who:
            return None
        rules = self.env["skillforge.rule"].sudo().browse(rule_ids)
        if who == "person":
            rules = rules.filtered(lambda rule: rule.who == "all")
        learns = who == "person" and records._name in self.env["skillforge.operation"]._touched()
        return Watch(self, acting, rules, learns) if acting or rules or learns else None

    @api.model
    def _fire(self, rule, records, acting):
        if not records:
            return
        now = self.env.cr.now()
        hit = {
            "rule": rule.id,
            "model": records._name,
            # What is being created has no number that will stay.
            "ids": [
                r.id for r in records if not records._log_access or (r.create_date or now) < now
            ],
            "facts": self._facts(rule, records),
        }
        Operation = self.env["skillforge.operation"]
        if acting and (acting.rehearsal or rule.outcome == "note"):
            add_hit(acting.hits, hit)
            return
        if rule.outcome == "note":
            Operation._write_down(rule.id, hit, "done")
            return
        if rule.outcome == "ask":
            if acting:
                if rule.id in acting.granted:
                    add_hit(acting.hits, hit)
                    return
            else:
                user = self.env.user
                if rule._may_decide(user) and not user.sudo().skillforge_robot:
                    return
                if Operation._use_permission(rule, hit):
                    return
        if not acting:
            Operation._write_down_apart(
                rule.id, hit, "asked" if rule.outcome == "ask" else "blocked"
            )
        raise RuleStop(self._say(rule, acting), hit, rule.outcome)

    @api.model
    def _say(self, rule, acting):
        lines = [rule.name]
        if rule.reason:
            lines.append(rule.reason)
        if rule.outcome == "block":
            lines.append(self.env._("Your company does not allow it."))
        elif acting:
            lines.append(self.env._("It needs the OK of %s.", rule._deciders_text()))
        else:
            lines.append(
                self.env._(
                    "It needs the OK of %s. They have been asked: when they say yes, do it again.",
                    rule._deciders_text(),
                )
            )
        return "\n\n".join(lines)

    @api.model
    def _facts(self, rule, records):
        """The values because of which the rule is met."""
        facts = []
        names = [n for n in sorted(rule._watched_names()) if n in records._fields]
        for record in records[:5]:
            for name in names or [records._rec_name or "display_name"]:
                field = record._fields.get(name)
                if not field:
                    continue
                facts.append(
                    {
                        "what": (record.display_name or "").replace("\n", " ")[:120],
                        "label": field._description_string(self.env),
                        "value": values.tell(record, name, values.keep(record, [name]).get(name)),
                    }
                )
        return facts[:MAX_FACTS]
