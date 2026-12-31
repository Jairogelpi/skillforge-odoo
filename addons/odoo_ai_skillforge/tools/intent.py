"""Conservative retrieval. Literal values never pass through synonym replacement."""

import hashlib
import re

if __package__:
    from . import program
else:
    import program

JOIN = re.compile(r"\s*(?:;|\by además\b|\by también\b|\band also\b)\s*", re.I)
VERB = re.compile(
    r"^(?:por favor,? |please )?(?:cambia|actualiza|modifica|pon|establece|asigna|ajusta|"
    r"cambiar|actualizar|modificar|set|change|update|edit)\s+"
)
ALIASES = (
    (r"\b(?:dirección de correo electrónico|correo electrónico|correo|e-mail)\b", "email"),
    (r"\b(?:precio de venta|pvp)\b", "precio de venta"),
    (r"\b(?:cantidad|unidades)\b", "cantidad"),
    (r"\b(?:número de )?(?:teléfono|telefono)\b", "teléfono"),
    (r"\b(?:referencia|ref\.)\s", "referencia "),
    (r"\b(?:a|en|por) (?=\{(?:text|n)\d+\})", "= "),
    (r"\bpara que haga referencia\b", "para que referencia"),
    (r"\b(?:y después|y luego|y a continuación)\b", "y"),
)


# A request is read by roles, not by word order: one change verb, the noun before
# "#ID", one literal and one field phrase. Words outside this closed frame stay in
# the field phrase, so "salvo", "no" or "mañana" yield a key without evidence.
# Nouns are open: approved operations, never this file, give them a meaning.
def _verbs(stems, *extra):
    """Imperative, infinitive and present subjunctive. Preterites stay out ("cambió")."""
    ends = ("a", "as", "an", "áis", "ar", "arle", "arles", "arlo", "arla", "arse", "arme")
    soft = ("e", "es", "en", "éis")
    return {a + e for a, _ in stems for e in ends} | {b + e for _, b in stems for e in soft} | set(extra)


_CHANGE_STEMS = (("actualiz", "actualic"), ("cambi", "cambi"), ("modific", "modifiqu"), ("edit", "edit"))
_PUT_STEMS = (("asign", "asign"), ("fij", "fij"), ("configur", "configur"), ("registr", "registr"), ("dej", "dej"))
_CHANGE = _verbs(
    (*_CHANGE_STEMS, ("ajust", "ajust"), ("reemplaz", "reemplac")),
    *"cámbiame cámbiale cámbialo cámbiala actualízame actualízale actualízalo actualízala modifícame "
    "modifícale modifícalo modifícala ajústame ajústale ajústalo sustituye sustituyes sustituir sustituya "
    "corrige corregir corrija".split(),
) - {"ajuste", "ajustes"}  # also a noun
_PUT = _verbs(
    _PUT_STEMS,
    *"pon ponme ponle ponlo ponga pongas pongan pongáis pones poner ponerle ponerlo establece estableces establecer "
    "establecerlo establezca establezcas establezcan asígnale asígnalo fíjale fíjalo déjalo déjale déjala "
    "quedar quede queden figure figurar realizar efectuar escribe escribir escriba introduce introducir "
    "introduzca mete meter meta ponedle poned".split(),
)
# These need a request around them. Alone they can describe, wonder or report.
_WEAK = {
    a + e
    for a, _ in (*_CHANGE_STEMS, *_PUT_STEMS, ("ajust", ""), ("reemplaz", ""))
    for e in "ara aras aran arais árais ase ases asen ando ándole ándolo ándola ándose".split()
} | set(
    "actualización modificación cambio ajuste pusiera pusieras pusieran poniendo poniéndole estableciendo "
    "estableciéndolo establecido establecida estableciera establecieras establecieran quedara quedando sea pase".split()
)
_ASK = set(
    "solicito solicita solicitamos solicitar ruego rogamos agradecería agradeceríamos quisiera quisiéramos "
    "quiero queremos haz haga hagan necesitaría necesito necesitamos necesita requiere pido pedimos "
    "puedes puede pueden podéis podrías podría podrían podríais importaría".split()
)
_SUBJUNCTIVE = {"ponga", "establezca", "sustituya", "introduzca", "escriba", "corrija", "meta"}
_TELLS = {w for w in _CHANGE | _PUT if w.endswith(("as", "an", "áis"))} - set(
    "pongas pongan pongáis establezcas establezcan".split()
) | {"pones", "estableces", "sustituyes"}  # present indicative
_NARRATES = {"establece", "introduce", "escribe", "corrige", "sustituye", "mete"}  # after "se"
_MODAL = set("puedes puede pueden podéis podrías podría podrían podríais importaría".split())
_LINKS = {"=", "a", "al", "por", "con", "como", "en", "sea", "ser", "valor", ":"}
_FRAME = (
    _CHANGE | _PUT | _WEAK | _ASK | _LINKS
    | set(
        "el la los las un una su del de y que para se me le les te nos lo pase pasar debe deben "
        "proceder procede procedan procedas proceda objeto campo siguiente nuevo nueva cuyo cuya "
        "oye hola porfa favor vale gracias amablemente formalmente cordialmente".split()
    )
)
_POLITE = re.compile(
    r"(?<!\w)(?:cuando (?:tengas|tenga|tengan|tengáis) (?:un momento|un rato|tiempo)|"
    r"cuando (?:(?:te|le|les|os) (?:resulte|sea) posible|puedas|pueda|puedan|podáis)|"
    r"si (?:eres|es|son|sois) tan amables?|muchas(?= gracias)|de antemano|un saludo|saludos|por la presente|¿vale\?|"
    r"buenos días|buenas tardes|buenas noches|buenas)(?!\w)"
)
_TOKEN = re.compile(r"#\{id\}|\{(?:text|n)1\}|\w+|\S")


