# Copyright 2026 jairogelpi

import base64
import hashlib
import secrets
from datetime import timedelta
from urllib.parse import urlsplit

from odoo import api, fields, models
from odoo.exceptions import AccessError
from odoo.tools import consteq
from odoo.tools.misc import hash_sign, verify_hash_signed

from ..tools import fence, oauth_client

SCOPES = {"read": "odoo:read", "write": "odoo:write"}
CODE_LIFE = timedelta(minutes=5)
ACCESS_HOURS = 1
REFRESH_LIFE = timedelta(days=90)
# An app that did not hear the answer may ask again for a moment with the same secret.
SECOND_CHANCE = timedelta(minutes=1)
PARAM_CLOSED = "skillforge.apps_closed"


def hash_of(secret):
    return hashlib.sha256(secret.encode()).hexdigest()


def scope_text(scope):
    return f"{SCOPES['read']} {SCOPES['write']}" if scope == "write" else SCOPES["read"]


class SkillforgeConnection(models.Model):
    """An app, like Claude or ChatGPT, that works here in the name of a person.

    Only hashes of its secrets are kept. Nobody reads this model: each person sees the apps they
    have connected through `screen_data`.
    """

    _name = "skillforge.connection"
    _description = "SkillForge: Connected app"
    _order = "id desc"

    name = fields.Char(required=True)
    user_id = fields.Many2one("res.users", required=True, index=True, ondelete="cascade")
    company_id = fields.Many2one("res.company", required=True, ondelete="cascade")
    client = fields.Char(required=True)
    host = fields.Char(required=True)
    scope = fields.Selection([("read", "Only look"), ("write", "Look and change")], required=True)
    redirect_uri = fields.Char(required=True)
    code_hash = fields.Char(required=True)
    code_challenge = fields.Char(required=True)
    refresh_hash = fields.Char()
    previous_refresh_hash = fields.Char()
    refreshed_date = fields.Datetime()
    used_date = fields.Datetime()
    expires_date = fields.Datetime(required=True, index=True)

    # The apps

    @api.model
    def _is_closed(self):
        return self.env["ir.config_parameter"].sudo().get_bool(PARAM_CLOSED)

    @api.model
    def _register_client(self, data):
        """An app that introduces itself. What it says is signed and given back: nothing is kept."""
        name, uris = oauth_client.read_document(data)
        signed = hash_sign(self.sudo().env, "skillforge-client", [name, list(uris)])
        return oauth_client.Client(f"sf.{signed}", name, uris)

    @api.model
    def _find_client(self, client_id):
        if client_id.startswith("https://"):
            return oauth_client.fetch_client(client_id)
        said = self._read_signed("skillforge-client", client_id.removeprefix("sf."))
        if not client_id.startswith("sf.") or not said:
            raise oauth_client.ClientError("invalid_client", "The app is not known")
        return oauth_client.Client(client_id, said[0], tuple(said[1]))

    @api.model
    def _read_signed(self, scope, text):
        try:
            return verify_hash_signed(self.sudo().env, scope, text)
        except ValueError:
            return None

    # What the person gives

    @api.model
    def _allow(self, client, redirect_uri, challenge, scope, company):
        """The person said yes: a code that is good for one time and five minutes."""
        if company not in self.env.user.company_ids:
            raise AccessError(self.env._("You do not work in this company."))
        secret = secrets.token_urlsafe(32)
        parts = urlsplit(redirect_uri)
        host = parts.netloc or parts.scheme
        connection = self.sudo().create(
            {
                "name": client.name or host,
                "user_id": self.env.uid,
                "company_id": company.id,
                "client": client.id,
                "host": host,
                "scope": scope,
                "redirect_uri": redirect_uri,
                "code_hash": hash_of(secret),
                "code_challenge": challenge,
                "expires_date": fields.Datetime.now() + CODE_LIFE,
            }
        )
        return f"{connection.id}.{secret}"

    @api.model
    def _open(self, text):
        """The connection that a secret belongs to, locked, and the secret."""
        number, __, secret = (text or "").partition(".")
        if not (number.isascii() and number.isdigit() and len(number) < 10 and secret):
            return self.sudo().browse(), ""
        connection = self.sudo().browse(int(number)).exists()
        connection.lock_for_update()
        return connection, secret

    def _issue(self, values):
        secret = secrets.token_urlsafe(32)
        self.write(
            {
                "refresh_hash": hash_of(secret),
                "expires_date": fields.Datetime.now() + REFRESH_LIFE,
                **values,
            }
        )
        access = hash_sign(
            self.env,
            "skillforge-access",
            [self.id, self.code_hash[:16]],
            expiration_hours=ACCESS_HOURS,
        )
        return {
            "access_token": access,
            "token_type": "Bearer",
            "expires_in": ACCESS_HOURS * 3600,
            "refresh_token": f"{self.id}.{secret}",
            "scope": scope_text(self.scope),
        }

    # The two below answer nothing when something is wrong. They never raise: what they delete
    # has to stay deleted.

    @api.model
    def _use_code(self, code, client_id, redirect_uri, verifier):
        """Change the code for the secrets. A code that comes twice closes what it opened."""
        connection, secret = self._open(code)
        if not connection or not consteq(connection.code_hash, hash_of(secret)):
            return None
        digest = hashlib.sha256(verifier.encode()).digest()
        challenge = base64.urlsafe_b64encode(digest).decode().rstrip("=")
        right = (
            not connection.refresh_hash
            and connection.expires_date > fields.Datetime.now()
            and connection.client == client_id
            and connection.redirect_uri == redirect_uri
            and consteq(connection.code_challenge, challenge)
        )
        if not right:
            connection.unlink()
            return None
        return connection._issue({"refreshed_date": fields.Datetime.now()})

    @api.model
    def _refresh(self, token, client_id):
        """New secrets for the old one. An old one that comes back later was stolen."""
        connection, secret = self._open(token)
        now = fields.Datetime.now()
        if (
            not connection.refresh_hash
            or connection.expires_date <= now
            or connection.client != client_id
        ):
            return None
        mark = hash_of(secret)
        if consteq(connection.refresh_hash, mark):
            return connection._issue({"previous_refresh_hash": mark, "refreshed_date": now})
        if not consteq(connection.previous_refresh_hash or "", mark):
            return None
        if now - connection.refreshed_date > SECOND_CHANCE:
            connection.unlink()
            return None
        return connection._issue({})

    @api.model
    def _revoke(self, token):
        """The app itself says goodbye, with either of its secrets."""
        connection = self._of_access(token)
        if not connection:
            connection, secret = self._open(token)
            if not consteq(connection.refresh_hash or "", hash_of(secret)):
                return
        connection.unlink()

    @api.model
    def _of_access(self, token):
        said = self._read_signed("skillforge-access", token)
        connection = self.sudo().browse(said[0] if said else []).exists()
        if not connection.refresh_hash or not consteq(connection.code_hash[:16], said[1]):
            return self.sudo().browse()
        return connection

    @api.model
    def _who_is(self, token):
        """Read each time: disconnecting it, or losing access, works at once."""
        connection = self._of_access(token)
        user = connection.user_id
        if (
            not connection
            or self._is_closed()
            or not user.active
            or not user._is_internal()
            or connection.company_id not in user.company_ids
        ):
            return self.sudo().browse()
        now = fields.Datetime.now()
        if (
            not connection.used_date or now - connection.used_date > timedelta(minutes=10)
        ) and connection.try_lock_for_update():
            connection.used_date = now
        return connection

    # What the person sees

    def _of_me(self):
        return self.sudo().search(
            [
                ("user_id", "=", self.env.uid),
                ("refresh_hash", "!=", False),
                ("expires_date", ">", fields.Datetime.now()),
            ]
        )

    @api.model
    def _mine_count(self):
        return len(self._of_me())

    @api.model
    def _address(self):
        """Where the apps have to go, and whether they can get there from the internet."""
        return f"{self.env['ir.config_parameter'].sudo().get_str('web.base.url')}/skillforge/mcp"

    @api.model
    def screen_data(self):
        user = self.env.user
        scopes = dict(self._fields["scope"]._description_selection(self.env))
        return {
            "closed": self._is_closed(),
            "address": self._address(),
            "native": self.env["skillforge.ai"]._is_native(),
            "admin": user.has_group("base.group_system"),
            "mode": self.env["skillforge.operation"]._mode(),
            "several": len(user.company_ids) > 1,
            "connections": [
                {
                    "id": connection.id,
                    "name": connection.name,
                    "host": connection.host,
                    "company": connection.company_id.name,
                    "scope": scopes[connection.scope],
                    "since": fields.Datetime.to_string(connection.create_date),
                    "used": fields.Datetime.to_string(connection.used_date),
                }
                for connection in self._of_me()
            ],
        }

    @api.model
    def disconnect(self, connection_id):
        self._of_me().filtered(lambda c: c.id == connection_id).unlink()
        return self.screen_data()

    @api.autovacuum
    def _gc_connections(self):
        self.sudo().search([("expires_date", "<", fields.Datetime.now())]).unlink()


class SkillforgeObservation(models.Model):
    """Where the data that an app has read came from: a line for each read.

    An app reads several things at the same time. With all in the line of the app, each one
    would have to wait for the others and try again. Nobody reads this model.
    """

    _name = "skillforge.observation"
    _description = "SkillForge: What an app has read"
    _order = "id desc"

    connection_id = fields.Many2one("skillforge.connection", required=True, index=True, ondelete="cascade")
    seen = fields.Json(required=True)

    @api.model
    def _observe(self, connection, result, tool):
        if seen := fence.observe({}, result, tool):
            self.sudo().create({"connection_id": connection.id, "seen": seen})

    @api.model
    def _of(self, connection):
        """The tool that gave each value the last time."""
        known = {}
        for line in self.sudo().search([("connection_id", "=", connection.id)], limit=30):
            known = {**line.seen, **known}
        return known

    @api.autovacuum
    def _gc_lines(self):
        self.sudo().search([("create_date", "<", fields.Datetime.now() - timedelta(days=1))]).unlink()
