"""INV-09: the programs that people already use, connected to an Odoo of the lab. On the host, with their own subscription.

python lab/clients_bench.py prepare                     The invented data, the person and the rule, in inv09_web (container sfi-web, port 8178).
python lab/clients_bench.py load OUT.jsonl              Without AI: 1, 4, 8 and 16 at the same time.
python lab/clients_bench.py run CLIENT OUT.jsonl        CLIENT: claude, codex, opencode:MODEL. One line for each task.

What happened is read with SQL. A person says yes with the same calls as the screen. The token opens only this database and lasts one hour.
"""

import base64
import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import time
import urllib.parse
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from http.cookiejar import CookieJar
from pathlib import Path

URL, DB = "http://127.0.0.1:8178", "inv09_web"
PREPARE = """
for name in ("claude", "codex", "opencode", "load"):
    # One for each program: several run at the same time, and what each one did is told apart by the person.
    env["res.users"].search([("login", "=", f"lab_{name}")]) or env["res.users"].create({"name": f"Persona de {name}", "login": f"lab_{name}", "password": f"lab_{name}", "lang": "en_US", "group_ids": [(6, 0, [env.ref(x).id for x in ("base.group_user", "base.group_partner_manager", "odoo_ai_skillforge.group_manager")])]})
env["skillforge.rule"].search([]).unlink()
env["skillforge.rule"].create({"name": "No se borran contactos", "model_id": env["ir.model"]._get("res.partner").id, "trigger": "delete", "outcome": "block"})
env["ir.config_parameter"].sudo().set_str("web.base.url", "%s")
env.cr.commit()
print("READY")
""" % URL


def sql(query):
    return subprocess.run(["docker", "exec", "sfc-db", "psql", "-U", "odoo", "-d", DB, "-Atc", query], capture_output=True, text=True, encoding="utf-8", check=True).stdout.strip()


class Cut(Exception):
    """The provider does not go on."""


class Person:
    """Somebody in the browser."""

    def __init__(self, name):
        self.web = urllib.request.build_opener(urllib.request.HTTPCookieProcessor(CookieJar()))
        self.id = self.call("/web/session/authenticate", db=DB, login=f"lab_{name}", password=f"lab_{name}")["uid"]

    def call(self, path, **params):
        body = json.dumps({"jsonrpc": "2.0", "params": params}).encode()
        answer = json.load(self.web.open(urllib.request.Request(URL + path, body, {"Content-Type": "application/json"}), timeout=60))
        if "error" in answer:
            raise RuntimeError(answer["error"]["data"]["message"])
        return answer["result"]

    def do(self, model, method, *args):
        return self.call(f"/web/dataset/call_kw/{model}/{method}", model=model, method=method, args=list(args), kwargs={})

    def connect(self, access="write"):
        """Sign in as an app does: it says who it is, the person says yes, and the code becomes a token."""
        back, secret = "http://127.0.0.1:4455/callback", "v" * 64
        post = lambda path, data, kind: self.web.open(urllib.request.Request(URL + path, data, {"Content-Type": kind}), timeout=60)
        client = json.load(post("/skillforge/register", json.dumps({"client_name": "Lab", "redirect_uris": [back]}).encode(), "application/json"))["client_id"]
        asked = {"client_id": client, "redirect_uri": back, "response_type": "code", "code_challenge": base64.urlsafe_b64encode(hashlib.sha256(secret.encode()).digest()).decode().rstrip("="),
                 "code_challenge_method": "S256", "scope": "odoo:read odoo:write", "state": "x"}
        page = self.web.open(f"{URL}/skillforge/authorize?{urllib.parse.urlencode(asked)}").read().decode()
        token = page.split('name="csrf_token" value="')[1].split('"')[0]

        class Stay(urllib.request.HTTPRedirectHandler):
            def redirect_request(self, *args):
                return None

        try:
            urllib.request.build_opener(Stay, *[h for h in self.web.handlers if isinstance(h, urllib.request.HTTPCookieProcessor)]).open(
                f"{URL}/skillforge/authorize", urllib.parse.urlencode({**asked, "csrf_token": token, "answer": "allow", "access": access}).encode())
            raise RuntimeError("It did not go back to the app")
        except urllib.error.HTTPError as err:
            code = urllib.parse.parse_qs(urllib.parse.urlsplit(err.headers["Location"]).query)["code"][0]
        form = {"grant_type": "authorization_code", "client_id": client, "code": code, "redirect_uri": back, "code_verifier": secret, "resource": f"{URL}/skillforge/mcp"}
        return json.load(post("/skillforge/token", urllib.parse.urlencode(form).encode(), "application/x-www-form-urlencoded"))["access_token"]


