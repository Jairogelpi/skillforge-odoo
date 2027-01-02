# Copyright 2026 jairogelpi

"""The door for the AI that each person already uses: Claude, ChatGPT and others."""

import json
import re
import time
from urllib.parse import parse_qsl, urlencode, urlsplit

from odoo import SUPERUSER_ID, http
from odoo.http import request

from ..models.skillforge_connection import SCOPES, scope_text
from ..models.skillforge_tools import INSTRUCTIONS
from ..tools import fence, mcp, oauth_client

MAX_MESSAGE = 1_000_000
MAX_FORM = 20_000
# Pages that may call from a browser. Programs and servers do not send where they come from.
FRIENDS = {"https://claude.ai", "https://claude.com", "https://chatgpt.com"}
NO_STORE = {"Cache-Control": "no-store"}
OPEN = {"Cache-Control": "public, max-age=300", "Access-Control-Allow-Origin": "*"}
ASKED = (
    "client_id",
    "redirect_uri",
    "response_type",
    "code_challenge",
    "code_challenge_method",
    "scope",
    "state",
    "resource",
)

HERE = f"""{INSTRUCTIONS}
The person chooses in SkillForge how changes are made. By default each one waits until they have \
seen it and said yes there: the tool answers with the status "waiting" and a link. Then nothing \
has changed yet: ask for all the changes that go together, give the person the link once, and \
look at list_operations before saying that something is done or building on it.
If they chose the automatic mode, tell them exactly what you changed; undo_operation takes it \
back. Do not make changes that they did not ask for.
Answer in the language of the person, without technical names."""

LOOK_ONLY = """
The person let this connection only look, so the tools that change things are not here. If they \
ask for a change, tell them to connect again and choose "Look and change"."""


def base_url():
    """The address of this Odoo as the one who calls sees it."""
    called = request.httprequest.host_url.rstrip("/")
    known = request.env["ir.config_parameter"].sudo().get_str("web.base.url").rstrip("/")
    # Behind a proxy, the one that was set up knows whether it is https.
    return known if urlsplit(known).netloc == urlsplit(called).netloc else called


def mcp_url():
    return f"{base_url()}/skillforge/mcp"


def say_json(data, status=200, headers=NO_STORE):
    return request.make_json_response(data, headers=list(headers.items()), status=status)


def as_root():
    request.update_env(user=SUPERUSER_ID)
    return request.env["skillforge.connection"]


