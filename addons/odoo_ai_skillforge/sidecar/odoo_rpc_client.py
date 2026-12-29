"""Stdlib-only Odoo 20 JSON-RPC 2.0 client for SkillForge AI sidecar."""

from __future__ import annotations

import json
import urllib.request
from dataclasses import dataclass
from typing import Any


@dataclass
class OdooConnectionConfig:
    base_url: str = "http://127.0.0.1:8069"
    database: str = "odoo20_dev"
    username: str = "admin"
    password: str = "admin"
    timeout_sec: int = 30


class OdooSkillForgeClient:
    """Talks to Odoo 20 `type="jsonrpc"` endpoints exposed by `odoo_ai_skillforge`."""

    def __init__(self, config: OdooConnectionConfig) -> None:
        self.config = config
        self._req_id = 0
        self._session_cookie: str | None = None

    def build_jsonrpc_payload(self, params: dict[str, Any]) -> dict[str, Any]:
        self._req_id += 1
        return {
            "jsonrpc": "2.0",
            "method": "call",
            "params": params,
            "id": self._req_id,
        }

    def _post_jsonrpc(self, path: str, params: dict[str, Any]) -> Any:
        url = f"{self.config.base_url.rstrip('/')}{path}"
        body = json.dumps(self.build_jsonrpc_payload(params)).encode("utf-8")
        headers = {"Content-Type": "application/json"}
        if self._session_cookie:
            headers["Cookie"] = self._session_cookie

        req = urllib.request.Request(url, data=body, headers=headers, method="POST")
        with urllib.request.urlopen(req, timeout=self.config.timeout_sec) as resp:
            set_cookie = resp.headers.get("Set-Cookie")
            if set_cookie and "session_id=" in set_cookie:
                self._session_cookie = set_cookie.split(";", 1)[0]
            data = json.loads(resp.read().decode("utf-8"))
        if "error" in data:
            raise RuntimeError(f"Odoo JSON-RPC error on {path}: {data['error']}")
        return data.get("result")

    def authenticate(self) -> dict[str, Any]:
        return self._post_jsonrpc(
            "/web/session/authenticate",
            {
                "db": self.config.database,
                "login": self.config.username,
                "password": self.config.password,
            },
        )

    def get_active_skills(self, code: str | None = None) -> list[dict[str, Any]]:
        params = {"code": code} if code else {}
        return self._post_jsonrpc("/skillforge/api/v1/skills/active", params)

    def harvest_traces(self, limit: int = 200, mark_harvested: bool = True) -> dict[str, Any]:
        return self._post_jsonrpc(
            "/skillforge/api/v1/traces/harvest",
            {"limit": limit, "mark_harvested": mark_harvested},
        )

    def stage_proposal(self, proposal_payload: dict[str, Any]) -> dict[str, Any]:
        return self._post_jsonrpc("/skillforge/api/v1/proposals/stage", proposal_payload)

    def evaluate_pdp(self, pdp_payload: dict[str, Any]) -> dict[str, Any]:
        return self._post_jsonrpc("/skillforge/api/v1/pdp/evaluate", pdp_payload)

    def verify_audit_chain(self) -> dict[str, Any]:
        return self._post_jsonrpc("/skillforge/api/v1/audit/verify", {})
