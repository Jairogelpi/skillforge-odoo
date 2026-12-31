# Copyright 2026 jairogelpi
"""Only server observations and authenticated messages contribute provenance."""

import hashlib
import re
from itertools import islice

LIMIT = 384
SENSITIVE = re.compile(
    r"email|phone|mobile|bank|account|iban|password|token|payment|price|amount|"
    r"discount|balance|credit|recipient|partner|user|company|group|state|active|"
    r"permission|url|website|domain|code|qty|quantity|date|address|street"
)


def leaves(value, path=""):
    if isinstance(value, dict):
        for key, child in value.items():
            yield from leaves(child, f"{path}.{key}" if path else key)
    elif isinstance(value, list):
        for index, child in enumerate(value):
            yield from leaves(child, f"{path}[{index}]")
    else:
        yield path, value


def fingerprint(value):
    return hashlib.sha256(str(value).strip().casefold().encode()).hexdigest()[:32]


def observe(previous, result, tool):
    # Do not keep another copy of the tool output. Absence of a match is not trust.
    known = dict(previous or {})
    for _, value in islice(leaves(result), LIMIT):
        if value is not None and type(value) is not bool and value != "":
            key = fingerprint(value)
            known.pop(key, None)
            known[key] = tool
    return dict(list(known.items())[-LIMIT:])


def sensitive(tool, args):
    if tool != "update" or not isinstance(args, dict):
        return True
    values = args.get("values")
    if not isinstance(values, dict) or not isinstance(args.get("ids"), list) or len(args["ids"]) != 1:
        return True
    return any(SENSITIVE.search(key) or isinstance(value, (dict, list, str))
               for key, value in values.items())


def review(args, request, observations):
    paths, sources = [], {}
    for path, value in leaves(args):
        token = str(value)
        if token and re.search(r"(?<!\w)" + re.escape(token) + r"(?!\w)", request):
            continue
        paths.append(path)
        source = (observations or {}).get(fingerprint(value))
        if source:
            sources[path] = source
    return {"paths": paths, "sources": sources}