class Connect(http.Controller):
    # Where everything is

    @http.route(
        "/.well-known/oauth-protected-resource/skillforge/mcp",
        type="http",
        auth="none",
        methods=["GET"],
        save_session=False,
    )
    def resource_metadata(self):
        as_root()
        return say_json(
            {
                "resource": mcp_url(),
                "authorization_servers": [f"{base_url()}/skillforge"],
                "scopes_supported": list(SCOPES.values()),
                "bearer_methods_supported": ["header"],
                "resource_name": "SkillForge",
            },
            headers=OPEN,
        )

    @http.route(
        "/.well-known/oauth-authorization-server/skillforge",
        type="http",
        auth="none",
        methods=["GET"],
        save_session=False,
    )
    def server_metadata(self):
        as_root()
        issuer = f"{base_url()}/skillforge"
        return say_json(
            {
                "issuer": issuer,
                "authorization_endpoint": f"{issuer}/authorize",
                "token_endpoint": f"{issuer}/token",
                "registration_endpoint": f"{issuer}/register",
                "revocation_endpoint": f"{issuer}/revoke",
                "response_types_supported": ["code"],
                "response_modes_supported": ["query"],
                "grant_types_supported": ["authorization_code", "refresh_token"],
                "code_challenge_methods_supported": ["S256"],
                "token_endpoint_auth_methods_supported": ["none"],
                "revocation_endpoint_auth_methods_supported": ["none"],
                "scopes_supported": [*SCOPES.values(), "offline_access"],
                "client_id_metadata_document_supported": True,
                "authorization_response_iss_parameter_supported": True,
            },
            headers=OPEN,
        )

    # The person says yes or no

    def _read_asked(self, params):
        """What an app asks for, or what is wrong with it.

        When something is wrong the person sees it here and is never sent anywhere: an address
        that has not been checked could be of anybody.
        """
        asked = {key: params.get(key) or "" for key in ASKED}
        if request.env["skillforge.connection"]._is_closed():
            return {"problem": "closed"}
        try:
            client = request.env["skillforge.connection"]._find_client(asked["client_id"])
        except oauth_client.ClientError:
            return {"problem": "client"}
        uri = asked["redirect_uri"]
        if not uri and len(client.redirect_uris) == 1:
            uri = client.redirect_uris[0]
        if not client.allows(uri):
            return {"problem": "redirect"}
        if (
            asked["response_type"] != "code"
            or asked["code_challenge_method"] != "S256"
            or not re.fullmatch(r"[A-Za-z0-9_-]{43}", asked["code_challenge"])
            or asked["resource"].rstrip("/") not in ("", mcp_url())
        ):
            return {"problem": "request"}
        scopes = asked["scope"].split()
        parts = urlsplit(uri)
        return {
            "client": client,
            "uri": uri,
            "host": parts.netloc or parts.scheme,
            "local": oauth_client.is_local(uri),
            # An app that asks for nothing in particular wants to be able to work.
            "writes": SCOPES["read"] not in scopes or SCOPES["write"] in scopes,
            "asked": asked,
            "title": request.env._(
                "Connect %s to SkillForge?", client.name or parts.netloc or parts.scheme
            ),
        }

    def _page(self, values):
        response = request.render(
            "odoo_ai_skillforge.connect_page",
            {"user": request.env.user, "problem": False, **values},
            status=400 if values.get("problem") else 200,
        )
        response.headers["X-Frame-Options"] = "DENY"
        response.headers["Content-Security-Policy"] = "frame-ancestors 'none'"
        response.headers["Referrer-Policy"] = "no-referrer"
        response.headers["Cache-Control"] = "no-store"
        return response

    @http.route("/skillforge/authorize", type="http", auth="user", methods=["GET"])
    def ask(self, **params):
        if not request.env.user._is_internal():
            return self._page({"problem": "person"})
        return self._page(self._read_asked(params))

    @http.route("/skillforge/authorize", type="http", auth="user", methods=["POST"])
    def answer(self, **params):
        if not request.env.user._is_internal():
            return self._page({"problem": "person"})
        asked = self._read_asked(params)
        if asked.get("problem"):
            return self._page(asked)
        back = {"iss": f"{base_url()}/skillforge"}
        if asked["asked"]["state"]:
            back["state"] = asked["asked"]["state"]
        if params.get("answer") != "allow":
            return self._send_back(asked["uri"], {"error": "access_denied", **back})
        company = request.env.user.company_ids.filtered(
            lambda c: str(c.id) == params.get("company_id")
        )
        code = request.env["skillforge.connection"]._allow(
            asked["client"],
            asked["uri"],
            asked["asked"]["code_challenge"],
            "write" if asked["writes"] and params.get("access") == "write" else "read",
            company or request.env.user.company_id,
        )
        return self._send_back(asked["uri"], {"code": code, **back})

    def _send_back(self, uri, values):
        parts = urlsplit(uri)
        query = urlencode([*parse_qsl(parts.query, keep_blank_values=True), *values.items()])
        response = request.redirect(parts._replace(query=query).geturl(), local=False)
        response.headers["Cache-Control"] = "no-store"
        response.headers["Referrer-Policy"] = "no-referrer"
        return response

    # What the app does by itself

    def _refuse(self, error, description, status=400):
        return say_json({"error": error, "error_description": description}, status)

    def _is_too_big(self, limit):
        return (request.httprequest.content_length or 0) > limit

    @http.route(
        "/skillforge/register",
        type="http",
        auth="none",
        methods=["POST"],
        csrf=False,
        save_session=False,
    )
    def register(self, **__):
        """An app introduces itself (RFC 7591). It gets no access by doing so."""
        connections = as_root()
        if self._is_too_big(MAX_FORM):
            return self._refuse("invalid_client_metadata", "The message is too big", 413)
        try:
            client = connections._register_client(request.get_json_data())
        except oauth_client.ClientError as err:
            return self._refuse(err.code, str(err))
        except ValueError:
            return self._refuse("invalid_client_metadata", "That is not JSON")
        return say_json(
            {
                "client_id": client.id,
                "client_id_issued_at": int(time.time()),
                **({"client_name": client.name} if client.name else {}),
                "redirect_uris": client.redirect_uris,
                "grant_types": ["authorization_code", "refresh_token"],
                "response_types": ["code"],
                "token_endpoint_auth_method": "none",
            },
            201,
        )

    @http.route(
        "/skillforge/token",
        type="http",
        auth="none",
        methods=["POST"],
        readonly=False,
        csrf=False,
        save_session=False,
    )
    def token(self, **__):
        """Change a code, or an old secret, for new ones. Form fields, as RFC 6749 says."""
        connections = as_root()
        if self._is_too_big(MAX_FORM):
            return self._refuse("invalid_request", "The message is too big", 413)
        # Only from the body: an address is written down in too many places.
        form = request.httprequest.form
        client_id = form.get("client_id", "")
        if not client_id:
            return self._refuse("invalid_client", "client_id is required", 401)
        if form.get("resource", "").rstrip("/") not in ("", mcp_url()):
            return self._refuse("invalid_target", "Unknown resource")
        if form.get("grant_type") == "authorization_code":
            tokens = connections._use_code(
                form.get("code", ""),
                client_id,
                form.get("redirect_uri", ""),
                form.get("code_verifier", ""),
            )
        elif form.get("grant_type") == "refresh_token":
            tokens = connections._refresh(form.get("refresh_token", ""), client_id)
        else:
            text = "Use authorization_code or refresh_token"
            return self._refuse("unsupported_grant_type", text)
        if not tokens:
            return self._refuse("invalid_grant", "It is not right, or it was already used")
        return say_json(tokens)

    @http.route(
        "/skillforge/revoke",
        type="http",
        auth="none",
        methods=["POST"],
        readonly=False,
        csrf=False,
        save_session=False,
    )
    def revoke(self, **__):
        """An app gives its access back (RFC 7009). It never says whether it existed."""
        connections = as_root()
        if not self._is_too_big(MAX_FORM):
            connections._revoke(request.httprequest.form.get("token", ""))
        return request.make_response("", headers=list(NO_STORE.items()))

    @http.route(
        "/skillforge/mcp",
        type="http",
        auth="none",
        methods=["POST"],
        readonly=False,
        csrf=False,
        save_session=False,
    )
    def work(self, **__):
        """What Claude, ChatGPT and any other connected AI ask for."""

        def refuse(status, message, headers=()):
            body = {"jsonrpc": "2.0", "id": None, "error": {"code": -32000, "message": message}}
            return say_json(body, status, {**NO_STORE, **dict(headers)})

        connections = as_root()
        base = base_url()
        origin = request.httprequest.headers.get("Origin")
        if origin and origin != base and origin not in FRIENDS:
            return refuse(403, "This page cannot call here")
        token = re.fullmatch(
            r"Bearer\s+(\S+)", request.httprequest.headers.get("Authorization", ""), re.IGNORECASE
        )
        connection = connections._who_is(token[1]) if token else connections
        if not connection:
            wrong = 'error="invalid_token", ' if token else ""
            where = f"{base}/.well-known/oauth-protected-resource/skillforge/mcp"
            asks = f'Bearer {wrong}resource_metadata="{where}", scope="{scope_text("write")}"'
            return refuse(401, "Connect first", {"WWW-Authenticate": asks})
        if self._is_too_big(MAX_MESSAGE):
            return refuse(413, "The message is too big")
        try:
            message = json.loads(request.httprequest.get_data())
        except ValueError:
            return say_json(mcp.problem(400, None, -32700, "That is not JSON")[1], 400)

        # From here on it is the person, with what they can do and in their language.
        app, only_look = connection.name, connection.scope == "read"
        user = connection.user_id
        request.update_env(
            user=user.id,
            context={
                "lang": user.lang,
                "tz": user.tz,
                "allowed_company_ids": connection.company_id.ids,
            },
            su=False,
        )
        tools = request.env["skillforge.tools"]

        def use(name, arguments):
            tool = tools._find(name)
            evidence = False
            if tool and not tool.reads and fence.sensitive(name, arguments):
                evidence = {"observations": request.env["skillforge.observation"]._of(connection)}
            outcome, operation = tools._call(
                name, arguments, only_look=only_look, source=app, from_data=evidence
            )
            if outcome["ok"] and tool and tool.reads and not only_look:
                request.env["skillforge.observation"]._observe(connection, outcome["result"], name)
            if operation.sudo().state == "waiting":
                outcome["result"]["the_person_says_yes_here"] = f"{base}/odoo/skillforge"
            if outcome["ok"]:
                outcome["text"] = tools._hand_over(outcome["result"], app)
            return outcome

        status, body = mcp.answer(
            message,
            request.httprequest.headers,
            instructions=HERE
            + (LOOK_ONLY if only_look else "")
            + request.env["skillforge.guide"]._tell_ai(),
            tools=[
                {
                    "name": tool.name,
                    "title": request.env._(tool.title),
                    "description": tool.description,
                    "input": tool.input,
                    "reads": bool(tool.reads),
                    "destructive": bool(tool.destructive),
                }
                for tool in tools._allowed(only_look=only_look)
            ],
            use=use,
        )
        if body is None:
            return request.make_response("", headers=list(NO_STORE.items()), status=status)
        return say_json(body, status)
