"""Match free Spanish wording to a skill that was already learned from approved work.

Everything that decides what is written is checked literally: the number, the noun, the field
and the value. The local classifier only answers one question, with those four hidden: is this
an order to do it now? See lab/train_orders.py for how its weights are made.
"""

import json
import math
import re
import unicodedata
from difflib import SequenceMatcher
from functools import lru_cache
from pathlib import Path

RECORD = re.compile(r"(?<![\w#])#([1-9][0-9]{0,8})(?!\w)")
LITERAL = re.compile(
    r'"([^"\r\n]{1,120})"'
    r"|((?:https?://|www\.)[^\s,;«»\"]*[\w/]|[\w.+-]+@[\w-]+(?:\.[\w-]+)+)"
    r"|(?<![\w#.,+-])((?:[a-z]+-)+[0-9]+(?:-[0-9]+)*)(?![\w-])"
    # A tax number: "B12345678" or "12345678Z".
    r"|(?<![\w#.,+-])([a-z][0-9]{7,8}[a-z]?|[0-9]{8}[a-z])(?![\w-])"
    r"|(?<![\w#.,+-])([1-9][0-9]{0,14}|0)(?!\w|[.,-][0-9]|\s*[%€$]|\s+(?:d[ií]as?|semanas?|mes(?:es)?|a[nñ]os?|de\s+(?:enero|febrero|marzo|abril|mayo|junio|julio|agosto|septiembre|octubre|noviembre|diciembre))\b)",
    re.I,
)
WORD = re.compile(r"\w+|[^\w\s]")
# Other names of a field, once accents are gone.
SAME = (
    ("email", r"(?:direccion de )?(?:correo electronico|correo|e-mail|email|mail)"),
    ("telefono", r"(?:numero de )?(?:telefono|tfno|tlf|telf)"),
    ("telefono movil", r"(?:(?:numero de )?(?:telefono|tfno|tlf|telf) )?(?:movil|celular)"),
    ("precio de venta", r"(?:precio de venta|pvp)"),
    ("sitio web", r"(?:(?:sitio|pagina) )?web"),
    ("codigo postal", r"(?:codigo postal|cp)"),
    ("codigo de barras", r"(?:codigo de barras|barcode)"),
)
NOUNS = {"producto": "(?:producto|articulo|art|product)", "tarea": "(?:tarea|task)", "almacen": "(?:almacen|warehouse)", "vehiculo": "(?:vehiculo|coche|furgoneta|camion)",
         # Not the "factura de compra".
         "pedido de compra": r"(?:(?:pedido|orden|documento) de compra|(?<! de )compra)"}
# What may stand right before a bare number. After any other word it can be half a name: "Vigo 12".
LEADS = {"a", "al", "con", "por", "en", "el", "la", "los", "las", "valor", "como", "es", "sea", "FLD", ":", "=", "importe", "numero", "cifra", "ya", "de", "un", "ponle", "pon", "decir", "diga"}
# Nor after a verb that puts a value somewhere: "asigna 12". Not the nouns: "cargo 12" is a whole value.
PUTS = re.compile(r"(?!\w*(?<!l)(?<!nd)o$)(?:pon|pong|introdu[czj]|escrib|guard|met[aeo]|apunt|asign|coloc|aplic|grab|rellen|registr|anot|carg|fij|estable[cz]"
                  r"|actuali[zc]|modifi|dej|ingres|inclu|incorpor|ajust|consign|inscrib|configur)[a-z]*")
OLD = {"cambia", "cambiar", "cambie", "sustituye", "sustituir", "sustituya", "reemplaza", "reemplazar", "reemplace"}
NEUTRAL = {"de", "a", "en", "el", "la", "al", "del", "para", "sobre", "documento", "doc", "registro", "record", "item", "expediente", "ficha", "numero"}
ARTICLES = {"el", "la", "este", "esta", "ese", "esa", "mi", "nuestro", "nuestra", "documento", "registro", "ficha"}


def fold(text):
    return "".join(c for c in unicodedata.normalize("NFD", text.lower()) if unicodedata.category(c) != "Mn")


