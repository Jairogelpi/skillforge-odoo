# Copyright 2026 jairogelpi

"""Values of any record: how they are kept, how they are put back and how they are told."""

from odoo.fields import Command
from odoo.tools import format_amount, format_date, format_datetime, html2plaintext

X2MANY = ("one2many", "many2many")
NUMBERS = ("integer", "float", "monetary")
SKIPPED = ("binary", "image", "properties_definition")
# Nobody needs to be told these.
SILENT = {
    "company_id",
    "sequence",
    "display_type",
    "message_follower_ids",
    "message_ids",
    "activity_ids",
    "message_main_attachment_id",
}
# Where a record hangs from is told with its name, not with its number.
POINTERS = {"res_id", "res_model", "res_model_id"}
# What Odoo writes for itself while it works.
NOISE = ("ai.", "mail.", "bus.", "ir.", "discuss.", "digest.", "base.", "res.users", "skillforge.")
WORTH = {"mail.activity", "skillforge.rule", "skillforge.guide", "skillforge.question"}


def is_worth_telling(model):
    if model._transient or model._abstract:
        return False
    return model._name in WORTH or not model._name.startswith(NOISE)


def keep(record, names):
    """The values of a record, in a way that JSON can hold."""
    kept = {}
    for name in names:
        field = record._fields.get(name)
        if not field or field.type in SKIPPED or name == "id":
            continue
        value = record[name]
        if field.type == "many2one":
            kept[name] = value.id
        elif field.type in X2MANY:
            kept[name] = value.ids
        elif field.type in ("reference", "many2one_reference"):
            kept[name] = str(value) if value and field.type == "reference" else value or False
        elif field.type == "json" or field.type == "properties":
            continue
        else:
            kept[name] = field.convert_to_read(value, record) if value not in (None, False) else value
            if field.type in ("date", "datetime"):
                kept[name] = field.to_string(value) if value else False
            elif field.type == "html":
                kept[name] = str(value) if value else False
    return kept


def put_back(model, kept):
    """What to write so that a record has the values that were kept. The lines go on their own."""
    values = {}
    for name, value in kept.items():
        field = model._fields.get(name)
        if not field or field.type == "one2many":
            continue
        values[name] = [Command.set(value)] if field.type == "many2many" else value
    return values


def tell(record, name, value):
    """A kept value as a person reads it."""
    env = record.env
    field = record._fields[name]
    if field.type == "boolean":
        return env._("Yes") if value else env._("No")
    if value in (False, None, "", []) and (value is None or field.type not in NUMBERS):
        return ""
    if field.type == "integer":
        return str(value)
    if field.type == "selection":
        return dict(field._description_selection(env)).get(value, str(value))
    if field.type == "many2one":
        return env[field.comodel_name].sudo().browse(value).exists().display_name or ""
    if field.type in X2MANY:
        records = env[field.comodel_name].sudo().browse(value).exists()
        if len(records) > 5:
            return env._("%s records", len(records))
        return ", ".join(filter(None, records.mapped("display_name")))
    if field.type == "monetary":
        currency = record[field.get_currency_field(record)]
        return format_amount(env, value, currency or env.company.currency_id)
    if field.type == "float":
        digits = field.get_digits(env)
        lang = env["res.lang"]._lang_get(env.context.get("lang") or env.user.lang or "en_US")
        return lang.format(f"%.{digits[1] if digits else 2}f", value, grouping=True)
    if field.type == "date":
        return format_date(env, value)
    if field.type == "datetime":
        return format_datetime(env, value)
    text = html2plaintext(value) if field.type == "html" else str(value)
    return text if len(text) <= 300 else f"{text[:300]}…"


def tell_rows(env, rows):
    """What was touched, one entry for each record. What hangs from another new one goes after it."""
    new = {(row["model"], row["id"]) for row in rows if row["kind"] == "created"}

    def parents(row):
        fields = env[row["model"]]._fields
        return {
            name
            for name, value in row["after"].items()
            if row["kind"] == "created"
            and fields[name].type == "many2one"
            and (fields[name].comodel_name, value) in new
        }

    told = []
    for row in sorted(rows, key=lambda row: bool(parents(row))):
        model = env[row["model"]].sudo().with_context(active_test=False)
        record = model.browse(row["id"]).exists()
        entry = {
            "kind": {"created": "add", "changed": "change", "deleted": "remove"}[row["kind"]],
            "model": env["ir.model"]._get(row["model"]).name,
            "res_model": row["model"],
            "name": row["name"],
            "fields": [],
        }
        if row["kind"] == "changed":
            if row["after"].get("active") is False and row["before"].get("active"):
                entry["kind"] = "archive"
        hidden = parents(row)
        for name, value in (row["after"] if row["kind"] != "deleted" else {}).items():
            field = model._fields[name]
            if name in hidden:
                continue
            before = row["before"].get(name)
            # The lines are told as what they are.
            if name in SILENT or name in POINTERS or field.type == "one2many" or value == before:
                continue
            if entry["kind"] == "archive" and name == "active":
                continue
            to, was = tell(record, name, value), tell(record, name, before)
            if row["kind"] == "created" and (not to or not value or field.type == "boolean"):
                continue
            entry["fields"].append(
                {"label": field._description_string(env), "from": was, "to": to}
            )
        about = _hangs_from(env, row)
        if about:
            entry["fields"].insert(0, {"label": env._("About"), "from": "", "to": about})
        told.append(entry)
    return told


def _hangs_from(env, row):
    """The document of an activity or a file."""
    after = row["after"]
    model = after.get("res_model") or env["ir.model"].sudo().browse(after.get("res_model_id") or []).model
    record_id = after.get("res_id")
    if row["kind"] != "created" or not model or not record_id or model not in env:
        return ""
    return env[model].sudo().browse(record_id).exists().display_name or ""


def seal_rows(env, rows, limit=300):
    """How everything was left. What ended as it was is not worth keeping."""
    kept = []
    for (model, record_id), row in rows.items():
        record = env[model].sudo().with_context(active_test=False).browse(record_id).exists()
        if row["kind"] == "deleted":
            kept.append({"model": model, "id": record_id, **row, "after": {}})
            continue
        if not record:
            continue
        after = keep(record, row["names"])
        before = row["before"]
        if row["kind"] == "changed":
            before = {name: value for name, value in before.items() if after.get(name) != value}
            after = {name: after[name] for name in before if name in after}
            if not before:
                continue
        kept.append(
            {
                "model": model,
                "id": record_id,
                "kind": row["kind"],
                "name": record.display_name or "",
                "before": before,
                "after": after,
            }
        )
    return kept[:limit]
