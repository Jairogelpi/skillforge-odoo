"""Match free Spanish wording to a skill that was already learned from approved work.

Everything that decides what is written is checked literally: the number, the noun, the field
and the value. The local classifier only answers one question, with those four hidden: is this
an order to do it now? See lab/train_orders.py for how its weights are made.
"""

import json
import math
import re
import unicodedata
from functools import lru_cache
from pathlib import Path

RECORD = re.compile(r"(?<![\w#])#([1-9][0-9]{0,8})(?!\w)")
LITERAL = re.compile(
    r'"([^"\r\n]{1,120})"'
    r"|((?:https?://|www\.)[^\s,;«»\"]*[\w/]|[\w.+-]+@[\w-]+(?:\.[\w-]+)+)"
    r"|(?<![\w#.,+-])((?:[a-z]+-)+[0-9]+(?:-[0-9]+)*)(?![\w-])"
    r"|(?<![\w#.,+-])([1-9][0-9]{0,14}|0)(?!\w|[.,-][0-9]|\s*[%€$])",
    re.I,
)
WORD = re.compile(r"\w+|[^\w\s]")
# Other names of a field, once accents are gone.
SAME = (
    ("email", r"(?:direccion de )?(?:correo electronico|correo|e-mail|email|mail)"),
    ("telefono", r"(?:numero de )?(?:telefono|tfno|tlf|telf)"),
    ("precio de venta", r"(?:precio de venta|pvp)"),
    ("sitio web", r"(?:(?:sitio|pagina) )?web"),
)
# What may stand right before a bare number. After any other word it can be half a name: "Vigo 12".
LEADS = {"a", "al", "con", "por", "en", "el", "la", "los", "las", "valor", "como", "es", "sea", "FLD", ":", "=", "importe", "numero", "cifra", "ya", "de", "un", "ponle", "pon"}
OLD = {"cambia", "cambiar", "cambie", "sustituye", "sustituir", "sustituya", "reemplaza", "reemplazar", "reemplace"}
NEUTRAL = {"de", "a", "en", "el", "al", "del", "documento", "registro", "ficha", "numero"}
ARTICLES = {"el", "la", "este", "esta", "ese", "esa", "mi", "nuestro", "nuestra", "documento", "registro", "ficha"}


def fold(text):
    return "".join(c for c in unicodedata.normalize("NFD", text.lower()) if unicodedata.category(c) != "Mn")


def _field(name):
    name = fold(name)
    for plain, pattern in SAME:
        if re.fullmatch(pattern, name):
            return pattern
    return r"\s+".join(map(re.escape, name.split()))