def _field(name):
    name = fold(name)
    for plain, pattern in SAME:
        if re.fullmatch(pattern, name):
            return pattern
    # "Referencia cliente" is the "referencia del cliente", and "nº de serie" the "número de serie".
    pattern = re.sub(r" del? (?:la )?", r" (?:(?:de|del|de la|d) )?", re.escape(name).replace("\\ ", " "))
    # "El albarán de la factura" is its "número de albarán".
    pattern = re.sub(r"^numero (\(\?:\(\?:de\|del\|de la\|d\) \)\?)", r"(?:numero \1)?", pattern)
    return re.sub(r"^(\(\?:)?numero\b", r"\1(?:numero|num\\.?|n[º°]?\\.?)", re.sub(r"^referencia\b", r"(?:referencia|ref\\.?)", pattern)).replace(" ", r"\s+")


def _noun(name):
    name = fold(name)
    if name in NOUNS:
        return NOUNS[name]
    return re.escape(name[:-1]) + "[oa]" if name.endswith("o") and " " not in name else re.escape(name)


def read(text, skills, loose=False):
    """Return the words with the four roles hidden, the skill, the number and the value.

    skills: (noun, field, whether the value is a number) known from approved operations.
    loose: the document may be named away from its number. Only if something else checks the whole message.
    """
    if loose:
        # A letter has its lines. Whoever checks the message sees them.
        text = re.sub(r"\s*[\r\n]+\s*", " ", text.strip())
    if len(text) > 400 or any(c in text for c in "{}\r\n"):
        return
    for mark in "«»“”":
        text = text.replace(mark, '"')
    # The "1." of a list is not a value.
    text = re.sub(r"^\s*(?:\d{1,2}[.)]|[-*•])\s+", "", text)
    records = RECORD.findall(text)
    if len(set(records)) != 1:
        return
    text = RECORD.sub(" ID ", text)
    named = [_field(f) for f in {f for _, f, _ in skills}]
    text = re.sub(r'"([^"]{1,60})"', lambda m: m[1] if any(re.fullmatch(p, fold(m[1])) for p in named) else m[0], text)
    # Not the job: "puesto que".
    text = re.sub(r"\bpuesto que\b", "ya que", text, flags=re.I)
    literals = list(LITERAL.finditer(text))
    # Saying the same value twice is still one value.
    if len({next(filter(None, found.groups())) for found in literals}) != 1:
        return
    found = literals[0]
    value = next(filter(None, found.groups()))
    text = LITERAL.sub(" VAL ", text)
    if '"' in text or " ID " not in text:
        return
    accents = {w for w in WORD.findall(text.lower()) if fold(w) != w}
    text = re.sub(r"\b(id|val)\b", lambda m: m[0].upper(), fold(text))
    fits = []
    for noun, field, number in skills:
        if number and not re.fullmatch(r"0|[1-9][0-9]{0,8}", value):
            continue
        match = re.search(rf"\b(?:{_field(field)})\b", text)
        if match:
            fits.append((noun, field, number, match))
    if not fits:
        return
    options, elsewhere = [], False
    # The longest field of a place wins: "referencia de proveedor" is not "referencia".
    inside = lambda a, b: b.start() <= a.start() and a.end() <= b.end() and a.span() != b.span()
    fits = [fit for fit in fits if not any(inside(fit[3], other[3]) for other in fits)]
    for noun, field, number, match in fits:
        hidden = text[: match.start()] + " FLD " + text[match.end() :]
        hidden, named = re.subn(rf"\b{_noun(noun)}\b", " DOC ", hidden)
        if not named and " de " in noun:
            # "Pedido" is enough for "pedido de compra" when the field belongs to nothing else.
            hidden, named = re.subn(rf"\b{re.escape(fold(noun).split()[0])}\b(?=\s+ID\b)", " DOC ", hidden)
        words = WORD.findall(hidden)
        at = words.index("ID")
        before = words[at - 1] if at else "de"
        apart = loose and named and (before in NEUTRAL or before == "como" or not before.isalpha())
        # "Actualiza ya #7: probabilidad 5."
        before = "de" if loose and before in ("ya", "ahora", "mismo") else before
        if before == "DOC" or apart or not named and (before in NEUTRAL or not before.isalpha() or PUTS.fullmatch(before)):
            options.append((named, words, (noun, field, number), match.span()))
        elif named:
            elsewhere = True
    if elsewhere and not any(named for named, *_ in options):
        return
    if any(named for named, *_ in options):
        options = [o for o in options if o[0]]
        # And the longest document: "pedido de compra" is not "compra".
        options = [o for o in options if not any(o[2][0] != p[2][0] and re.search(rf"\b{re.escape(o[2][0])}\b", p[2][0]) for p in options)]
    if loose and len({skill for _, _, skill, _ in options}) > 1:
        # "La nota interna del pedido, que esperan esa referencia": the field is the one that says whose it is.
        options = [o for o in options if re.match(r" FLD del? (?:la )?(?:DOC|ID)", " ".join(["", *o[1][o[1].index("FLD") :]]))]
    if len({skill for _, _, skill, _ in options}) != 1:
        return
    named, words, skill, (start, end) = options[0]
    # Two fields of the same document are named: "deja puesto el email" is not about the "puesto".
    for noun, _, _, match in fits if not loose else ():
        if (noun == skill[0] or not named) and (match.end() <= start or match.start() >= end):
            return
    at = words.index("VAL")
    if found[5] and not skill[2] and len(value) < 9 and at and words[at - 1] not in LEADS and (
        words[at - 1].isalpha() and not PUTS.fullmatch(words[at - 1])
    ):
        return
    # "La ciudad del proveedor del contacto #7" is the field of something else.
    at = words.index("FLD")
    if words[at + 1 : at + 2] in (["de"], ["del"], ["d"]):
        after = [w for w in words[at + 2 : at + 7] if w not in ARTICLES | {"de", "del", "doc", "expediente", "identificado", "como"}]
        if after and after[0].isalpha() and after[0] not in ("DOC", "ID", "VAL"):
            return
    # "Sustituye la ciudad «Vigo»" may name the value to take away.
    at = words.index("VAL")
    if words[at - 1] in ("FLD", "ID") and OLD.intersection(words):
        return
    # "La inscripción de «a@b.c» como correo". Whoever checks the message sees the rest.
    put = loose and re.fullmatch(r"(?:inscrip|anota|asigna|introduc|incorpora|graba|inclu)\w*[cs]ion", words[at - 2] if at > 1 else "")
    if not put and words[at - 1] in ("de", "desde") and words[at - 2 : at - 1] not in (["FLD"], ["valor"], ["importe"], ["numero"], ["cantidad"], ["cifra"], ["exacta"], ["eso"], ["lo"]):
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


