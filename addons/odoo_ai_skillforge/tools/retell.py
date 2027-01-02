"""Find the learned procedure that a request asks for in other words, and say it in the learned words.

For the change of one field (one), tools/orders.py finds the document, the field and the value. The AI says whether the
person orders it (ORDER) and, if so, whether it is the assistant who is told to (KIND). People seldom quote the value and
ask in many ways; then the AI describes the message (READ), and the value has to be in it letter by letter. What only
READ takes for an order is asked to the person. For the rest:

An AI only points at one of the learned requests and says which value goes where. Everything else is
checked here: the same kinds of values, each one used once and copied from the request, never from the AI.
A second look compares both requests side by side. What comes out still goes to a person.
"""

import json
import re
from collections import Counter

if __package__:
    from . import flow, intent
    from . import orders as reader
else:
    import flow
    import intent
    import orders as reader

MAX_KNOWN = 20
HOLE = re.compile(r"\{(text|date|id|x)\}")
WHICH = """A person wrote a request for a business program. You also get requests that the program already knows how to do. \
Find the known request that asks for exactly the same result, in other words. Exactly the same means: the same kind of \
document, the same filter and state, the same limit (at least is not more than), the same field, the same calculation and \
rounding, for the same records, all of it, now and without conditions of its own. Asking the program to do it is an order, also as \
a polite question ("could you…?", "would you archive…?", "is it possible to…?"), as a wish, as "we await that…", or as \
a note of a pending task. A limit or a case of the known request can come first or last. If the person asks for more, for less, for \
something else, only wonders what would happen, puts it off or only tells it, there is none. An order without more is a \
sale: a purchase is another document.
$1, $2… are the values of each known request, and V1, V2… those of the person, whose order can be another.
Answer only JSON: {"known": number or 0, "values": ["V2", "V1", …]}: for $1, $2… in that order, the name of its value."""
SAME = """Two requests for the same business program, A and B. A person wrote A in their own way. A program wrote B, \
and it may have chosen the wrong one. Would B do what the person of A wants?
These are differences: another document (a sale is not a purchase, nor an invoice an order), another state or another \
set of records, a limit that goes the other way or that A includes and B does not, another field, a field with more to its name (the telephone of the company is not just the telephone), another calculation \
or rounding, to validate, finish or receive a delivery, a receipt, a transfer or a manufacturing order where the other only confirms it, a value with another purpose, something that only one of them does, and that A does not order it now: it \
asks what would happen, denies it, puts it off or waits for somebody.
These are not: other words or another order, the jargon of an office (a quotation or an offer is a draft sale order, to approve it is to confirm it, a request for \
quotation a draft purchase, to validate or post an invoice is to confirm it, a lead is an opportunity, \
a worker or "asalariado" is an employee, "plaza" or "cargo" is the job position, records linked to something are its records), a polite way to \
order it ("could you…?", "would you archive…?", "we await that…", "pending: …"), a reason, haste, \
"nothing else", to look for, open, check or go over the same records only to make that change, "in 25 days", "25 days from today" and \
"dentro de 25 días", which are the same day, a word that A leaves out \
and B makes plain (that a place is a city, that the limit is on the order, that a task is for the person who asks), something said \
of a group that is done to each of its records, a document made for somebody, who is its customer or supplier, and \
what to do exactly at the limit when A does not say it.
Answer only JSON: {"differences": ["short"], "same": true or false}"""

ORDER = """A person wrote a message to the assistant of a business program. You also get one change that a program read in it. \
Say whether the message orders the assistant to make exactly that change now.
It is an order too when it is a polite question ("could you…?"), a wish, a note of a task for the assistant, or comes with \
a reason, a greeting, haste, a complaint about something else, "when you can", "if possible", "if somebody could…, thanks" or "I would be grateful if you…", which do not put it off. \
It is also one to say that the current value is wrong, give the right one and ask for it to be corrected. Words in English ("change", "set", "value") say the same. The #number says which record it is, even \
if the message only calls it document, record or file.
It is not when the person: asks how, whether or why; asks to see, check, look for, prepare, propose, print, send, \
translate or remember it; tells that it was done, that somebody else will do it or asked for it, or how it should be by a rule, \
a manual or the person's opinion without asking for it; asks the assistant to tell or charge somebody else with it, to say when it changes, or to lock it; \
calls somebody else by name to do it; denies it, \
doubts or offers options; puts it off ("when there is time", "at some point", "as soon as we can") or waits for something or somebody; tells what \
another person would like, or thanks that it is so; sets a condition; gives an example, a quote or a joke; \
wants it undone, added to what is there, in another document or only in a part; or orders any other change besides that one.
Look first for what would make it not an order. In doubt it is not.
Answer only JSON: {"against": "short, or empty", "same": true or false}"""

