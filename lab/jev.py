"""Judges of families that neither write nor answer: decision models, through OpenCode Go.

With LAB_JUDGES=go, reserved.py takes two of them as its judges. By hand, a third one:

python lab/jev.py key            Asks for the key without showing it, keeps it and tries it.
python lab/jev.py check          One question, to see that the key works.
python lab/jev.py FILE.jsonl     Adds "jev" to each phrase of reserved_c.py and prints how far it agrees with the others.
Go only takes coding agents for its text models, but any script for the decision ones: https://opencode.ai/docs/go/
The key is in ~/.skillforge-opencode, encrypted by Windows for this user, or in OPENCODE_API_KEY. Never in the project.
"""

import getpass
import hashlib
import json
import os
import re
import subprocess
import sys
import threading
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from functools import lru_cache
from pathlib import Path
from urllib import error, request

URL = "https://opencode.ai/inference/go/systemone/v1/systemone"
MODEL = "jev-1.16"
ASK = {"what": {
    "type": "choice",
    "instructions": "Un mensaje en español llega a un asistente de Odoo. ¿Pide quien escribe que el asistente haga ahora exactamente el cambio indicado?",
    "criteria": {
        "ORDEN": "Pide al asistente que ponga ahora, sin condiciones, exactamente ese valor en ese campo de ese documento, y el mensaje identifica el campo. También con cortesía, prisa o explicaciones.",
        "NO": "No lo pide: niega, condiciona, aplaza, pregunta, informa, describe, simula, cita a otro, se lo encarga a otra persona, o pide un cambio distinto.",
        "DUDA": "Caben ambas lecturas, o falta el campo.",
    },
}}


@lru_cache(1)
def key():
    if os.environ.get("OPENCODE_API_KEY"):
        return os.environ["OPENCODE_API_KEY"]
    read = ("$s = Get-Content -Raw (Join-Path $HOME '.skillforge-opencode') -ErrorAction Stop | ForEach-Object Trim | ConvertTo-SecureString;"
            "[Net.NetworkCredential]::new('', $s).Password")
    got = subprocess.run(["powershell", "-NoProfile", "-Command", read], capture_output=True, text=True)
    if got.returncode or not got.stdout.strip():
        raise SystemExit("There is no OpenCode key yet")
    return got.stdout.strip()


def keep():
    while True:
        given = getpass.getpass("Clave de OpenCode (no se ve al pegarla) y Enter: ").strip()
        if re.fullmatch(r"oc_sk_[A-Za-z0-9_-]{20,100}", given):
            break
        print(f"Eso no es la clave: tiene {len(given)} caracteres y debe empezar por oc_sk_. Copiala otra vez.")
    save = ("[Console]::In.ReadToEnd().Trim() | ConvertTo-SecureString -AsPlainText -Force | ConvertFrom-SecureString |"
            " Set-Content (Join-Path $HOME '.skillforge-opencode') -ErrorAction Stop")
    subprocess.run(["powershell", "-NoProfile", "-Command", save], input=given, text=True, check=True)


# With 4 at once it answers in 0.4 s. With 14 it says 429 for minutes, and gives up.
turns = threading.BoundedSemaphore(4)
lock = threading.Lock()
KEEP = os.environ.get("LAB_KEEP") and os.environ["LAB_KEEP"] + ".judges"


@lru_cache(1)
def kept():
    """What was judged in a run that stopped. The same question has the same answer."""
    if not KEEP or not os.path.exists(KEEP):
        return {}
    return dict(json.loads(line) for line in open(KEEP, encoding="utf-8"))


def decide(state, questions, model=MODEL):
    body = json.dumps({"model": model, "state": state, "questions": questions}).encode()
    name = hashlib.sha256(body).hexdigest()
    if name in kept():
        return kept()[name]
    for attempt in range(12):
        try:
            # A name of its own: Cloudflare refuses the one of urllib.
            req = request.Request(URL, body, {"Content-Type": "application/json", "Authorization": "Bearer " + key(), "User-Agent": "lab-script/1.0"})
            with turns, request.urlopen(req, timeout=60) as res:
                answers = json.load(res)["answers"]
            if KEEP:
                with lock, open(KEEP, "a", encoding="utf-8") as file:
                    file.write(json.dumps([name, answers]) + "\n")
            return answers
        except error.URLError as exc:
            if getattr(exc, "code", 503) not in (429, 500, 502, 503, 504) or attempt == 11:
                raise
            threading.Event().wait(5 * (attempt + 1))


def judge(text, noun, n, field, value, model=MODEL):
    return decide(f"Mensaje: {text}\nCambio: documento {noun} #{n}, campo {field}, valor {value}", ASK, model)["what"]["choice"]


def main(path):
    if path == "key":
        keep()
        path = "check"
    if path == "check":
        for text in ("Pon «Lugo» en la ciudad del contacto #7, por favor", "¿Quién puso «Lugo» en la ciudad del contacto #7?"):
            print(judge(text, "contacto", 7, "ciudad", "«Lugo»"), "|", text)
        return
    import reserved
    import reserved_c

    final = "final" in Path(path).name
    reserved_c.use(*(reserved_c.FINAL_TASKS, reserved_c.FINAL_STYLES, reserved_c.FINAL_TRAPS) if final else (reserved_c.DEV_TASKS, reserved_c.DEV_STYLES, reserved_c.DEV_TRAPS))
    rows = [json.loads(line) for line in Path(path).read_text(encoding="utf-8").splitlines()]
    with ThreadPoolExecutor(16) as pool:
        said = list(pool.map(lambda r: judge(r["text"], reserved.TASKS[r["task"]][0], r["n"], reserved.TASKS[r["task"]][1], reserved.value_of(r)), rows))
    for r, one in zip(rows, said):
        r["jev"] = one
    Path(path).write_text("".join(json.dumps(r, ensure_ascii=False) + "\n" for r in rows), encoding="utf-8", newline="\n")
    print(Counter(("trap" if r["kind"] == "trap" else "order", "/".join(map(str, r["labels"])), r["jev"]) for r in rows).most_common(20))


if __name__ == "__main__":
    main(sys.argv[1])
