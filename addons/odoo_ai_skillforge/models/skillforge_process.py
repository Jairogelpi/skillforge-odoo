# Copyright 2026 jairogelpi

"""Learned flows that go from one Odoo to another, without the data of the company that taught them.

What comes from outside proves nothing here: it is only proposed to a person, whatever the mode, until one
approves it with the data of this company. A no, or a change in the documents that it uses, stops it.
"""

import json
import uuid
from difflib import get_close_matches

from odoo import api, fields, models
from odoo.exceptions import UserError
from odoo.tools import BinaryBytes

from ..tools import flow, share

LINES = [("record", "A record"), ("text", "A text"), ("number", "A number"), ("model", "Another document"),
         ("field", "Another field"), ("button", "Another button")]


class SkillforgeProcess(models.Model):
    _name = "skillforge.process"
    _description = "SkillForge: Process of another company"
    _order = "name, id"

    name = fields.Char("Process", required=True, default=lambda self: self.env._("New process"))
    company_id = fields.Many2one("res.company", required=True, readonly=True, default=lambda self: self.env.company)
    state = fields.Selection(
        [
            ("ours", "Learned here"),
            ("setup", "To fill in"),
            ("trial", "On trial"),
            ("ready", "Ready"),
            ("stopped", "Stopped"),
        ],
        default="setup", required=True, readonly=True, copy=False,
    )
    uid = fields.Char("Identifier", readonly=True, copy=False)
    version = fields.Integer(readonly=True, copy=False)
    content = fields.Json(readonly=True, copy=False)
    previous = fields.Json(readonly=True, copy=False)
    flow_key = fields.Char(index="btree_not_null", readonly=True, copy=False)
    request = fields.Char("What is asked", compute="_compute_request")
    told = fields.Text("What it does", compute="_compute_request")
    problem = fields.Text("What is missing", readonly=True, copy=False)
    runs = fields.Integer("Times done", readonly=True, copy=False)
    line_ids = fields.One2many("skillforge.process.line", "process_id", "To fill in")
    received = fields.Binary("File", store=False, compute="_compute_received", inverse="_inverse_received")
    file = fields.Binary("File to share", compute="_compute_file")
    file_name = fields.Char(compute="_compute_file")

    _uid_company = models.Constraint("UNIQUE(uid, company_id)", "This company already has this process.")

    @api.depends("content")
    def _compute_request(self):
        for process in self:
            content = process.content or {}
            process.request = content.get("pattern")
            process.told = json.dumps(content["steps"], indent=1, ensure_ascii=False) if content.get("steps") else False

    def _compute_received(self):
        self.received = False

    def _inverse_received(self):
        for process in self.filtered("received"):
            process._receive(process.received.content)

    @api.depends("content")
    def _compute_file(self):
        for process in self:
            data = json.dumps(process.content, ensure_ascii=False, indent=1).encode() if process.content else b""
            process.file = BinaryBytes(data) if data else False
            process.file_name = f"skillforge-{process.version}-{(process.uid or '')[:8]}.json"

    # Take out

    @api.model
    def _kind(self, model, name):
        found = self.env.get(model)
        field = found._fields.get(name) if found is not None else None
        if field:
            told = {"type": field.type, "relation": field.comodel_name if field.relational else None}
            if field.type == "selection":
                told["options"] = [key for key, _ in field._description_selection(self.env)]
            return told

    @api.model
    def _check_private(self, texts):
        """Nobody's name or data goes out in the words of a process."""
        said = "\n".join(texts)
        found = share.PRIVATE.search(said)
        if not found:
            # The names of people, companies and products that are, whole, in what it says.
            sources = ["res_partner", "res_company"]
            if "product.template" in self.env:
                sources.append("product_template CROSS JOIN LATERAL jsonb_each_text(product_template.name) AS said(lang, name)")
            self.env["res.partner"].flush_model(["name"])
            for source in sources:
                name = "said.name" if "said" in source else "name"
                self.env.cr.execute(  # Nothing here comes from outside, only what is told apart.
                    f"SELECT {name} FROM {source} WHERE length({name}) > 3 AND strpos(lower(%s), lower({name})) > 0 LIMIT 1", [said])
                found = self.env.cr.fetchone()
                if found:
                    break
        if found:
            raise UserError(self.env._("It says «%s», which is from this company. It cannot be shared.", found[0]))

    @api.model
    def _share(self, operation):
        """What an approved flow does, as others can use it."""
        Operation = self.env["skillforge.operation"].sudo()
        me = Operation.with_user(operation.user_id).with_company(operation.company_id)
        proof = me._flow_proof(operation, me._flow_history(operation.flow_key))
        same = {str(i): seen[0] for i, seen in enumerate(zip(*proof[0], strict=True), 1) if len({str(v) for v in seen}) == 1} if proof else {}
        if not proof or any(type(v) is not int or v not in share.SMALL for v in same.values()):
            raise UserError(self.env._("It can be shared once three approved requests, with other values, agree."))
        pattern = flow.read(operation.flow_meta["text"])[0]
        lifted, texts = share.lift(operation.arguments["flow"], self._kind, proof[1])
        self._check_private([pattern, *texts, *lifted["needs"], *(f for n in lifted["needs"].values() for f in n["fields"])])
        for model, need in lifted["needs"].items():
            need["label"] = self.env["ir.model"]._get(model).name
            for name, known in need["fields"].items():
                known["label"] = self.env[model]._fields[name]._description_string(self.env) if name in self.env[model]._fields else name
        # The names that the company has given to what it has added are its words too.
        self._check_private([word for model, need in lifted["needs"].items() for word in (
            [need["label"]] if self.env[model]._custom else []) + [str(w) for name, known in need["fields"].items()
            if name in self.env[model]._fields and self.env[model]._fields[name].manual for w in (known["label"], *known.get("options", ()))]])
        return {"format": share.FORMAT, "name": pattern[:80], "pattern": pattern, **lifted, **({"fixed": same} if same else {})}

    @api.model
    def action_share_learned(self):
        """Everything that this company has proved, ready to be given to another one."""
        operations = self.env["skillforge.operation"].sudo().search([
            ("company_id", "=", self.env.company.id), ("tool", "=", "flow"), ("state", "=", "done"), ("flow_reused", "=", False),
        ], order="id desc")
        problems = []
        for key, group in operations.grouped("flow_key").items():
            mine = self.search([("flow_key", "=", key), ("company_id", "=", self.env.company.id)], limit=1)
            if mine and mine.state != "ours":
                continue
            for operation in group:
                try:
                    content = self._share(operation)
                except UserError as err:
                    problems.append(f"{flow.read(operation.flow_meta['text'])[0]}: {err}")
                    continue
                if mine and {k: v for k, v in mine.content.items() if k not in ("uid", "version", "digest")} == content:
                    break
                (mine or self.sudo().create({"state": "ours", "uid": uuid.uuid4().hex}))._put(content)
                break
        return {
            "type": "ir.actions.client", "tag": "display_notification",
            "params": {"message": "\n".join(dict.fromkeys(problems)) or self.env._("It is up to date."), "sticky": bool(problems),
                       "next": {"type": "ir.actions.client", "tag": "soft_reload"}},
        }

    def _put(self, content):
        """Another version of something learned here."""
        content = {**content, "uid": self.uid, "version": self.version + 1}
        content["digest"] = share.digest(content)
        self.sudo().write({
            "name": content.get("name") or self.name, "previous": self.content, "content": content, "version": content["version"],
            "flow_key": self._key(content),
        })

    def action_revoke(self):
        """Give a file that stops it wherever it is put."""
        for process in self.filtered(lambda p: p.state == "ours"):
            process._put({"format": share.FORMAT, "name": process.name, "revoked": True})
            process.state = "stopped"

    # Put in

    @api.model
    def _key(self, content):
        text = content.get("pattern") and share.sample(content["pattern"])
        return self.env["skillforge.operation"]._flow_key(text) if text else False

    def _receive(self, data):
        self.ensure_one()
        if self.state == "ours":
            raise UserError(self.env._("This one was learned here. Put the file in a new process."))
        try:
            if len(data) > share.MAX_SIZE:
                raise flow.FlowError("It is too big")
            content = json.loads(data)
            share.check(content)
        except (ValueError, RecursionError) as err:
            raise UserError(self.env._("This file cannot be used: %s", err)) from err
        if self.uid and content["uid"] != self.uid:
            raise UserError(self.env._("This file is of another process."))
        if self.version and content["version"] <= self.version:
            raise UserError(self.env._("There is version %s already.", self.version))
        if self.search_count([("uid", "=", content["uid"]), ("company_id", "=", self.company_id.id), ("id", "!=", self.id)]):
            raise UserError(self.env._("You already have this process. Open it and put the new file there."))
        if content.get("revoked"):
            self.write({"uid": content["uid"], "version": content["version"], "state": "stopped", "content": content, "previous": False,
                        "flow_key": False, "problem": self.env._("Who made it has withdrawn it.")})
            return
        self._use(content, self.content)

    def _use(self, content, previous):
        """Take a version. What was filled in stays, if it is still asked for."""
        known = {line.key: line.value for line in self.line_ids if line.value}
        lines = [{"key": s["key"], "kind": s["kind"], "about": ".".join(s["about"])} for s in content["settings"]]
        if previous and previous.get("settings") != content["settings"]:
            # The same hole can be another thing in another version.
            known = {key: value for key, value in known.items() if not key.startswith("s")}
        self.line_ids.unlink()
        self.write({
            "name": content["name"][:80], "uid": content["uid"], "version": content["version"], "content": content, "previous": previous or False,
            "flow_key": self._key(content), "state": "setup", "runs": 0,
            "line_ids": [fields.Command.create({**line, "value": known.get(line["key"])}) for line in lines],
        })
        for key, kind, about, near in self._missing():
            if key not in self.line_ids.mapped("key"):
                self.line_ids = [fields.Command.create({"key": key, "kind": kind, "about": about, "value": known.get(key) or near})]
        self.problem = self._problems() or False

    def action_previous(self):
        for process in self.filtered(lambda p: p.previous and p.state != "ours"):
            process._use(process.previous, process.content)

    def _names(self):
        return {line.key: line.value for line in self.line_ids if line.kind in ("model", "field", "button") and line.value}

    def _missing(self):
        """What it uses that this Odoo does not have like that: key, kind, what it is, and the one that looks the same."""
        names, tools = self._names(), self.env["skillforge.tools"]
        for name, need in (self.content or {}).get("needs", {}).items():
            model = self.env.get(names.get(name, name))
            if model is None or model._abstract or model._transient:
                yield name, "model", need.get("label") or name, False
                continue
            for field, known in need["fields"].items():
                relation = names.get(known.get("relation"), known.get("relation"))
                used = set(known.get("options") or [])

                def fits(n):
                    mine = self._kind(model._name, n)
                    return mine and mine["type"] == known["type"] and mine["relation"] == relation and used <= set(mine.get("options") or [])

                if not fits(names.get(f"{name}.{field}", field)):
                    same = {n: f._description_string(self.env) for n, f in model._fields.items() if f.type == known["type"] and fits(n) and tools._readable(model, n)}
                    # What people read says more than a technical name that looks the same.
                    near = [n for n, label in same.items() if known.get("label") and label.lower() == str(known["label"]).lower()
                            ] or get_close_matches(field, same, 2, 0.75)
                    yield f"{name}.{field}", "field", f"{need.get('label') or name}: {known.get('label') or field}", near[0] if len(near) == 1 else False
            if need["buttons"]:
                buttons = tools._buttons(model)
                for button in need["buttons"]:
                    if names.get(f"{name}:{button}", button) not in buttons:
                        yield f"{name}:{button}", "button", f"{need.get('label') or name}: {button}", False

    def _problems(self):
        told = [self.env._("This Odoo has no %s.", about) for _, _, about, _ in self._missing()]
        told += [self.env._("%s is empty.", line.about or line.key) for line in self.line_ids if not line.value and line.kind in ("record", "text", "number")]
        return "\n".join(told)

    def _flow(self):
        """The flow of this company, and the ways of it that were reviewed."""
        self.ensure_one()
        settings = {line.key: line._given() for line in self.line_ids if line.kind in ("record", "text", "number")}
        return share.land(self.content, settings, self._names())

    def action_start(self):
        for process in self.filtered(lambda p: p.content and p.state in ("setup", "stopped")):
            if process.content.get("revoked"):
                raise UserError(process.problem or "")
            # What was written by hand can need other things.
            known = set(process.line_ids.mapped("key"))
            process.line_ids = [fields.Command.create({"key": k, "kind": kind, "about": about, "value": near})
                                for k, kind, about, near in process._missing() if k not in known]
            process.problem = process._problems() or False
            if process.problem:
                process.state = "setup"
                continue
            try:
                flow.check(process._flow()[0], flow.read(share.sample(process.content["pattern"]))[1])
            except flow.FlowError as err:
                raise UserError(str(err)) from err
            process.state = "trial"

    def action_stop(self):
        self.filtered(lambda p: p.state in ("trial", "ready")).state = "stopped"

    # Use

    @api.model
    def _for_key(self, key):
        """The one for a wording, if it still fits this Odoo. Everybody uses it with their own permissions."""
        found = key and self.sudo().search([
            ("flow_key", "=", key), ("company_id", "=", self.env.company.id), ("state", "in", ("trial", "ready"))], limit=1)
        if found and (problem := found._problems()):
            # An update of a module, or something that was deleted: somebody has to look at it again.
            found.write({"state": "setup", "problem": problem})
            return self.sudo().browse()
        return found or self.sudo().browse()

    @api.model
    def _wordings(self):
        known = self.sudo().search([("company_id", "=", self.env.company.id), ("state", "in", ("trial", "ready"))], limit=200)
        return [share.sample(process.content["pattern"]) for process in known]