def _say(seen):
    _, (noun, field, _), number, value, _ = seen
    return f"actualiza el {noun} #{number} {field} a " + (str(value) if type(value) is int else f"«{value}»")


# Puts it off, or only says that it would be good. "Habría que… ya" is an order.
LATER = re.compile(r"cuando (?:haya|tengamos|sobre|quede)\b|algun momento|sin (?:ninguna )?prisa|en cuanto (?:podamos|haya|se pueda)|mas adelante|no (?:es|corre|hay) urgen\w+"
                   r"|\b(?:convendria|habria que|seria (?:bueno|conveniente|deseable|recomendable|ideal)|(?:le|les) gustaria|tendrian? que|(?:queda|esta) pendiente|pendientes? de (?:\w+ )?(?:validacion|aprobacion|autorizacion|confirmacion|revision|visto bueno))\b"
                   # A note to remember it, or what a manual says.
                   r"|\b(?:apunta|anota|agenda|crea|programa)\w* (?:una? |la |como |esta )*(?:tarea|recordatorio|pendiente)\b|\bno (?:te |se |os )?olvid\w+|\brecuerd[ae]\w*\b|\brecordatorio\b"
                   r"|\b(?:el|del|un) (?:manual|procedimiento)\b|^\W*borrador\b|\b(?:apunt|anot)\w* que\b.{0,80}\b(?:debe|tiene que|hay que)"
                   # The subject of a letter.
                   r"|^\W*(?:titulo|asunto)\b(?: del? (?:correo|mensaje|hilo|email))?:|^\W*(?:titulo|asunto) del? (?:correo|mensaje|hilo|email)\b")
NOW = re.compile(r"\b(?:ya|ahora|inmediato|inmediatamente|hoy|sin (?:mas )?(?:dilacion|demora))\b")
# The subject of a letter that goes on, and its goodbye, say nothing about when.
LETTER = re.compile(r"^\W*asunto[^\n]*:[^\n]*\n(?=\s*\S)|\bqued(?:o|amos) (?:al |a la espera )?(?:pendientes? )?de (?:su|tu|la) \w+")
# Something has to be looked at before, and the answer may change it.
FIRST = re.compile(r"\b(?:primero|antes)\b[^.\n]{0,25}\b(?:compr(?:ueb|ob)|mir[ae]|busc|busqu|averigu|verifi|confirm|revis|asegur|consult)\w*|\b(?:comprueb|mir|busc|averigu|verifi|confirm|revis|asegurate|consult)\w*[^.\n]{0,15}\b(?:antes|primero)\b")