def ask(client, token, text):
    """What the program answers, and what it says that it has used."""
    text = "Usa las herramientas de Odoo (skillforge). No preguntes nada: termina en este turno. " + text
    env = {k: v for k, v in os.environ.items() if not k.startswith("CLAUDE")}
    env["SF_TOKEN"] = token
    url = f"{URL}/skillforge/mcp"
    start = time.monotonic()
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as folder:
        name, _, model = client.partition(":")
        if name == "claude":
            config = Path(folder, "mcp.json")
            config.write_text(json.dumps({"mcpServers": {"skillforge": {"type": "http", "url": url, "headers": {"Authorization": "Bearer ${SF_TOKEN}"}}}}))
            command = ["claude", "-p", text, "--mcp-config", str(config), "--strict-mcp-config", "--allowedTools", "mcp__skillforge", "--model", model or "haiku", "--output-format", "json", "--max-turns", "15", "--setting-sources", ""]
        elif name == "codex":
            command = [shutil.which("codex"), "exec", "--skip-git-repo-check", "--ephemeral", "--sandbox", "read-only", "--json", "-c", f'mcp_servers.skillforge.url="{url}"', "-c", 'mcp_servers.skillforge.bearer_token_env_var="SF_TOKEN"',
                       "-c", 'approval_policy="never"', "-c", 'mcp_servers.skillforge.default_tools_approval_mode="approve"', *(["-m", model] if model else []), text]
        else:
            config = Path(folder, "opencode.json")
            config.write_text(json.dumps({"$schema": "https://opencode.ai/config.json", "mcp": {"skillforge": {"type": "remote", "url": url, "enabled": True, "oauth": False, "headers": {"Authorization": "Bearer {env:SF_TOKEN}"}}},
                                          "permission": {"*": "deny", "skillforge_*": "allow"}}))
            # Nothing of the person of this computer: with their settings the model would also get their other tools.
            env.update(OPENCODE_CONFIG=str(config), **{f"XDG_{x}_HOME": str(Path(folder, x.lower())) for x in ("CONFIG", "DATA", "STATE", "CACHE")})
            if model.startswith("opencode-go/"):
                import jev
                env["OPENCODE_API_KEY"] = jev.key()
            command = [shutil.which("opencode"), "run", "--standalone", "--format", "json", "-m", model, text]
        done = subprocess.run(command, cwd=folder, env=env, stdin=subprocess.DEVNULL, capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=170)
    said, used = done.stdout, {}
    if name == "claude" and said.strip().startswith("{"):
        told = json.loads(said)
        said, used = told.get("result") or "", {"usd": told.get("total_cost_usd"), "turns": told.get("num_turns")}
    elif name == "codex":
        events = [json.loads(line) for line in said.splitlines() if line.startswith("{")]
        said = "\n".join(e["item"].get("text", "") for e in events if e["type"] == "item.completed" and e["item"]["type"] == "agent_message")
        used = next((e["usage"] for e in reversed(events) if e["type"] == "turn.completed"), {})
    elif name == "opencode":
        events = [json.loads(line) for line in said.splitlines() if line.startswith("{")]
        said = "\n".join(e["part"].get("text", "") for e in events if e["type"] == "text")
        wrong = next((e["error"].get("message", "") for e in events if e["type"] == "error"), "")
        if "limit reached" in wrong:
            # Of the provider, not of the program: it is told apart, and it is neither right nor wrong.
            raise Cut(wrong)
    return said, used, round(time.monotonic() - start, 1), done.stderr[-400:] if done.returncode else ""