READ = """You read messages that reach the assistant of a business program. Each one is about a record, marked with #. Write down what the message says; do not decide whether to do it.
"act": what the person does with the message:
  "request": wants whoever reads it to make the change: an order, a polite or indirect request, a question that asks for it ("could it be changed?", "if somebody can fix it, thanks"), a proposal to change it, a complaint that asks to have it fixed, or a short note with the change.
  "inform": only tells which value is right, that one is wrong or how things are, and asks for nothing.
  "other": speaks of an account, an application or a device of the person and not of what the record says, asks how or why, quotes a text or a manual, tells what was done or promised, remembers a future task, talks to or about another person who will do it, denies it, or anything else.
"changes": one entry for each thing that the person wants changed: {"field": one of the given names, or "another" if none is that one, \
"new": the new value copied from the message letter by letter and whole, without quotes, explanations or the old value, or null if the message does not give it exactly, \
"old": the value that it replaces, or null}. What something is called is its name, also when it is a street or a building: "this street is called X" \
and "correct the name of the street, it is X" are about the name. An address is where the record is.
"kind": "set" if it is only to put the new value in that field, also if it was empty or missing ("add the name…"); "other" if it is to move something, add to what the field already says, delete, copy, look for, only check, prepare, tell, schedule or anything else.
"condition": true if it depends on something, is put off, or is only for some case. Courtesy is not a condition.
Answer only JSON: {"act": "...", "changes": [...], "kind": "...", "condition": false}"""

KIND = """A message reached the assistant of a business program. Somebody thinks that it orders the change below. Say what kind of message it is:
"order": the person tells or asks the assistant itself to make the change: an imperative, "could you…?", "I need you to…", "please…", "I want it to be…", "I would be grateful if you…", "we ask you to…", also in plural or very formal, "could somebody…?" or "if somebody can…, thanks" said to whoever reads it, a task in a list, or a short note to the assistant with the record, the field and the new value.
"wish": it only says that something should or could be so, that it is pending or that it would be good. Nobody is told to do it. But "it has to be…", "it is necessary to…" or "it must be…" with the new value is an order.
"other person": it speaks to somebody else by their own name ("Ana, …"), or asks that somebody else does it. A friendly word ("guapo", "majo", "mae", "che") is the assistant.
"question": it asks if it is possible or allowed, how or why.
"title": a title, a subject, a quote or an example.
"state": it tells how it is or was, or gives thanks for it.
"more": it asks for something else, also or instead: to export, schedule, look for, check, tell, lock, copy or move it, to add to what there is, or to do it later or only in some case.
Answer only JSON: {"kind": "one of them"}"""


WHO = """You read messages that reach the assistant of a business program. Find the one record whose data the person wants to have changed.
"record": its name, code or number, copied from the message letter by letter and whole, without the word for its kind ("customer", "order", "the product") and without the new or the old value. \
null if the message does not ask for a change, if it is about several records or a group of them, or if it does not name it. Somebody who only called, told it or will do it is not the record. \
The line of an order, or the order of a customer, is not the customer.
"kind": the given document that it is, or null if it is none of them. A customer, a supplier or a company is a contact.
Answer only JSON: {"record": "...", "kind": "..."}"""
# "S.L.", "SA" at the end: people leave it out.
LEGAL = re.compile(r"[\s,]+s\.?\s?(?:l|a)\.?(?:\s?u\.?)?\s*$")
SMALL = {"de", "del", "la", "el", "los", "las", "y", "e", "en"}


def words(name):
    """What has to match in a name. Accents, capitals and small words do not count."""
    return set(re.findall(r"[^\W_]+", LEGAL.sub("", reader.fold(name)))) - SMALL


def who(text, nouns, ask):
    """The name of the record that a message is about, as it is written there, and which of the nouns it is."""
    said = _json(ask(WHO, f"Documents: {', '.join(nouns)}\nMessage: {text}"))
    name, noun = said.get("record"), said.get("kind")
    if type(name) is str and noun in nouns and reader.fold(name) in reader.fold(text) and any(len(w) > 2 for w in words(name) - words(" ".join(nouns))):
        return name, noun


def pick(reply, labels):
    """Which one the person chose among several: its number, or words that only it has."""
    reply = reply.strip(" .!¡«»\"\n")
    if re.fullmatch(r"[1-9]", reply):
        return int(reply) - 1 if int(reply) <= len(labels) else None
    said = words(reply)
    same = [i for i, label in enumerate(labels) if said == words(label)] or [i for i, label in enumerate(labels) if said and said <= words(label)]
    return same[0] if len(same) == 1 else None


def _holes(text):
    known = flow.read(text)
    return known and (known[0], HOLE.findall(known[0]), known[1])


def _numbered(pattern, name):
    count = iter(range(1, 100))
    return HOLE.sub(lambda _: f"{name}{next(count)}", pattern)


def fitting(text, learned):
    """The learned requests, one of each wording, that take the same kinds of values as this one."""
    mine = _holes(text)
    if not mine or not mine[1]:
        return []
    out = {}
    for other in learned:
        known = _holes(other)
        if known and known[0] != mine[0] and Counter(known[1]) == Counter(mine[1]):
            out.setdefault(known[0], other)
    return list(out.values())[:MAX_KNOWN]