def later(text):
    words = LETTER.sub(" ", fold(text))
    return LATER.search(words) and not NOW.search(words) or FIRST.search(words) or re.search(r"\b(?:simul|desha[cgz])", words)


# The name of a change is not an order: "cambio de puesto".
NAMED = re.compile(r"\b(?:cambios?|actualizacion(?:es)?|ajustes?|modificacion(?:es)?|correccion(?:es)?|registros?|asignacion(?:es)?|sustitucion(?:es)?|reemplazos?|edicion|anotacion|nota|solicitud|orden)\b")
ASKED = re.compile(
    r"\b(?:actuali[zc]|cambi|modifi[cq]|edit|ajust|reempla[zc]|sustitu|correg|corrig|corrij|rectifi|asign|fij|configur|registr|introdu|anot|apunt|guard|marc|estable|rellen|complet"
    r"|inclu|agreg|anad|coloc|proced|solicit|necesit|grab|inscrib|aplic|consign|indi[cq]|tecle|traslad|plasm|estamp|encarg|requier|insert|reflej|imput|implement|ejecut|realiz|efectu"
    r"|sete|defin|incorpor|cumpliment|sell|asient|asent|adjudi[cq]|transcrib|institu|implant|incrust|troc|resuelv|resolv|peg(?:a|u)|vuelc|volc|agradec|archiv|reasign|ingres|trasieg|trasveg|replace)\w*"
    r"|\b(?:pon|pong|pus|dej|escrib|met|sub|baj|haz|hag|hac|qued|pid|rog|rueg|pued|pod[re]|quier|quis|dese|pas|llev|mand|carg|sit[uú]|urg)\w*"
    r"|\b(?:hay que|tiene que|debe\w*|es necesario|gustaria|porfa|favor|please|ya|ahora|inmediat\w*|al instante|cuanto antes|sin demora|de una vez|har[ií]as?|querr[ií]a|set|apply|change|update|put|write|enter|save|make|fill)\b")
# "Escribí" is an order in Argentina and the past everywhere else.
PAST = re.compile(r"\b(?:escrib|introduc|inclu|sub|corrig|correg|defin|a[nñ]ad)í\b|\bya (?:est[áa]|qued[óo]|ha quedado|ha sido|fue) (?:gestionad|hech|cambiad|actuali[zc]ad|corregid|resuelt|registrad|tramitad)[oa]\b", re.I)


# An order can start with any verb, "injerta en el campo": not with these, which tell how something is.
STARTS = re.compile(r"(?:^|, |: |\. )\W*(?!(?:queda|consta|figura|falta|tiene|lleva|aparece|existe|parece|sigue|resulta|viene|llega|pone|indica|muestra|contiene"
                    r"|incluye|usa|dice|corresponde|sale|entra|cuesta|vale|pesa|mide|debe|puede|quiere|necesita|hace|para|sobre|entre|este|esta|ese|esa|una|donde|cuando|porque|aunque)\b)"
                    r"[a-z]{3,}(?:[ae]|[ae]l[eoa]) (?=en |el |la |los |las |al |como |[0-9])")
# "Nadie ha puesto" does not name the field "puesto".
DONE = re.compile(r"\b(?:ha|han|has|he|hemos|haya|hayan|habia|habian|sido|esta|estaba|dejado) puesto\b")


def names_another(text, field, skills):
    """Whether it does not say the field and says the one of another document."""
    words = DONE.sub(" ", fold(text))
    return not re.search(rf"\b{_field(field)}\b", words) and any(
        re.search(rf"\b{_field(other)}\b", words) for other in {skill[1] for skill in skills} - {field})


def half_said(text, noun, field, value, skills):
    """Whether the value may be only a part, "pon Nota 15", or it says "el teléfono del #7", which may be the mobile one of an employee."""
    words = re.findall(r"[a-z]+", fold(text))
    said = re.search(rf"\b{_noun(noun)}\b", fold(text)) or any(SequenceMatcher(None, fold(noun), word).ratio() > 0.9 for word in words if len(word) > 7)
    part = re.search(rf"(?<=[^.!?:;]\s)[A-ZÁÉÍÓÚÑ][a-záéíóúñ]+ {re.escape(str(value))}(?!\w)", text)
    return bool(part) or not said and any(set(field.split()) < set(other.split()) for _, other, _ in skills)


