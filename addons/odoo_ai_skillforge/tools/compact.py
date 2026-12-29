# Copyright 2026 jairogelpi

"""The same data with fewer letters, because an AI charges for each one that it reads.

Nothing that says something is left out: only what is repeated or empty. This file knows nothing
about Odoo.
"""

import json
import re

# What an AI needs to know to read it. It goes once, with the instructions.
HOW_TO_READ = (
    "Lists of records come as a table: «columns» once, and one row for each record. A related "
    "record is written «Name #7», where 7 is its number. What is not there is empty."
)


def write(value):
    return json.dumps(value, ensure_ascii=False, separators=(",", ":"), default=str)


def _is_link(value):
    return isinstance(value, dict) and set(value) == {"id", "name"} and isinstance(value["id"], int)


def _is_empty(value):
    return value is None or value == "" or value == [] or value == {}


def link_number(text):
    """The number in «Name #7», when an AI writes it back."""
    found = re.search(r"#(\d+)$", text.strip())
    return int(found[1]) if found else None


def _table(rows):
    """A list of similar things, without repeating the names of what they have."""
    names = list(dict.fromkeys(name for row in rows for name in row))
    used = [name for name in names if any(not _is_empty(row.get(name)) for row in rows)]
    return {"columns": used, "rows": [[row.get(name) for name in used] for row in rows]}


def slim(value):
    """The same thing, shorter."""
    if _is_link(value):
        return f"{value['name']} #{value['id']}"
    if isinstance(value, dict):
        told = {key: slim(item) for key, item in value.items()}
        if isinstance(told.get("labels"), dict):
            told["labels"] = _worth_telling(told["labels"])
        return {key: item for key, item in told.items() if not _is_empty(item)}
    if isinstance(value, list):
        if len(value) > 1 and all(isinstance(row, dict) and not _is_link(row) for row in value):
            rows = [{key: slim(item) for key, item in row.items()} for row in value]
            plain = [{k: v for k, v in row.items() if not _is_empty(v)} for row in rows]
            table = _table(rows)
            return table if len(write(table)) < len(write(plain)) else plain
        return [slim(item) for item in value]
    return value


def _worth_telling(labels):
    """A label that says the same as the technical name tells nothing new."""

    def says(text):
        return re.sub(r"[^a-z0-9]", "", str(text).lower())

    return {
        name: label
        for name, label in labels.items()
        if says(label) not in (says(name), says(re.sub(r"_ids?$", "", name)))
    }
