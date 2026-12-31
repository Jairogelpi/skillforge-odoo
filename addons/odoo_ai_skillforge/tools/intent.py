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
    (r"\b(?:teléfono|telefono)\b", "teléfono"),
    (r"\b(?:referencia|ref\.)\s", "referencia "),
    (r"\b(?:a|en|por) (?=\{(?:text|n)\d+\})", "= "),
    (r"\b(?:y después|y luego|y a continuación)\b", "y"),
)


# Recognize a single assignment only when the entire utterance matches.
# No stop-word bag, edit distance, embedding threshold, or deletion of exceptions.
_PREFIX = (r"(?:(?:oye|hola|por favor|porfa) )?¿?"
           r"(?:(?:puedes|podrías|sería posible|necesito que|quiero que|te pido que|"
           r"solicito que|se solicita que|quisiera que|agradecería que|ruego que) )?"
           r"(?:(?:me|se) )?")
_VERB = (r"(?:set|actualiza(?:r|s)?|actualice[s]?|actualízalo|cambia(?:r|s)?|cambie[s]?|cámbialo|"
         r"modifica(?:r|s)?|modifique[s]?|modifícalo|pon(?:er|le)?|ponga[s]?|establece(?:r|s)?|"
         r"establezca[s]?|fija(?:r|s)?|fije[s]?|asigna(?:r|s)?|asigne[s]?|ajusta(?:r|s)?|ajuste[s]?|"
         r"sustituye|sustituir|reemplaza|reemplazar|configura|configurar|registra|registrar)")
_DOC = r"(?:el |la )?(?P<doc>contacto|pedido|producto|cliente|proveedor|oportunidad|factura) #\{id\}"
_FIELD = r"(?:la |el |un |su )?(?P<field>ciudad|email|referencia|precio de venta|teléfono|cantidad|color|calle)"
_VALUE = r"(?P<value>\{(?:text|n)1\})"
_TO = r"(?:= |a |de |en |como |sea |figure como )?"
_ASSIGN = rf"(?:con |a |para que (?:haga )?|y (?:le )?(?:{_VERB}|pones) (?:de |en )?)?{_FIELD} {_TO}{_VALUE}"
_FORMS = [re.compile(_PREFIX + form + r"\??") for form in (
    rf"{_VERB} {_DOC} {_ASSIGN}",
    rf"{_VERB} {_FIELD} (?:del|de) {_DOC} {_TO}{_VALUE}",
    rf"{_DOC} {_VERB} {_ASSIGN}",
    rf"{_VERB} {_DOC} y (?:le )?(?:pones|pon|pongas) {_VALUE} en {_FIELD}",
)]


def single(pattern):
    for form in _FORMS:
        match = form.fullmatch(pattern)
        if match:
            return ("assign", match["doc"], match["field"], match["value"])
    return None


def parse(text):
    parsed = program.parse(text)
    if not parsed or type(parsed[1]) is not int or not parsed[2]:
        return
    pattern, target, inputs = parsed
    pattern = pattern.rstrip(".")
    pattern = re.sub(r",? (?:por favor|please|porfa|gracias)$", "", pattern)
    pattern = VERB.sub("set ", pattern)
    pattern = re.sub(r"^set (?:el |la |los |las |the )", "set ", pattern)
    pattern = re.sub(r"\s*[:,]\s*", " ", pattern)
    for rule, value in ALIASES:
        pattern = re.sub(rule, value, pattern)
    pattern = re.sub(r" (?:porfa|por favor|gracias)([?]?)$",r"\1",pattern)
    semantic = single(pattern) if len(inputs) == 1 else None
    # Keep grammar keys and exact patterns in disjoint namespaces.
    return ("|".join(semantic) if semantic else "literal|" + pattern), target, inputs


def split(text):
    if not text or len(text) > 1600 or any(c in text for c in "{}\r\n"):
        return []
    parts = JOIN.split(text)
    if not 1 <= len(parts) <= 5 or any(not parse(p) for p in parts):
        return []
    return parts


def key(text):
    return hashlib.sha256(parse(text)[0].encode()).hexdigest()
