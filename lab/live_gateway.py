"""Host-side live bridge. The Odoo process never receives the gateway credential."""

import json
import re
import subprocess
import sys
import os
from urllib import request

MODEL = "deepseek/deepseek-v4.1-flash-1214"
SYSTEM = """Convert the Spanish instruction into two Odoo updates in order. Return JSON only, format {"steps":[{"model":"...","id":123,"values":{"field":"value"}},...]}. Allowed models and fields: purchase.order (origin, partner_ref, notes), sale.order (client_order_ref, origin), res.partner (city, street, phone). Preserve literal values without quotes. No other fields."""
BOOT = """import tempfile,sys,odoo.cli
sys.stdin=tempfile.TemporaryFile(mode="w+")
sys.stdin.write("exec(open('/mnt/lab/live_odoo.py').read())")
sys.stdin.seek(0)
odoo.cli.main()
"""


def query(key, text):
    if not re.fullmatch(
        r"Actualiza el contacto #\d+ calle a «Calle Demo \d+» y además cambia la compra #\d+ referencia de proveedor a «REF-\d+»",
        text,
    ):
        raise ValueError('Expected an artificial request')
    payload = dict(
        model=MODEL,
        messages=[dict(role="system", content=SYSTEM), dict(role="user", content=text)],
        temperature=0,
        max_tokens=260,
        reasoning_effort="none",
        response_format={"type": "json_object"},
        providerOptions={"gateway": {"only": ["token-pass"]}},
    )
    req = request.Request(
        "https://ai-gateway.vercel.sh/v1/chat/completions",
        json.dumps(payload).encode(),
        {"Content-Type": "application/json", "Authorization": "Bearer " + key},
    )
    with request.urlopen(req, timeout=20) as response:
        data = json.load(response)
    try:
        answer = json.loads(data["choices"][0]["message"]["content"])
    except (ValueError, TypeError):
        answer = {}
    return answer, data["usage"]["cost"]


def run(key):
    cmd = [
        "docker",
        "exec",
        "-i",
        "-e",
        "PYTHONPATH=/tmp/inv/lib:/opt/odoo:/mnt/lab",
        "sf-core-app",
        "python3",
        "-c",
        BOOT,
        "shell",
        "--db_host=sf-core-db",
        "--db_user=odoo",
        "-d",
        "forge",
        "--addons-path=/mnt/sf",
        "--log-level=error",
        "--no-http",
        "--max-cron-threads=0",
    ]
    with subprocess.Popen(
        cmd, stdin=subprocess.PIPE, stdout=subprocess.PIPE, text=True, encoding="utf-8"
    ) as proc:
        cost = None
        count = 0
        for line in proc.stdout:
            if line.startswith("ASK "):
                assert cost is None and count < 60
                for attempt in range(3):
                    try:
                        result, cost = query(key, line[4:].strip())
                        break
                    except TimeoutError:
                        print("timeout", count, file=sys.stderr, flush=True)
                        if attempt == 2:
                            raise
                print(json.dumps(result), file=proc.stdin, flush=True)
            elif line.startswith("PAIR "):
                row = json.loads(line[5:])
                assert row["called"] == (cost is not None)
                print(json.dumps(dict(**row, quota=cost or 0)), flush=True)
                count += 1
                cost = None
        assert proc.wait() == 0 and count == 60


if __name__ == "__main__":
    run(os.environ["AI_GATEWAY_API_KEY"])
