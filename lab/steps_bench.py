"""INV-04B: what the steps after the 16th are worth. Run only in the disposable containers of the lab.

In Odoo:  odoo shell -d sfbench_vN … < lab/steps_bench.py   Several workers take the tasks from the same list.
On the host:  python lab/steps_bench.py serve WORK MAX_USD   Talks to the gateway: the key never enters the container. Needs AI_GATEWAY_API_KEY.
              python lab/steps_bench.py report WORK
LAB_AGENT=raw in the workers is any model with Odoo and without SkillForge. LAB_MODEL on the host changes the model of both.
Each task runs once. It is scored after the step 16, as if it had ended there, and again at the end.
"""

import json
import os
import random
import sys
import threading
import time
import traceback
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

FIRST = 16
# The first two runs had 4096, which cut the thinking of one step in five. SkillForge sets no limit for this model.
MAX_TOKENS = 16000
EFFORT = {"reasoning_effort": os.environ["LAB_EFFORT"]} if os.environ.get("LAB_EFFORT") else {}
# Only these may be read. The other 240 are for the confirmation, once: LAB_TASKS=confirm in the workers and here.
TASKS = list(range(2000, 2300, 5))
if os.environ.get("LAB_TASKS", "").isdigit():
    # A sample of the development ones, always the same.
    TASKS = sorted(random.Random(4).sample(TASKS, int(os.environ["LAB_TASKS"])))
if "," in os.environ.get("LAB_TASKS", ""):
    TASKS = [int(task) for task in os.environ["LAB_TASKS"].split(",")]
if "-" in os.environ.get("LAB_TASKS", ""):
    # Of another set, from the first to the last.
    first, last = map(int, os.environ["LAB_TASKS"].split("-"))
    TASKS = list(range(first, last + 1))
if os.environ.get("LAB_TASKS") == "confirm":
    TASKS = [task for task in range(2000, 2300) if task % 5]


def work(env):
    import hashlib
    import zipfile
    from unittest.mock import patch

    import full_bench as lab

    from odoo.addons.odoo_ai_skillforge.tools import llm_client

    assert env.cr.dbname.startswith("sfbench_v")
    assert hashlib.sha256(lab.ARCHIVE.read_bytes()).hexdigest() == lab.DIGEST
    os.environ["SETUP_LOG_FILE"] = "/tmp/setup.log"
    tasks = TASKS[:]
    # If the money ends before the list, what is done is still a fair sample.
    random.Random(4).shuffle(tasks)
    with zipfile.ZipFile(lab.ARCHIVE) as archive:
        folders = {int(n.split("/tasks/")[1][:4]): n[: -len("instruction.md")] for n in archive.namelist() if "/tasks/" in n and n.endswith("instruction.md")}
        for task in tasks:
            if (lab.WORK / "finished").exists():
                break
            try:
                (lab.WORK / f"{task}.taken").touch(exist_ok=False)
            except FileExistsError:
                continue

            def read(name):
                return archive.read(folders[task] + name).decode()

            try:
                result = one(env, lab, llm_client, patch, read)
                (lab.WORK / f"{task}.result").write_text(json.dumps({"task": task, **result}, default=str))
                print(task, result["at16"]["overall_score"], result["end"]["overall_score"], result["steps"], flush=True)
            except Exception:
                (lab.WORK / f"{task}.error").write_text(traceback.format_exc())
            finally:
                env.cr.rollback()
                env.transaction.invalidate_ormcache("stable")