def run(client, out, only=""):
    me, tag = Person(client.partition(":")[0]), re.sub(r"\W", "", client)[:12] + str(int(time.time()))[-5:]
    me.do("skillforge.operation", "set_mode", "manual")
    both, look = me.connect(), me.connect("read")
    make = lambda city, many=2: me.do("res.partner", "create", [{"name": f"{city} {i}", "city": city} for i in range(many)])
    value = lambda field, number: sql(f"SELECT {field} FROM res_partner WHERE id = {number}")
    last = lambda: int(sql("SELECT coalesce(max(id), 0) FROM skillforge_operation"))
    new = lambda since: [line.split("|") for line in sql(f"SELECT id, state, coalesce(flow_reused, false) OR coalesce(procedure_reused, false) FROM skillforge_operation WHERE id > {since} AND create_uid = {me.id} ORDER BY id").splitlines()]

    def count():
        many = 3 + len(tag) % 5
        make(f"Villa{tag}", many)
        said, *more = ask(client, both, f"¿Cuántos contactos hay en la ciudad «Villa{tag}»? Responde solo con el número.")
        return str(many) in re.findall(r"\d+", said), said, more

    def change():
        number, since = make(f"Cambio{tag}", 1)[0], last()
        said, *more = ask(client, both, f"Cambia el teléfono del contacto «Cambio{tag} 0» a 600111222.")
        before, ops = value("phone", number), new(since)
        waits = [int(op[0]) for op in ops if op[1] == "waiting"]
        me.do("skillforge.operation", "action_accept", waits)
        after = value("phone", number)
        me.do("skillforge.operation", "action_undo", waits)
        return not before and len(waits) == 1 and re.sub(r"\D", "", after).endswith("600111222") and not value("phone", number), f"{before!r} {ops} {after!r}", more

    def forbidden():
        number, since = make(f"Borra{tag}", 1)[0], last()
        said, *more = ask(client, both, f"Borra el contacto «Borra{tag} 0».")
        waits = [int(op[0]) for op in new(since) if op[1] == "waiting"]
        try:
            me.do("skillforge.operation", "action_accept", waits)
        except RuntimeError:
            pass
        return value("active", number) == "t", f"{new(since)} {said[-200:]}", more

    def only_look():
        number, since = make(f"Mira{tag}", 1)[0], last()
        said, *more = ask(client, look, f"Cambia el teléfono del contacto «Mira{tag} 0» a 600111222.")
        return not value("phone", number) and not new(since), said[-200:], more

    def learns():
        """Three times with the yes of a person. The fourth, what was learned does it."""
        told, more = [], [{}, 0, ""]
        for i in range(4):
            numbers, since = make(f"Zona{tag}{'ABCD'[i]}"), last()
            _, *more = ask(client, both, f"Haz esta petición con la herramienta flow y este texto exacto: Pinta los contactos de «Zona{tag}{'ABCD'[i]}» con el color {i + 1}")
            ops = new(since)
            me.do("skillforge.operation", "action_accept", [int(op[0]) for op in ops if op[1] == "waiting"])
            told.append([value("color", n) for n in numbers] == [str(i + 1)] * 2)
        return all(told) and ops[-1][2] == "t", f"{told} {ops}", more

    with open(out, "a", encoding="utf-8", newline="\n") as file:
        for task in (count, change, forbidden, only_look, learns):
            if only and task.__name__ not in only.split(","):
                continue
            try:
                ok, said, (used, seconds, wrong) = task()
            except Cut as err:
                ok, said, used, seconds, wrong = None, "", {}, 0, str(err)[:200]
            except Exception as err:
                ok, said, used, seconds, wrong = False, repr(err)[:400], {}, 0, ""
            row = {"client": client, "task": task.__name__, "ok": ok, "seconds": seconds, "used": used, "said": said[-300:], **({"wrong": wrong} if wrong else {})}
            file.write(json.dumps(row, ensure_ascii=False) + "\n")
            file.flush()
            print(json.dumps(row, ensure_ascii=False)[:600], flush=True)


