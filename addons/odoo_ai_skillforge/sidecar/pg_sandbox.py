"""Isolated PostgreSQL TEMPLATE Sandbox Manager for Odoo 20 Nightly Replay.

Clones an anonymized Odoo 20 template database in seconds (`CREATE DATABASE ... TEMPLATE`)
and guarantees teardown (`DROP DATABASE ... WITH (FORCE)`) even on crashes, while
enforcing a hard production-database blocklist.
"""

from __future__ import annotations

import contextlib
import re
import subprocess
import uuid
from dataclasses import dataclass, field
from typing import Iterator

FORBIDDEN_PROD_TOKENS = ("prod", "production", "live", "master_erp")
VALID_PG_IDENT = re.compile(r"^[a-zA-Z_][a-zA-Z0-9_]{0,62}$")


@dataclass
class PostgresSandboxConfig:
    host: str = "127.0.0.1"
    port: int = 5432
    user: str = "odoo"
    maintenance_db: str = "postgres"
    template_db: str = "odoo20_sandbox_tpl"
    psql_bin: str = "psql"
    dry_run: bool = False
    production_blocklist: tuple[str, ...] = field(default_factory=tuple)


class PostgresSandboxManager:
    """Manages ephemeral PostgreSQL clones for zero-impact SkillOpt-Sleep replay."""

    def __init__(self, config: PostgresSandboxConfig | None = None) -> None:
        self.config = config or PostgresSandboxConfig()
        self.executed_sql: list[str] = []

    def _assert_safe_identifier(self, db_name: str, role: str) -> None:
        if not VALID_PG_IDENT.match(db_name):
            raise ValueError(f"Unsafe PostgreSQL identifier for {role}: {db_name!r}")
        lower = db_name.lower()
        if lower in {b.lower() for b in self.config.production_blocklist}:
            raise PermissionError(f"Blocked operation on protected production database: {db_name!r}")
        if any(tok in lower for tok in FORBIDDEN_PROD_TOKENS):
            raise PermissionError(
                f"Refusing sandbox operation on DB '{db_name}' matching production safety pattern."
            )

    def _run_sql(self, sql: str, database: str | None = None) -> None:
        self.executed_sql.append(sql)
        if self.config.dry_run:
            return
        cmd = [
            self.config.psql_bin,
            "-h",
            self.config.host,
            "-p",
            str(self.config.port),
            "-U",
            self.config.user,
            "-d",
            database or self.config.maintenance_db,
            "-v",
            "ON_ERROR_STOP=1",
            "-c",
            sql,
        ]
        subprocess.run(cmd, check=True, capture_output=True, text=True)

    def build_anonymize_sql(self) -> list[str]:
        """PII scrubbing statements to run once when refreshing the template DB."""
        return [
            "UPDATE res_partner SET email = CONCAT('anon_', id, '@sandbox.local'), phone = NULL, mobile = NULL WHERE email IS NOT NULL;",
            "UPDATE res_partner_bank SET account_number = CONCAT('ES00SANDBOX', LPAD(id::text, 10, '0'));",
            "UPDATE ir_config_parameter SET value = 'sandbox_disabled' WHERE key IN ('ai.endpoint', 'iap.endpoint');",
        ]

    @contextlib.contextmanager
    def ephemeral_db(self, prefix: str = "sf_replay") -> Iterator[str]:
        """Creates an isolated Odoo 20 DB clone from template_db and guarantees cleanup."""
        self._assert_safe_identifier(self.config.template_db, "template_db")
        clone_name = f"{prefix}_{uuid.uuid4().hex[:12]}"
        self._assert_safe_identifier(clone_name, "clone_name")

        create_sql = f'CREATE DATABASE "{clone_name}" TEMPLATE "{self.config.template_db}";'
        drop_sql = f'DROP DATABASE IF EXISTS "{clone_name}" WITH (FORCE);'

        self._run_sql(create_sql)
        try:
            yield clone_name
        finally:
            self._run_sql(drop_sql)
