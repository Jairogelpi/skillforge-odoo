# Copyright 2026 jairogelpi

"""The part of JSON Schema that every AI provider understands, and how to check it."""

import json
import re


def text(description):
    return {"type": "string", "description": description}


def one_of(description, values):
    return {"type": "string", "description": description, "enum": list(values)}


def flag(description):
    return {"type": "boolean", "description": description}


def whole(description, minimum, maximum):
    return {
        "type": "integer",
        "description": description,
        "minimum": minimum,
        "maximum": maximum,
    }


def many(description, items=None, maximum=100):
    return {
        "type": "array",
        "description": description,
        "items": items or {"type": "string"},
        "maxItems": maximum,
    }


def shape(properties=None, required=()):
    return {
        "type": "object",
        "properties": properties or {},
        "required": list(required),
        "additionalProperties": False,
    }


def free(description):
    """An object whose keys are not known beforehand, such as the fields of a record."""
    return {"type": "object", "description": description, "additionalProperties": True}


class SchemaError(ValueError):
    """What an AI sent does not fit. The message is for it, so that it corrects it."""


def check(schema, value, where="arguments"):
    """Return the value ready to use.

    Small models write "3" for 3 and one thing where a list goes: that is understood. Anything
    else is told back.
    """
    return globals()[f"_check_{schema['type']}"](schema, value, where)


def _check_string(schema, value, where):
    if isinstance(value, int | float) and not isinstance(value, bool):
        value = str(value)
    if not isinstance(value, str):
        raise SchemaError(f"{where}: must be text")
    if "enum" in schema and value not in schema["enum"]:
        raise SchemaError(f"{where}: must be one of {', '.join(schema['enum'])}")
    # PostgreSQL does not store it.
    return value.replace("\x00", "")


def _check_integer(schema, value, where):
    if isinstance(value, str) and re.fullmatch(r"\s*-?\d{1,18}\s*", value):
        value = int(value)
    if isinstance(value, float) and value.is_integer():
        value = int(value)
    if not isinstance(value, int) or isinstance(value, bool):
        raise SchemaError(f"{where}: must be a whole number")
    if not schema["minimum"] <= value <= schema["maximum"]:
        raise SchemaError(
            f"{where}: must be between {schema['minimum']} and {schema['maximum']}"
        )
    return value


def _check_boolean(schema, value, where):
    if value in ("true", "false"):
        value = value == "true"
    if not isinstance(value, bool):
        raise SchemaError(f"{where}: must be true or false")
    return value


def _check_array(schema, value, where):
    items = value if isinstance(value, list) else [value]
    if len(items) > schema["maxItems"]:
        raise SchemaError(f"{where}: must have at most {schema['maxItems']} items")
    return [check(schema["items"], item, f"{where}[{i}]") for i, item in enumerate(items)]


def _check_object(schema, value, where):
    if isinstance(value, str):
        try:
            value = json.loads(value)
        except ValueError:
            pass
    if not isinstance(value, dict):
        raise SchemaError(f"{where}: must be an object")
    if schema["additionalProperties"]:
        return value
    known = schema["properties"]
    result = {}
    for key, item in value.items():
        if key not in known:
            raise SchemaError(
                f'{where}: "{key}" is not known. Known: {", ".join(known) or "none"}'
            )
        # "Nothing" is the same as not saying it.
        if item is not None:
            result[key] = check(known[key], item, key if where == "arguments" else f"{where}.{key}")
    missing = [key for key in schema["required"] if key not in result]
    if missing:
        raise SchemaError(f"{where}: missing {', '.join(missing)}")
    return result