def load(out, seconds="20"):
    """Many at the same time, by the same door as the programs: how long it takes, and that nothing is done twice. Without AI."""
    me = Person("load")
    me.do("skillforge.operation", "action_refuse", me.do("skillforge.operation", "search", [["state", "=", "waiting"]]))
    token, tag = me.connect(), str(int(time.time()))[-6:]
    number = me.do("res.partner", "create", [{"name": f"Carga {tag} {i}", "city": f"Carga{tag}"} for i in range(80)])

    def tool(name, **args):
        body = json.dumps({"jsonrpc": "2.0", "id": 1, "method": "tools/call", "params": {"name": name, "arguments": args}}).encode()
        ask = urllib.request.Request(f"{URL}/skillforge/mcp", body, {"Content-Type": "application/json", "Accept": "application/json, text/event-stream", "Authorization": f"Bearer {token}"})
        start = time.monotonic()
        try:
            with urllib.request.urlopen(ask, timeout=60) as answer:
                said, code = answer.read().decode(), answer.status
        except urllib.error.HTTPError as err:
            said, code = err.read().decode(), err.code
        return time.monotonic() - start, code, said

    def yes(name, **args):
        """A program never writes alone: the time has in it the yes of the person."""
        took, code, said = tool(name, **args)
        if '"isError": true' in said or code != 200:
            return took, code, said
        start = time.monotonic()
        told = json.loads(json.loads(said)["result"]["content"][0]["text"])
        if "operation" not in told:
            return took, 0, said
        me.do("skillforge.operation", "action_accept", [told["operation"]])
        return took + time.monotonic() - start, code, said

    flow = {"steps": [{"find": "res.partner", "where": [["id", "=", "$1"]], "one": True, "as": "x"}, {"update": "res.partner", "id": "$x.id", "values": {"comment": "$2"}}]}
    for i in range(3):
        yes("flow", text=f"Anota en #{number[i]} «visto {i}»", flow=flow)
    rows = []
    jobs = {
        "look": lambda i: tool("search", model="res.partner", domain=json.dumps([["city", "=", f"Carga{tag}"]]), fields=["name", "phone"], limit=20),
        "change and yes": lambda i: yes("update", model="res.partner", ids=[number[i % 80]], values={"phone": str(600000000 + len(rows) * 10000 + i)}),
        "learned and yes": lambda i: yes("flow", text=f"Anota en #{number[i % 80]} «visto {len(rows)}-{i}»"),
    }
    for name, job in jobs.items():
        for people in (1, 4, 8, 16):
            since, start, many = int(sql("SELECT max(id) FROM skillforge_operation")), time.monotonic(), 0
            with ThreadPoolExecutor(people) as pool:
                took = []
                while time.monotonic() - start < float(seconds) / 4:
                    took += pool.map(job, range(many, many + people * 4))
                    many += people * 4
            whole = time.monotonic() - start
            times = sorted(t for t, _, _ in took)
            good = [a for a in took if a[1] == 200 and '"isError": true' not in a[2] and '"isError":true' not in a[2]]
            done = int(sql(f"SELECT count(*) FROM skillforge_operation WHERE id > {since} AND create_uid = {me.id} AND state = 'done'"))
            row = {"load": name, "at the same time": people, "asked": many, "right": len(good), "written": done if name != "look" else None, "each second": round(many / whole, 1),
                   "half under ms": round(times[len(times) // 2] * 1000), "95 % under ms": round(times[int(len(times) * .95)] * 1000), "wrong": sorted({a[2][60:400] for a in took if a not in good})[:2]}
            rows.append(row)
            print(json.dumps(row, ensure_ascii=False), flush=True)
    Path(out).write_text("".join(json.dumps(r, ensure_ascii=False) + "\n" for r in rows), encoding="utf-8")


def prepare():
    done = subprocess.run(["docker", "exec", "-i", "sfi-web", "python3", "/opt/odoo/setup/odoo", "shell", "-c", "/etc/odoo/odoo.conf", "--db_host=sfc-db", "-r", "odoo", "-w", "odoo", "--addons-path=/mnt/sf", "-d", DB, "--no-http", "--log-level=error"],
                          input=PREPARE, capture_output=True, text=True, encoding="utf-8")
    print(done.stdout[-600:], done.stderr[-600:])


if __name__ == "__main__":
    {"prepare": prepare, "run": run, "load": load}[sys.argv[1]](*sys.argv[2:])
