"""Run only in the dedicated disposable sfbench container."""
import hashlib
import fcntl
import json
import os
from pathlib import Path
import subprocess
import tempfile
import time
import zipfile
import traceback
import uuid
from unittest.mock import patch
from odoo.addons.odoo_ai_skillforge.tools import llm_client

from odoo.service.model import call_kw

# Another set made with exam.py: LAB_ARCHIVE and the LAB_DIGEST that it printed.
ARCHIVE = Path(os.environ.get("LAB_ARCHIVE", "/lab/erp.zip"))
DIGEST = os.environ.get("LAB_DIGEST", "32b46bf5ab831993c08a38f261f35701e1b7220d5222606e6e9a261c53a5c458")

# What the setup tells the scorer. One for each worker: with a shared one, they spoil the scores of each other.
SEEDED = f"/tmp/repair_seeded_records_{os.getpid()}.json"


class Connection:
    def __init__(self, env):
        self.env = env

    def get_model(self, model):
        return Proxy(self.env[model])


class Proxy:
    def __init__(self, records):
        self.records = records

    def __getattr__(self, method):
        def invoke(*args, **kw):
            if self.records._name == "ir.module.module":
                if method == "update_list":
                    return
                assert method in ("search", "read")
            if self.records._name == "ir.config_parameter":
                if method in ("get_param", "set_param"):
                    return getattr(self.records, method.replace("_param", "_str"))(*args, **kw)
            args = list(args)
            if "ids" in kw:
                args.insert(0, kw.pop("ids"))
            if "vals_list" in kw:
                args.append(kw.pop("vals_list"))
            with self.records.env.cr.savepoint():
                value = call_kw(self.records, method, args, kw)
                return json.loads(json.dumps(value, default=str))
        return invoke


def definitions(source):
    ns = {"__name__": "erp_bench"}
    source = source.replace("/tmp/repair_seeded_records.json", SEEDED)
    exec(source.replace("import odoolib as _odoolib", "").replace("import odoolib", ""), ns)
    return ns


def seed(read, conn):
    Path(SEEDED).unlink(missing_ok=True)
    source = read("environment/setup_scenario.py").split("\n_host =")[0]
    setup = definitions(source)["ScenarioSetup"](conn)
    setup.setup(json.loads(read("environment/scenario_data.json")))
    Path("/tmp/saas_setup_complete").touch()


def verify(read, conn):
    with tempfile.TemporaryDirectory() as out:
        ns = definitions(read("tests/checks.py").replace("/logs/verifier", out))
        ns["conn"] = conn
        script = read("tests/test.sh")
        bridge = """
exec 3>&1 4<&0
check() {
    echo "RULE $*" >&3
    local r
    read -r r <&4
    echo "$r"
}
"""
        script = script[:script.index("# ── Wait")] + bridge + script[script.index("# ── Scoring helpers"):]
        script = "\n".join(line for line in script.splitlines() if "ODOO[" not in line and "ODOO_PID" not in line)
        with subprocess.Popen(["bash", "-c", script.replace("/logs/verifier", out)],
                              stdin=subprocess.PIPE, stdout=subprocess.PIPE, text=True) as proc:
            try:
                for line in proc.stdout:
                    if line.startswith("RULE "):
                        _, name, *args = line.split()
                        result = ns["CHECKS"][name](*args)
                        print("NA" if result == "NA" else "PASS" if result else "FAIL",
                              file=proc.stdin, flush=True)
                if proc.wait():
                    raise RuntimeError("Scorer failed")
            finally:
                proc.kill()
        return json.loads(Path(out, "reward.json").read_text())


def main(env, indexes=range(300), calibration=False):
    assert env.cr.dbname in {"sfbench", *(f"sfbench_v{i}" for i in range(4))}
    assert hashlib.sha256(ARCHIVE.read_bytes()).hexdigest() == DIGEST
    os.environ["SETUP_LOG_FILE"] = "/tmp/setup.log"
    with zipfile.ZipFile(ARCHIVE) as archive:
        tasks = sorted(i[:-len("instruction.md")] for i in archive.namelist()
                       if "/tasks/" in i and i.endswith("instruction.md"))
        assert len(tasks) == 300
        for index in indexes:
            def read(name):
                return archive.read(tasks[index] + name).decode()
            if not calibration:
                try:
                    # Several workers can resume from overlapping lists. Serialize
                    # each pair before inspecting its existing result files.
                    with (WORK / f"{index+2000}.lock").open("a") as lock:
                        fcntl.flock(lock, fcntl.LOCK_EX)
                        run_pair(env, read, index)
                except Exception:
                    traceback.print_exc()
                    (WORK / f"{index+2000}.error").write_text(traceback.format_exc())
                finally:
                    env.cr.rollback()
                    env.transaction.invalidate_ormcache("stable")
                continue
            path = WORK / f"{index+2000}.control"
            if path.exists():
                continue
            try:
                conn = Connection(env)
                seed(read, conn)
                blank = verify(read, conn)
                solver = definitions(read("solution/solver.py").split("\nOptimalSolver(_connect())")[0])
                solver["OptimalSolver"](conn).execute_plan()
                oracle = verify(read, conn)
                state = dict(blank=blank["overall_score"], oracle=oracle["overall_score"],
                             valid=not blank["passed"] and oracle["passed"])
                print(index+2000, state, flush=True)
                path.write_text(json.dumps(state))
                path.with_suffix(".error").unlink(missing_ok=True)
            except Exception:
                path.with_suffix(".error").write_text(traceback.format_exc())
            finally:
                env.cr.rollback()
                env.transaction.invalidate_ormcache("stable")
        if not calibration and len(list(WORK.glob("*.result"))) == 600:
            (WORK / "finished").touch()