def read(text, skills):
    """Return the words with the four roles hidden, the skill, the number and the value.

    skills: (noun, field, whether the value is a number) known from approved operations.
    """
    if len(text) > 400 or any(c in text for c in "{}\r\n"):
        return
    for mark in "«»“”":
        text = text.replace(mark, '"')
    records = RECORD.findall(text)
    if len(records) != 1:
        return
    text = RECORD.sub(" ID ", text)
    for field in {f for _, f, _ in skills}:
        text = re.sub(rf'"({_field(field)})"', r"\1", text, flags=re.I)
    literals = list(LITERAL.finditer(text))
    if len(literals) != 1:
        return
    found = literals[0]
    value = found[1] or found[2] or found[3] or found[4]
    text = text[: found.start()] + " VAL " + text[found.end() :]
    if '"' in text:
        return
    accents = {w for w in WORD.findall(text.lower()) if fold(w) != w}
    text = re.sub(r"\b(id|val)\b", lambda m: m[0].upper(), fold(text))
    fits = {}
    for noun, field, number in skills:
        if number and not re.fullmatch(r"0|[1-9][0-9]{0,8}", value):
            continue
        match = re.search(rf"\b(?:{_field(field)})\b", text)
        if match:
            fits.setdefault(match.end() - match.start(), []).append((noun, field, number, match))
    if not fits:
        return
    options = []
    # The longest field wins: "referencia de proveedor" is not "referencia".
    for noun, field, number, match in fits[max(fits)]:
        hidden = text[: match.start()] + " FLD " + text[match.end() :]
        hidden, named = re.subn(rf"\b{re.escape(fold(noun))}\b", " DOC ", hidden)
        if not named and " de " in noun:
            # "Pedido" is enough for "pedido de compra" when the field belongs to nothing else.
            hidden, named = re.subn(rf"\b{re.escape(fold(noun).split()[0])}\b(?=\s+ID\b)", " DOC ", hidden)
        words = WORD.findall(hidden)
        at = words.index("ID")
        before = words[at - 1] if at else "de"
        if before == "DOC" or not named and (before in NEUTRAL or not before.isalpha()):
            options.append((named, words, (noun, field, number)))
    if any(named for named, _, _ in options):
        options = [o for o in options if o[0]]
    if len({skill for _, _, skill in options}) != 1:
        return
    words, skill = options[0][1:]
    at = words.index("VAL")
    if found[4] and not skill[2] and len(value) < 9 and at and words[at - 1] not in LEADS and words[at - 1].isalpha():
        return
    # "La ciudad del proveedor del contacto #7" is the field of something else.
    at = words.index("FLD")
    if words[at + 1 : at + 2] in (["de"], ["del"]):
        after = [w for w in words[at + 2 : at + 5] if w not in ARTICLES]
        if after and after[0] not in ("DOC", "ID", "VAL"):
            return
    # "Sustituye la ciudad «Vigo»" may name the value to take away.
    at = words.index("VAL")
    if words[at - 1] in ("FLD", "ID") and OLD.intersection(words):
        return
    if words[at - 1] in ("de", "desde") and words[at - 2 : at - 1] not in (["FLD"], ["valor"], ["importe"], ["numero"]):
        return
    return words, skill, int(records[0]), int(value) if skill[2] else value, accents


def features(words, accents=()):
    full = ["<s>", *words, "</s>"]
    found = {" ".join(full[i : i + n]) for n in (1, 2, 3, 4) for i in range(len(full) - n + 1)}
    found |= {f"{a} _ {b}" for a, b in zip(full, full[2:])}
    found |= {"accent:" + w for w in accents}
    for word in words:
        if len(word) > 4 and word.islower():
            found |= {"end:" + word[-3:], "start:" + word[:5]}
    roles = [i for i, w in enumerate(words) if w in ("ID", "VAL", "FLD")]
    found |= {"before:" + w for w in words[: roles[0]]} | {"after:" + w for w in words[roles[-1] + 1 :]}
    return found


@lru_cache(1)
def _model():
    return json.loads(Path(__file__).with_name("orders.json").read_text(encoding="utf-8"))


@lru_cache(1)
def _pairs():
    return frozenset(_model()["pairs"])


def score(words, accents=()):
    model = _model()
    # fsum: the same sentence gives the same answer in every process.
    return model["bias"] + math.fsum(model["weights"].get(f, 0) for f in features(words, accents))


# Words that put off, limit or withdraw an order, whatever surrounds them.
STOP = set(
    "no nunca jamas tampoco ni salvo excepto manana pasado ayer anteayer lunes martes miercoles jueves viernes sabado "
    "domingo semana mes enero febrero marzo abril mayo junio julio agosto septiembre octubre noviembre diciembre "
    "simula simulacion borrador ejemplo cancela anula suma sumale resta restale sube subele baja bajale incrementa "
    "incrementale aumenta aumentale reduce olvida olvidalo todos todas ambos".split()
)


def familiar(words):
    """Weights alone let many polite words outvote a single "sin guardar". So every pair of
    neighbours must have been seen in a real order, and anything else is left to the assistant."""
    full = ["<s>", *words, "</s>"]
    pairs = _pairs()
    return not STOP.intersection(words) and all(f"{a} {b}" in pairs for a, b in zip(full, full[1:]))


def match(text, skills):
    """Rewrite an order in the wording that intent.py reads, or nothing."""
    seen = read(text, skills)
    if not seen:
        return
    words, (noun, field, _), number, value, accents = seen
    if not familiar(words) or score(words, accents) <= _model()["threshold"]:
        return
    return f"actualiza el {noun} #{number} {field} a " + (str(value) if type(value) is int else f"«{value}»")