def one(env, lab, llm_client, patch, read):
    conn, calls = lab.Connection(env), []
    # Here and not once: each task is undone whole.
    params = env["ir.config_parameter"].sudo()
    params.set_str("skillforge.ai_url", "http://127.0.0.1:11546/v1")
    params.set_str("skillforge.ai_model", "deepseek/deepseek-v4.1-flash-1214")
    params.set_bool("skillforge.no_saving", True)
    lab.seed(read, conn)
    text = read("instruction.md").split("# Odoo Environment")[0].strip()
    text += "\nUse the available SkillForge tools in Odoo to execute the task.\n## Common Odoo Models" + read("instruction.md").partition("## Common Odoo Models")[2]

    def send(provider, path, **kwargs):
        start, name = time.monotonic(), lab.WORK / f"{env.cr.dbname}-{time.time_ns()}"
        name.with_suffix(".tmp").write_text(json.dumps(kwargs["json"]))
        name.with_suffix(".tmp").rename(name.with_suffix(".request"))
        while not name.with_suffix(".response").exists():
            if time.monotonic() - start > 1500:
                raise TimeoutError("The relay does not answer")
            time.sleep(0.1)
        data = json.loads(name.with_suffix(".response").read_text())
        name.with_suffix(".response").unlink()
        if "relay_error" in data:
            raise RuntimeError(data["relay_error"])
        calls.append(dict(usage=data["usage"], paused=data["paused"], stop=data["choices"][0]["finish_reason"]))
        return data

    def score():
        env.flush_all()
        with env.cr.savepoint() as sp:
            reward = lab.verify(read, conn)
            sp.rollback()
        return reward

    if os.environ.get("LAB_AGENT") == "raw":
        start, text = time.monotonic(), text.replace("\nUse the available SkillForge tools in Odoo to execute the task.", "")
        messages = raw(env, text, send)
        so = dict(seconds=time.monotonic() - start - sum(c["paused"] for c in calls), usd=sum(float(c["usage"].get("cost") or 0) for c in calls), calls=len(calls))
        end = score()
        return dict(at16=end, end=end, spent=so, spent16=so, steps=len(calls), last=dict(kind="say"), calls=calls, messages=messages)

    chats, start, out, apart = env["skillforge.chat"].with_user(env.ref("base.user_admin")), time.monotonic(), {}, 0

    def so_far():
        return dict(seconds=time.monotonic() - start - apart - sum(c["paused"] for c in calls), usd=sum(float(c["usage"].get("cost") or 0) for c in calls), calls=len(calls))

    with patch.object(llm_client, "_send", send):
        card = chats.say(None, text)
        for _ in range(400):
            chat = chats.browse(card["id"]).sudo()
            if card["waiting"]:
                card = chats.decide(card["id"], card["waiting"], True)
            elif card["working"] and card["entries"][-1]["kind"] != "failed":
                if chat.steps == FIRST and "at16" not in out:
                    before = time.monotonic()
                    out.update(at16=score(), spent16=so_far())
                    apart += time.monotonic() - before
                card = chats.step(card["id"])
            else:
                break
        else:
            raise RuntimeError("Unexpected conversation loop")
    out["spent"] = so_far()
    out["end"] = score()
    out.setdefault("at16", out["end"])
    out.setdefault("spent16", out["spent"])
    return {**out, "steps": chat.steps, "last": card["entries"][-1], "calls": calls, "messages": chat.messages}


def raw(env, text, send, most=60):
    """The usual way to connect a model to Odoo: one tool that calls any public method, as the external API does."""
    from odoo import fields
    from odoo.service.model import call_kw

    mine = env(user=env.ref("base.user_admin"), su=False)
    system = (f"You are an agent that works in Odoo 20 for {mine.user.name}, in the company {mine.company.name}. Today is {fields.Date.today()}. Do the whole task with the tool odoo and check the result in Odoo "
              "before you finish. Nobody will answer questions. When everything is done, answer with a short summary and no more calls.")
    tool = {"type": "function", "function": {"name": "odoo", "description": "Call a public method of an Odoo model, as execute_kw of the external API: for methods of records args starts with the list of ids. "
            "For example search_read, read_group, fields_get, create, write, action_confirm.", "parameters": {"type": "object", "required": ["model", "method"], "properties": {
                "model": {"type": "string"}, "method": {"type": "string"}, "args": {"type": "array", "items": {}}, "kwargs": {"type": "object"}}}}}
    messages = [{"role": "system", "content": system}, {"role": "user", "content": text}]
    for _ in range(most):
        said = send(None, "chat/completions", json=dict(model="deepseek/deepseek-v4.1-flash-1214", messages=messages, tools=[tool]))["choices"][0]["message"]
        messages.append({**said, "role": "assistant"})
        if not said.get("tool_calls"):
            break
        for call in said["tool_calls"]:
            try:
                asked = json.loads(call["function"]["arguments"] or "{}")
                with env.cr.savepoint():
                    result = call_kw(mine[asked["model"]], asked["method"], asked.get("args") or [], asked.get("kwargs") or {})
                    env.flush_all()
                told = json.dumps(result.ids if hasattr(result, "ids") else result, default=str, ensure_ascii=False)
            except Exception as err:
                env.invalidate_all()
                told = f"{type(err).__name__}: {err}"
            messages.append({"role": "tool", "tool_call_id": call["id"], "content": told if len(told) <= 30000 else told[:30000] + " … cut: ask for less"})
    return messages