def ask(text, known):
    """What to send to find which one it is."""
    pattern, _, inputs = _holes(text)
    values = ", ".join(f"V{i} = {json.dumps(v, ensure_ascii=False)}" for i, v in enumerate(inputs, 1))
    told = "\n".join(f"{i}. {_numbered(_holes(other)[0], '$')}" for i, other in enumerate(known, 1))
    return f"Known requests:\n{told}\n\nRequest of the person: {_numbered(pattern, 'V')}\n{values}"


def _json(answer):
    try:
        data = json.loads(answer[answer.index("{") : answer.rindex("}") + 1])
    except ValueError:
        return {}
    return data if type(data) is dict else {}


def rewrite(text, known, answer):
    """The request in the learned words with its own values, or nothing if the answer does not hold."""
    said = _json(answer)
    number, order = said.get("known"), said.get("values")
    if type(number) is not int or not 1 <= number <= len(known) or type(order) is not list:
        return
    values, at = list(map(str, _holes(text)[2])), []
    for name in (str(given).strip('#"') for given in order):
        # Some models write the value instead of its name. Two equal ones are interchangeable.
        named = [int(name[1:]) - 1] if re.fullmatch(r"V[1-9][0-9]?", name) else [
            i for i, value in enumerate(values) if value == name and i not in at]
        at += named[:1]
    if sorted(at) != list(range(len(values))):
        return
    words = known[number - 1]
    for mark in "«»“”":
        words, text = words.replace(mark, '"'), text.replace(mark, '"')
    mine = [found[0] for found in flow.TOKEN.finditer(text)]
    given = iter(at)
    out = flow.TOKEN.sub(lambda _: mine[next(given)], words)
    before, after, now = _holes(known[number - 1]), _holes(text), _holes(out)
    if now and now[0] == before[0] and now[2] == [after[2][i] for i in at]:
        return out


def change(text, plain):
    return f"Message: {text}\nChange: {plain}"


def one(text, skills, ask):
    """The change of one field that a message seems to order, in the wording that intent.py reads, and whether it is sure.

    It is never sure if it has no verb, or if READ does not see a request now, whatever the others say.

    ask(instructions, content) is the AI. Sure is that two kinds of reading agree: one that looks for reasons against it
    (ORDER and KIND), and the local reader or READ. If only READ sees it, two times out of three, the person has to say.
    """
    def ordered(plain):
        said = change(text, plain)
        return agrees(ask(ORDER, said)) and orders(ask(KIND, said))

    def told():
        said = _json(ask(READ, f"Fields: {', '.join(sorted({field for _, field, _ in about or skills}))}\nMessage: {text}"))
        return said, said.get("act") == "request" and said.get("kind") == "set" and said.get("condition") is False

    def clear(plain):
        skill, _, (value, *_) = intent.parse(plain)
        # "Llamada de Teruel" can be read as "de Teruel": nobody writes that as a whole value.
        field = skill.split("|")[2]
        if reader.half_said(text, skill.split("|")[1], field, value, skills):
            return False
        return not reader.note(text, field) and not reader.names_another(text, field, skills) and not re.match(r"(?:de|del|y|con|por)\s", str(value))

    def seen():
        said, now = told()
        changes = said.get("changes")
        if type(changes) is list and all(type(c) is dict for c in changes):
            # The postal code of an address is not another change.
            changes = [c for c in changes if not any(c is not d and str(c.get("new")) != str(d.get("new")) and str(c.get("new")) in str(d.get("new")) for d in changes)]
        if now and type(changes) is list and len(changes) == 1 and type(changes[0]) is dict:
            return reader.pointed(text, skills, changes[0].get("field"), changes[0].get("new"), changes[0].get("old"))

    about = []
    plain = reader.plain(text, skills)
    if plain and ordered(plain):
        return plain, clear(plain) and told()[1]
    about = [] if reader.later(text) else reader.about(text, skills)
    read = about and seen()
    if not read:
        return None, False
    if read != plain and ordered(read):
        return read, clear(read)
    # Two readings out of three.
    return (read, False) if seen() == read or seen() == read else (None, False)


def named(text, name, noun, number, skills, ask):
    """As one, for a message that names the record: number is the one that was found."""
    plain, sure = one(f"{noun} #{number}: {text}", skills, ask)
    # Without the value, the name has to be still there: "asigna el hotel a Laura" is not about Laura, and the name is not part of an address.
    if plain and reader.fold(name) not in reader.fold(text).replace(reader.fold(str(intent.parse(plain)[2][0])), " ", 1):
        return None, False
    return plain, sure


def compare(text, rewritten):
    return f"A: {text}\nB: {rewritten}"


def agrees(answer):
    return _json(answer).get("same") is True


def orders(answer):
    return _json(answer).get("kind") == "order"