def _orders(words, i, question):
    """Whether this verb form can carry an order here. "Al cambiar", "lo que cambia" and "cambian" cannot."""
    word, before = words[i], words[max(0, i - 2) : i]
    if word not in _CHANGE | _PUT or before == ["para", "que"]:
        return False
    if word in ("quedar", "figurar"):
        return not question
    if word.endswith(("r", "rle", "rles", "rlo", "rla", "rse", "rme")):
        return before[-1:] not in (["al"], ["con"], ["por"], ["de"], ["para"])
    if word in _TELLS:
        return question
    return not (word.endswith("a") and word not in _SUBJUNCTIVE and before[-1:] == ["que"])


def assignment(pattern):
    """Return document, field phrase and literal, or nothing when any role is doubtful."""
    words = _TOKEN.findall(_POLITE.sub(" ", pattern))
    question = "?" in words
    words = [w for w in words if w not in ",.;¿?¡!"]
    value = next((i for i, w in enumerate(words) if w.startswith("{")), 0)
    at = words.index("#{id}") if "#{id}" in words else 0
    if not value or not at or words[at - 1] in _FRAME or not words[at - 1].isalpha():
        return
    noun = at - 1
    rest = [i for i, w in enumerate(words) if w not in _FRAME and i not in (value, at, noun)]
    # "Pedido de compra #7" is one noun, unless that leaves no field: "ciudad de contacto #7".
    while noun > 1 and words[noun - 1] == "de" and noun - 2 in rest and len(rest) > 1:
        noun -= 2
        rest.remove(noun)
    if not rest or len(rest) > 5:
        return
    first, last = rest[0], rest[-1]
    span = words[first : last + 1]
    # Only "de" may join the words of one field: "precio de venta".
    if any(w in _FRAME and w not in ("de", "del") or not w.isalpha() for w in span):
        return
    asked = any(w in _ASK and (w != "solicita" or words[i - 1 : i] == ["se"]) for i, w in enumerate(words))
    strong = any(_orders(words, i, question) for i in range(len(words)))
    if not strong and not (asked and any(w in _WEAK for w in words)):
        return
    if question and not {"me", "le"} & set(words) and not _MODAL & set(words):
        return
    if question and any(w in _ASK - _MODAL for w in words):
        return
    # Statements and stop orders built only from known words.
    for i, (a, b) in enumerate(zip(words, words[1:])):
        now = b in _CHANGE | _PUT and b.endswith(("a", "an", "as")) and b[-3:-1] not in ("al", "el", "ll")
        if (
            a == "se" and (b in _MODAL | _NARRATES or now and not b.startswith(("pong", "establezc")))
            or a in ("necesita", "requiere") and b == "que" and not any(w in _CHANGE | _PUT and w.endswith("es") for w in words[i:])
            or a == "gracias" and b == "por"
            or a == "solicita" and words[i - 1 : i] != ["se"]
            or a.startswith(("dej", "déj")) and b == "de"
            or a in ("puede", "pueden") and (b == "que" or not question)
            or a in ("necesita", "requiere", "debe", "deben")
            and b in _CHANGE | _PUT
            and not b.endswith("arse")
            and b not in ("quedar", "figurar")
            or now and b in _CHANGE and i + 1 > max(at, last) and b[-2:] not in ("lo", "la", "le")
        ):
            return
    # "Cambia la ciudad de «Vigo»" and "cambia «Vigo»" may name the old value.
    before = words[value - 1]
    price = before == "de" and value - 2 == last and words[first - 1] in ("un", "una")  # "un precio de 5"
    if before in ("de", "del") and not price or before in _CHANGE:
        return
    if before not in _LINKS and not price and not _PUT & set(words):
        lead = next((w for w in reversed(words[:first]) if w not in ("el", "la", "un", "su", "campo", "siguiente")), "")
        if lead not in ("a", "con", "como"):
            return
    return "assign", " ".join(words[noun:at]), " ".join(span), words[value]


def parse(text):
    parsed = program.parse(text)
    if not parsed or type(parsed[1]) is not int or not parsed[2]:
        return
    pattern, target, inputs = parsed
    if len(inputs) == 1:
        prose = pattern
        for rule, value in ALIASES:
            prose = re.sub(rule, value, prose)
        semantic = assignment(prose)
        if semantic:
            return "|".join(semantic), target, inputs
    pattern = pattern.rstrip(".")
    pattern = re.sub(r",? (?:por favor|please|porfa|gracias)$", "", pattern)
    pattern = VERB.sub("set ", pattern)
    pattern = re.sub(r"^set (?:el |la |los |las |the )", "set ", pattern)
    pattern = re.sub(r"\s*[:,]\s*", " ", pattern)
    for rule, value in ALIASES:
        pattern = re.sub(rule, value, pattern)
    pattern = re.sub(r" (?:porfa|por favor|gracias)([?]?)$", r"\1", pattern)
    # Role keys and exact patterns live in disjoint namespaces.
    return "literal|" + pattern, target, inputs


def split(text):
    if not text or len(text) > 1600 or any(c in text for c in "{}\r\n"):
        return []
    parts = JOIN.split(text)
    if not 1 <= len(parts) <= 5 or any(not parse(p) for p in parts):
        return []
    return parts


def key(text):
    return hashlib.sha256(parse(text)[0].encode()).hexdigest()