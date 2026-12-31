# Copyright 2026 jairogelpi

from odoo import api, fields, models
from odoo.exceptions import UserError

KEPT = ("name", "when", "text")


class SkillforgeGuide(models.Model):
    """How the company wants the AI to do something, in the words of the company."""

    _name = "skillforge.guide"
    _description = "SkillForge: Guide"
    _order = "sequence, name"

    name = fields.Char("Guide", required=True)
    active = fields.Boolean("On", default=True)
    sequence = fields.Integer(default=10)
    company_id = fields.Many2one(
        "res.company", default=lambda self: self.env.company, help="Empty for all the companies."
    )
    when = fields.Char("When to use it", help="The AI reads this to know if the guide is needed.")
    text = fields.Text("What to do", required=True)
    version = fields.Integer(readonly=True, default=1, copy=False)
    version_ids = fields.One2many("skillforge.guide.version", "guide_id", "Versions", copy=False)

    @api.model
    def _for_ai(self):
        """The ones that count for whoever is talking. Everybody works with them."""
        return self.sudo().search([("company_id", "in", [False, self.env.company.id])])

    def _rank(self, text):
        """Rank only accessible guides. Count approved changes since the last edit."""
        if not self:
            return self
        self.flush_model(["name", "when", "write_date"])
        self.env["skillforge.operation"].flush_model(
            ["state", "decided_by", "company_id", "consulted_id", "decided_date"]
        )
        self.env["skillforge.correction"].flush_model(["operation_id"])
        lang = (self.env.lang or "en").split("_")[0]
        config = {"es": "spanish", "en": "english"}.get(lang, "simple")
        self.env.cr.execute("""
            WITH words AS (
                SELECT to_tsquery('simple', string_agg(quote_literal(term), ' | ')) AS query
                FROM unnest(tsvector_to_array(to_tsvector(%s::regconfig, %s))) term
                WHERE length(term) > 1
            ), ranked AS (
                SELECT g.id, g.sequence,
                    coalesce(ts_rank(
                        setweight(to_tsvector(%s::regconfig, g.name), 'A') ||
                        setweight(to_tsvector(%s::regconfig, coalesce(g."when", '')), 'B'),
                        words.query), 0) AS score, h.wins, h.total
                FROM skillforge_guide g CROSS JOIN words
                CROSS JOIN LATERAL (
                    SELECT count(*) AS total,
                           count(*) FILTER (WHERE o.state = 'done' AND NOT EXISTS (
                               SELECT 1 FROM skillforge_correction c WHERE c.operation_id = o.id
                           )) AS wins
                    FROM skillforge_operation o
                    WHERE o.consulted_id = g.id AND o.company_id = %s
                      AND o.state IN ('done','undone','failed','refused')
                      AND o.decided_by IS NOT NULL AND o.decided_date >= g.write_date
                      AND o.decided_date >= CURRENT_TIMESTAMP - interval '90 days'
                ) h
                WHERE g.id IN %s
            )
            SELECT id FROM ranked
            WHERE score > 0 OR (wins * 2 > total AND NOT EXISTS (
                SELECT 1 FROM ranked WHERE score > 0
            ))
            ORDER BY score DESC, (wins + 1.0) / (total + 2.0) DESC, sequence, id LIMIT 5
        """, [config, text[:1000], config, config, self.env.company.id, tuple(self.ids)])
        ids = [row[0] for row in self.env.cr.fetchall()]
        return self.browse(ids) if ids else self.filtered(lambda g: not g.when)[:3]

    @api.model
    def _tell_ai(self, text=""):
        """The list that goes with the instructions of the AI."""
        guides = self._for_ai()
        if not guides:
            return ""
        if text and self.env["skillforge.usage"]._is_saving():
            guides = guides._rank(text)
            if not guides:
                return ""
        lines = "\n".join(f"- {guide.name}: {guide.when or ''}" for guide in guides[:50])
        return f"\n\nGuides of the company, to read with read_guide when they are needed:\n{lines}"

    @api.model_create_multi
    def create(self, vals_list):
        guides = super().create(vals_list)
        guides._keep_version()
        return guides

    def write(self, vals):
        changed = self.filtered(lambda g: any(name in vals and g[name] != vals[name] for name in KEPT))
        result = super().write(vals)
        for guide in changed:
            super(SkillforgeGuide, guide).write({"version": max([0, *guide.version_ids.mapped("number")]) + 1})
        changed._keep_version()
        return result

    def _keep_version(self):
        self.env["skillforge.guide.version"].sudo().create(
            [
                {"guide_id": guide.id, "number": guide.version, **{name: guide[name] for name in KEPT}}
                for guide in self
            ]
        )
        self.invalidate_recordset(["version_ids"])

    def action_try(self):
        """Talk to the AI with this guide, without changing anything."""
        self.ensure_one()
        if not self.env["skillforge.ai"]._can_chat():
            raise UserError(self.env._("Set up an AI in the settings to try the guide."))
        return {
            "type": "ir.actions.client",
            "tag": "skillforge.assistant",
            "name": self.env._("Try «%s»", self.name),
            "params": {"trying": self.name},
        }


class SkillforgeGuideVersion(models.Model):
    """A guide as it was. Nobody changes it."""

    _name = "skillforge.guide.version"
    _description = "SkillForge: Version of a guide"
    _order = "number desc"

    guide_id = fields.Many2one("skillforge.guide", "Belongs to", required=True, index=True, ondelete="cascade")
    number = fields.Integer("Version", required=True)
    name = fields.Char("Guide")
    when = fields.Char("When to use it")
    text = fields.Text("What to do")
    is_current = fields.Boolean(compute="_compute_is_current")

    @api.depends("guide_id.version")
    def _compute_is_current(self):
        for version in self:
            version.is_current = version.number == version.guide_id.version

    def action_use(self):
        """Go back to this version. It is a new one, so nothing is lost."""
        self.ensure_one()
        self.guide_id.write({name: self[name] for name in KEPT})
        return {"type": "ir.actions.client", "tag": "soft_reload"}