def serve(folder, limit):
    from http.client import HTTPException
    from urllib import error, request

    folder, lock, spent, asked = Path(folder), threading.Lock(), [0.0], set()

    def answer(path):
        body, paused = json.loads(path.read_bytes()), 0
        payload = dict(model=body["model"], messages=body["messages"], tools=body.get("tools", []), max_tokens=MAX_TOKENS, **EFFORT, providerOptions={"gateway": {"only": ["token-pass"]}})
        if os.environ.get("LAB_MODEL"):
            # Any provider, and with what it read before at the price of the cache.
            payload |= dict(model=os.environ["LAB_MODEL"], providerOptions={"gateway": {"caching": "auto"}})
        data = {"relay_error": "No answer"}
        for attempt in range(40):
            if spent[0] > float(limit):
                (folder / "finished").touch()
                data = {"relay_error": "Budget reached"}
                break
            try:
                req = request.Request("https://ai-gateway.vercel.sh/v1/chat/completions", json.dumps(payload).encode(),
                                      {"Content-Type": "application/json", "Authorization": "Bearer " + os.environ["AI_GATEWAY_API_KEY"]})
                with request.urlopen(req, timeout=360) as res:
                    got = json.load(res)
                with lock:
                    spent[0] += float(got["usage"].get("cost") or 0)
                if got["choices"]:
                    data = {**got, "paused": paused}
                    break
            except error.HTTPError as exc:
                data = {"relay_error": f"HTTP {exc.code} {exc.read()[:300].decode('utf8', 'replace')}"}
                if exc.code not in (402, 429) and exc.code < 500:
                    break
            except (OSError, ValueError, KeyError, TypeError, HTTPException) as exc:
                data = {"relay_error": type(exc).__name__}
            wait = min(60, 5 * (attempt + 1))
            time.sleep(wait)
            paused += wait
        path.with_suffix(".replying").write_text(json.dumps(data), encoding="utf-8")
        path.with_suffix(".replying").replace(path.with_suffix(".response"))
        path.unlink()

    told = 0
    with ThreadPoolExecutor(12) as pool:
        while sum(1 for p in folder.iterdir() if p.suffix in (".result", ".error")) < len(TASKS):
            for path in folder.glob("*.request"):
                if path.name not in asked:
                    asked.add(path.name)
                    pool.submit(answer, path)
            if time.time() - told > 300:
                told = time.time()
                print(time.strftime("%H:%M"), "done", len(list(folder.glob("*.result"))), "errors", len(list(folder.glob("*.error"))), "usd", round(spent[0], 3), flush=True)
            if (folder / "finished").exists() and not list(folder.glob("*.request")):
                break
            time.sleep(0.1)
    report(folder)


def report(folder):
    from statistics import median

    rows = [json.loads(p.read_text(encoding="utf-8")) for p in sorted(Path(folder).glob("*.result"))]
    for at, spent in (("at16", "spent16"), ("end", "spent")):
        right = sum(bool(r[at]["passed"]) for r in rows)
        usd = sum(r[spent]["usd"] for r in rows)
        print(at, f"{right}/{len(rows)}", "score", round(sum(r[at]["overall_score"] for r in rows) / len(rows), 2), "median s", round(median(r[spent]["seconds"] for r in rows), 1),
              "usd", round(usd, 4), "usd per success", round(usd / right, 5) if right else None, "calls", sum(r[spent]["calls"] for r in rows))
    print("won", [r["task"] for r in rows if r["end"]["passed"] and not r["at16"]["passed"]], "lost", [r["task"] for r in rows if r["at16"]["passed"] and not r["end"]["passed"]])


if "env" in globals():
    work(env)  # noqa: F821
elif __name__ == "__main__":
    {"serve": serve, "report": report}[sys.argv[1]](*sys.argv[2:])