class SkillforgeProcessLine(models.Model):
    _name = "skillforge.process.line"
    _description = "SkillForge: What a process of another company needs here"
    _order = "kind, id"

    process_id = fields.Many2one("skillforge.process", required=True, ondelete="cascade", index=True)
    key = fields.Char(required=True, readonly=True)
    kind = fields.Selection(LINES, required=True, readonly=True)
    about = fields.Char("What for", readonly=True)
    value = fields.Char("Here", help="The name of a record, a text or a number. For another document, field or button, its technical name.")

    _key_process = models.Constraint("UNIQUE(process_id, key)", "It is there already.")

    def _given(self):
        self.ensure_one()
        value = (self.value or "").strip()
        if self.kind == "record":
            names = self.process_id._names()
            model, field = next(s["about"] for s in self.process_id.content["settings"] if s["key"] == self.key)
            if field == "id":
                return self.env["skillforge.tools"]._one(names.get(model, model), value)
            relation = self.env[names.get(model, model)]._fields[names.get(f"{model}.{field}", field)].comodel_name
            return self.env["skillforge.tools"]._one(relation, value)
        if self.kind == "number":
            try:
                number = float(value.replace(",", "."))
            except ValueError as err:
                raise UserError(self.env._("«%s» is not a number.", value)) from err
            return int(number) if number.is_integer() else number
        return value