def note(text, field):
    """Whether nobody can tell an order from a description: "contacto #7: NIF B12345678"."""
    if PAST.search(text):
        return True
    words = re.sub(r'«[^»]*»|"[^"]*"|“[^”]*”', " ", fold(text))
    rest = " ".join(NAMED.sub(" ", re.sub(_field(field), " ", words)).split())
    return not ASKED.search(rest) and not STARTS.search(rest)


def adds(text, long):
    """Whether it puts something with what a field already says. long: the field is a note of several lines, which nobody replaces without saying so."""
    words = fold(text)
    return bool(re.search(r"\b(?:anad|agreg|sumal|incorpor)\w*", words)) or long and not re.search(r"\b(?:cambi|sustitu|reempla[zc]|actuali[zc]|modifi[cq]|correg|corrig|corrij)\w*", words)


def about(text, skills):
    """The skills of the only record of a text. Nobody has read the field or the value yet."""
    if len(text) > 400 or any(c in text for c in "{}") or not RECORD.search(text):
        return []
    words = fold(text)
    if len(set(RECORD.findall(text))) > 1:
        # "El contacto #7 está en Calle 12 #50": the record comes right after its document. See pointed.
        words = words[: RECORD.search(words).start()].rstrip()
        return [skill for skill in skills if re.search(rf"\b{_noun(skill[0])}$", words)]
    said = [skill for skill in skills if re.search(rf"\b{_noun(skill[0])}\b", words)]
    if said:
        return said
    # With a wrong letter: "oprtunidad". Not "contrato" for "contacto", nor a plural.
    close = {word for word in re.findall(r"[a-z]{8,}", words) if not word.endswith("s")}
    said = [skill for skill in skills if any(SequenceMatcher(None, fold(skill[0]), word).ratio() > 0.9 for word in close)]
    if said:
        return said
    # It does not say which document, and only one of them has that field.
    before = re.findall(r"\w+", words[: RECORD.search(words).start()])[-1:]
    if not before or before[0] in NEUTRAL:
        said = [skill for skill in skills if re.search(rf"\b{_field(skill[1])}\b", words)]
    return said if len(said) == 1 else []


def pointed(text, skills, field, value, old=None):
    """The change of a field and a value that somebody else read. The value has to be in the text, whole and as it is.

    old: the value that it takes the place of, if the text says it."""
    fits = [skill for skill in about(text, skills) if skill[1] == field]
    if len(fits) != 1 or type(value) not in (str, int):
        return
    value = str(value).strip()
    # The full stop of the sentence, not the one of "S.L."
    value = value[:-1] if re.search(r"[^\W\d_]{4}\.$|\d\.$", value) else value
    if not 0 < len(value) <= 120 or any(c in value for c in "\"«»“”\r\n") or not re.match(r"[\w(¿¡+@]", value):
        return
    record = RECORD.search(text)
    rest = f"{text[: record.start()]} # {text[record.end() :]}"
    # A number right after it is the rest of it: "Vigo" of "Vigo 15".
    whole = rf"(?<!\w){re.escape(value)}(?!\w|\s+[0-9])"
    # With the capitals of the person, whatever the AI writes.
    found = re.search(whole, rest) or re.search(whole, rest, re.I)
    if not found:
        return
    value = found[0]
    # Any other number with # has to be part of the value or of the old one, or it is another record.
    others = re.sub(whole, " ", rest, flags=re.I)
    if type(old) is str and "#" in old.strip()[1:]:
        others = others.replace(old.strip(), " ")
    if set(RECORD.findall(others)) - {record[1]}:
        return
    if fits[0][2] and not re.fullmatch(r"0|[1-9][0-9]{0,8}", value):
        return
    return _say((None, fits[0], int(record[1]), int(value) if fits[0][2] else value, None))


def plain(text, skills):
    """The order that may be in a text, in the wording that intent.py reads. Nobody has said yet that it is one."""
    if later(text):
        return
    seen = read(text, skills, loose=True)
    return seen and _say(seen)


def match(text, skills):
    """Rewrite an order in the wording that intent.py reads, or nothing."""
    seen = read(text, skills)
    if not seen:
        return
    words, accents = seen[0], seen[4]
    if familiar(words) and not note(text, seen[1][1]) and score(words, accents) > _model()["threshold"]:
        return _say(seen)