WORK = Path("/work")
GATEWAY = os.getenv("SF_BACKEND") == "vercel"
MAIN = "deepseek/deepseek-v4.1-flash-1214" if GATEWAY else "qwen3:8b"
QUICK = "zai/glm-5.3-flash" if GATEWAY else "qwen3:1.7b"


def ask(env, text, enabled):
    params = env["ir.config_parameter"].sudo()
    params.set_str("skillforge.ai_url", "http://127.0.0.1:11546/v1")
    params.set_str("skillforge.ai_model", MAIN)
    params.set_str("skillforge.ai_quick_model", QUICK)
    params.set_bool("skillforge.no_saving", not enabled)
    assert env["skillforge.usage"]._is_saving() == enabled
    calls = []

    def send(provider, path, **kwargs):
        assert path == "chat/completions"
        start = time.monotonic()
        tmp = WORK / (uuid.uuid4().hex + ".tmp")
        tmp.write_text(json.dumps(kwargs["json"]))
        tmp.rename(tmp.with_suffix(".request"))
        reply = tmp.with_suffix(".response")
        while not reply.exists():
            if time.monotonic() - start > (20000 if GATEWAY else 950):
                raise TimeoutError("Inference relay not responding")
            time.sleep(0.1)
        data = json.loads(reply.read_text())
        reply.unlink()
        if "relay_error" in data:
            raise RuntimeError(data["relay_error"])
        choice = data["choices"][0]
        calls.append(dict(model=provider.model, usage=data["usage"], stop=choice["finish_reason"],
                          generation=data.get("generationId"), paused=data.get("paused", 0),
                          tools=[c["function"]["name"] for c in choice["message"].get("tool_calls") or []],
                          seconds=time.monotonic() - start))
        print(calls[-1], flush=True)
        return data

    chat = env["skillforge.chat"].with_user(env.ref("base.user_admin"))
    start = time.monotonic()
    with patch.object(llm_client, "_send", send):
        card = chat.say(None, text)
        for _ in range(40):
            if card["waiting"]:
                card = chat.decide(card["id"], card["waiting"], True)
            elif card["working"] and card["entries"][-1]["kind"] != "failed":
                card = chat.step(card["id"])
            else:
                break
        else:
            raise RuntimeError("Unexpected conversation loop")
    if not calls:
        raise RuntimeError("No AI call in cold run")
    return dict(seconds=time.monotonic()-start-sum(c["paused"] for c in calls), calls=calls,
                api_usd=sum(c["usage"]["cost"] for c in calls) if GATEWAY else 0,
                market_usd=sum(c["usage"].get("market_cost", 0) for c in calls),
                entries=[e["kind"] for e in card["entries"]])


def run_pair(env, read, index):
    task = index + 2000
    paths = {v: WORK / f"{task}-{v}.result" for v in ("base", "improved")}
    if all(p.exists() for p in paths.values()):
        return
    conn = Connection(env)
    seed(read, conn)
    text = read("instruction.md").split("# Odoo Environment")[0].strip()
    text += "\nUse the available SkillForge tools in Odoo to execute the task.\n## Common Odoo Models" + read("instruction.md").partition("## Common Odoo Models")[2]
    for variant in list(paths)[::(-1 if index % 2 else 1)]:
        path = paths[variant]
        if path.exists():
            continue
        print("Starting", task, variant, flush=True)
        with env.cr.savepoint() as sp:
            result = ask(env, text, variant == "improved")
            env.flush_all()
            result.update(task=task, variant=variant, reward=verify(read, conn))
            sp.rollback()
        env.transaction.invalidate_ormcache("stable")
        tmp = path.with_suffix(".partial")
        tmp.write_text(json.dumps(result))
        tmp.replace(path)
        print("Finished", task, variant, result["reward"]["overall_score"], flush=True)
    (WORK / f"{task}.error").unlink(missing_ok=True)
