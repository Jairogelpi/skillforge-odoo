# Copyright 2026 jairogelpi

"""The Model Context Protocol: how Claude, ChatGPT and others use tools of a server.

It speaks the version without sessions (2026-07-28) and the previous ones, which start with
"initialize". Nothing is remembered between two calls. This file knows nothing about Odoo.
"""

import base64
import json
import re

MODERN = ("2026-07-28",)
LEGACY = ("2025-11-25", "2025-06-18", "2025-03-26")
SERVER = {"name": "skillforge", "title": "SkillForge", "version": "1.0.0"}
META = "io.modelcontextprotocol/"
TOOLS_TTL = 300_000


def problem(status, message_id, code, message, data=None):
    error = {"code": code, "message": message, **({"data": data} if data else {})}
    return status, {"jsonrpc": "2.0", "id": message_id, "error": error}


def _header_text(value):
    """A header can carry a name with any letter, wrapped in base64."""
    wrapped = re.fullmatch(r"=\?base64\?([A-Za-z0-9+/=]*)\?=", value or "")
    if not wrapped:
        return value
    try:
        return base64.b64decode(wrapped[1]).decode()
    except ValueError:
        return None


def _wrong_version(message_id, method, params, meta, headers):
    version = meta.get(f"{META}protocolVersion")
    if version is None and method != "server/discover":
        said = headers.get("Mcp-Protocol-Version")
        if method != "initialize" and said and said not in LEGACY:
            supported = ", ".join(MODERN + LEGACY)
            text = f"Unsupported protocol version. Supported: {supported}"
            return problem(400, message_id, -32600, text)
        return None
    if not isinstance(version, str):
        return problem(400, message_id, -32602, f"_meta needs {META}protocolVersion")
    if version not in MODERN:
        data = {"supported": list(MODERN), "requested": version}
        return problem(400, message_id, -32022, "Unsupported protocol version", data)
    if not isinstance(meta.get(f"{META}clientCapabilities"), dict):
        return problem(400, message_id, -32602, f"_meta needs {META}clientCapabilities")
    differs = (
        headers.get("Mcp-Protocol-Version") != version
        or headers.get("Mcp-Method") != method
        or (method == "tools/call" and _header_text(headers.get("Mcp-Name")) != params.get("name"))
    )
    if differs:
        return problem(400, message_id, -32020, "The headers do not say the same as the message")
    return None


def _describe(tool):
    return {
        "name": tool["name"],
        "title": tool["title"],
        "description": tool["description"],
        "inputSchema": tool["input"],
        "annotations": {
            "title": tool["title"],
            "readOnlyHint": tool["reads"],
            "destructiveHint": tool["destructive"],
            "idempotentHint": tool["reads"],
            "openWorldHint": False,
        },
    }


def answer(message, headers, *, instructions, tools, use):
    """Answer one message with the status and the body, or no body when there is nothing to say.

    ``tools`` is a list of dictionaries (name, title, description, input, reads, destructive), and
    ``use`` a function of the name and the arguments that returns {"ok", "result" | "error"}.
    """
    if (
        not isinstance(message, dict)
        or message.get("jsonrpc") != "2.0"
        or not isinstance(message.get("method"), str)
    ):
        return problem(400, None, -32600, "Send one JSON-RPC message")
    if "id" not in message:
        return 202, None
    method, message_id = message["method"], message["id"]
    if isinstance(message_id, bool) or not isinstance(message_id, (str, int, float)):
        return problem(400, None, -32600, "The id is not right")
    params = message.get("params") if isinstance(message.get("params"), dict) else {}
    meta = params.get("_meta") if isinstance(params.get("_meta"), dict) else {}
    if wrong := _wrong_version(message_id, method, params, meta, headers):
        return wrong
    modern = f"{META}protocolVersion" in meta
    kept = {"ttlMs": TOOLS_TTL, "cacheScope": "private"} if modern else {}

    def result(value):
        if modern:
            value = {"resultType": "complete", **value, "_meta": {f"{META}serverInfo": SERVER}}
        return 200, {"jsonrpc": "2.0", "id": message_id, "result": value}

    if method == "server/discover":
        about = {"supportedVersions": list(MODERN), "capabilities": {"tools": {}}}
        return result({**about, "instructions": instructions, **kept})
    if method == "initialize":
        asked = params.get("protocolVersion")
        return result(
            {
                "protocolVersion": asked if asked in LEGACY else LEGACY[0],
                "capabilities": {"tools": {}},
                "serverInfo": SERVER,
                "instructions": instructions,
            }
        )
    if method == "ping":
        return result({})
    if method == "tools/list":
        return result({"tools": [_describe(tool) for tool in tools], **kept})
    if method == "tools/call":
        name = params.get("name")
        if name not in [tool["name"] for tool in tools]:
            return problem(200, message_id, -32602, f"Unknown tool: {str(name)[:80]}")
        outcome = use(name, params.get("arguments"))
        if not outcome["ok"]:
            content = [{"type": "text", "text": outcome["error"]}]
            return result({"content": content, "isError": True})
        text = json.dumps(outcome["result"], ensure_ascii=False, default=str)
        value = json.loads(text)
        if not isinstance(value, dict):
            value = {"result": value}
            text = json.dumps(value, ensure_ascii=False)
        content = [{"type": "text", "text": text}]
        return result({"content": content, "structuredContent": value, "isError": False})
    status = 404 if modern else 200
    return problem(status, message_id, -32601, f"Unknown method: {method[:80]}")
