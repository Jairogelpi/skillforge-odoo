# Copyright 2026 jairogelpi

import json
import re
import unicodedata

from odoo import api, fields, models
from odoo.exceptions import AccessError, UserError
from odoo.fields import Domain

from ..tools import values

MAX_CALLS = 3
MAX_KEPT = 200
FIXED_DATE = re.compile(r"^\d{4}-\d{2}")


class SkillforgeQuestion(models.Model):
    """A question that Odoo already knows how to answer, so that no AI is paid again for it.

    What is kept is where to look and never what was found: each time it is read again, with the
    permissions of whoever asks.
    """

    _name = "skillforge.question"
    _description = "SkillForge: Question answered without AI"
    _order = "uses desc, id desc"

    name = fields.Char("Question", required=True)
    key = fields.Char(compute="_compute_key", store=True, index=True)
    user_id = fields.Many2one("res.users", "Who keeps it", required=True, index=True, ondelete="cascade")
    company_id = fields.Many2one("res.company", required=True, ondelete="cascade")
    shared = fields.Boolean("Everybody can ask it")
    # [{"name": search | summarize, "input": {...}}]
    calls = fields.Json("Where it looks", required=True)
    uses = fields.Integer("Times asked", readonly=True)
    cost = fields.Float("What the AI charged for it", digits=(16, 8), readonly=True)

    @api.depends("name")
    def _compute_key(self):
        for question in self:
            question.key = self._key_of(question.name)

    @api.model
    def _key_of(self, text):
        """The same words are the same question, however they are written."""
        plain = unicodedata.normalize("NFKD", (text or "").casefold())
        plain = "".join(letter for letter in plain if not unicodedata.combining(letter))
        return " ".join(re.findall(r"\w+", plain))

    # Keep

    @api.model
    def _conditions(self, call):
        """What a call looks at, one condition at a time, with the field where each one ends."""
        model = self.env[self.env["skillforge.tools"]._model(call["input"]["model"])._name]
        text = call["input"].get("domain")
        for condition in self.env["skillforge.tools"]._domain(text).iter_conditions():
            owner, field = model, None
            for name in condition.field_expr.split("."):
                field = owner._fields.get(name)
                if not field:
                    break
                owner = self.env[field.comodel_name] if field.relational else owner
            yield field, condition.value

    @api.model
    def _why_not(self, calls):
        """Why it cannot be answered without AI, in words. Empty when it can."""
        if not calls:
            return self.env._("The AI did not look at Odoo to answer it.")
        if len(calls) > MAX_CALLS:
            return self.env._("It looks at too many things at once.")
        for call in calls:
            for __, value in self._conditions(call):
                given = value if isinstance(value, list | tuple | set | frozenset) else [value]
                if any(FIXED_DATE.match(str(item)) for item in given):
                    return self.env._("It looks at fixed days, so later it would tell something old.")
        return ""

    def _is_personal(self):
        """It is about one person, so for another one it would tell something else."""
        self.ensure_one()
        return any(
            field and field.relational and field.comodel_name == "res.users"
            for call in self.calls
            for field, __ in self._conditions(call)
        )

    @api.model
    def _keep(self, name, calls, cost=0):
        name = " ".join((name or "").split())[:200]
        if not self._key_of(name):
            raise UserError(self.env._("Write the question."))
        if why := self._why_not(calls):
            raise UserError(why)
        mine = [("user_id", "=", self.env.uid), ("company_id", "=", self.env.company.id)]
        kept = self.sudo().search(mine)
        same = kept.filtered(lambda q: q.key == self._key_of(name))[:1]
        if not same and len(kept) >= MAX_KEPT:
            raise UserError(self.env._("There are too many. Delete one that you do not use."))
        # It has to work before it is kept.
        self._tables(calls)
        told = {"name": name, "calls": calls, "cost": cost}
        if same:
            same.write({**told, "shared": False})
            return same.sudo(False)
        return self.sudo().create(
            {**told, "user_id": self.env.uid, "company_id": self.env.company.id}
        ).sudo(False)

    # Answer

    @api.model
    def _mine_domain(self):
        return Domain("company_id", "=", self.env.company.id) & (
            Domain("user_id", "=", self.env.uid) | Domain("shared", "=", True)
        )

    @api.model
    def _match(self, text):
        """The question that was already answered with these same words. Mine goes first."""
        key = self._key_of(text)
        if not key:
            return self.browse()
        found = self.sudo().search(self._mine_domain() & Domain("key", "=", key))
        found = found.sorted(lambda q: q.user_id != self.env.user)[:1]
        return found.sudo(False)

    def _checked(self, own=False):
        question = self.sudo().exists()
        mine = question and question.company_id == self.env.company and (
            question.user_id == self.env.user or (question.shared and not own)
        )
        if not mine:
            raise AccessError(self.env._("This question belongs to another person."))
        return question

    def _answer(self, **origin):
        """Look at Odoo now, as whoever asks. It costs nothing."""
        question = self._checked()
        tables = question.sudo(False)._tables(question.calls)
        # Two people can ask the same at once: a number that is not exact is better than waiting.
        if question.try_lock_for_update():
            question.uses += 1
        self.env["skillforge.usage"]._note("kept", saved=question.cost, **origin)
        return {"question": question.id, "name": question.name, "tables": tables}

    @api.model
    def _tables(self, calls):
        return [self._one_table(call) for call in calls]

    @api.model
    def _one_table(self, call):
        tools = self.env["skillforge.tools"]
        args = call["input"]
        make = self._table_of_groups if call["name"] == "summarize" else self._table_of_records
        return {"title": self.env["ir.model"]._get(tools._model(args["model"])._name).name, **make(args)}

    @api.model
    def _table_of_records(self, args):
        records, names, total, __ = self.env["skillforge.tools"]._found(args)
        names = [name for name in names if name not in ("name", "display_name")]
        Field = records._fields
        rows = []
        for record in records:
            kept = values.keep(record, names)
            told = [values.tell(record, name, kept.get(name)) for name in names]
            rows.append({"id": record.id, "cells": [record.display_name or "", *told]})
        return {
            "model": records._name,
            "columns": [
                {"label": self.env._("Name"), "number": False},
                *(
                    {
                        "label": Field[name]._description_string(self.env),
                        "number": Field[name].type in values.NUMBERS,
                    }
                    for name in names
                ),
            ],
            "rows": rows,
            "total": total,
        }

    @api.model
    def _table_of_groups(self, args):
        model, groups, sums, found = self.env["skillforge.tools"]._grouped(args)

        def label(name):
            return model._fields[name.split(":")[0]]._description_string(self.env)

        def tell(name, value):
            field = model._fields[name.split(":")[0]]
            if isinstance(value, list | tuple):
                return str(value[1])
            if value in (False, None) and field.type != "boolean":
                return self.env._("None")
            return values.tell(model, field.name, value) if field.type in ("selection", "boolean") else str(value)

        def add(name, value):
            field = model._fields[name]
            return values.tell(model, name, value or 0) if field.type in values.NUMBERS else str(value)

        return {
            "model": model._name,
            "columns": [
                *({"label": label(name), "number": False} for name in groups),
                {"label": self.env._("How many"), "number": True},
                *({"label": label(name), "number": True} for name in sums),
            ],
            "rows": [
                {
                    "id": 0,
                    "cells": [
                        *(tell(name, group[name]) for name in groups),
                        str(group["__count"]),
                        *(add(name, group[f"{name}:sum"]) for name in sums),
                    ],
                }
                for group in found
            ],
            "total": len(found),
        }

    # What the screens call

    @api.model
    def screen_data(self):
        found = self.sudo().search(self._mine_domain())
        return {
            "assistant": self.env["skillforge.ai"]._can_chat(),
            "questions": [
                {
                    "id": question.id,
                    "name": question.name,
                    "mine": question.user_id == self.env.user,
                    "who": question.user_id.name,
                    "shared": question.shared,
                    "uses": question.uses,
                }
                for question in found
            ],
        }

    @api.model
    def ask(self, question_id):
        return self.browse(question_id)._answer(source=self.env._("Odoo"))

    @api.model
    def share(self, question_id, shared):
        question = self.browse(question_id)._checked(own=True)
        if shared and question.sudo(False)._is_personal():
            raise UserError(
                self.env._("It is about one person, so it would tell the others the wrong thing.")
            )
        question.shared = bool(shared)
        return True

    @api.model
    def forget(self, question_id):
        self.browse(question_id)._checked(own=True).unlink()
        return True

    @api.model
    def open_records(self, question_id, index):
        """The same records, in the list of Odoo."""
        question = self.browse(question_id)._checked()
        args = question.calls[index]["input"]
        tools = self.env["skillforge.tools"]
        model = tools._model(args["model"])
        domain = tools._domain(args.get("domain"))
        if args.get("text"):
            domain &= Domain("display_name", "ilike", args["text"])
        return {
            "type": "ir.actions.act_window",
            "name": question.name,
            "res_model": model._name,
            "views": [[False, "list"], [False, "form"]],
            "domain": json.loads(json.dumps(list(domain), default=str)),
            "context": {"create": False},
        }
