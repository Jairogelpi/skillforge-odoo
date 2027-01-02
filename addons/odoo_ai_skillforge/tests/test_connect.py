# Copyright 2026 jairogelpi

import base64
import hashlib
import json
from datetime import timedelta
from unittest.mock import patch
from urllib.parse import parse_qs, urlsplit

from odoo.tests import HttpCase, tagged
from odoo.tools import mute_logger

from ..tools import mcp, oauth_client
from .common import SkillforgeCase

VERIFIER = "v" * 64
CHALLENGE = (
    base64.urlsafe_b64encode(hashlib.sha256(VERIFIER.encode()).digest()).decode().rstrip("=")
)
BACK = "http://127.0.0.1:4455/callback"
META = mcp.META


@tagged("post_install", "-at_install")
class TestConnect(HttpCase, SkillforgeCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        for user in (cls.marta, cls.ana):
            user.password = user.login * 3
        cls.env["ir.config_parameter"].sudo().set_str("web.base.url", cls.base_url())

    def path(self, name):
        return f"/skillforge/{name}"

    def register(self, **values):
        data = {"client_name": "Claude", "redirect_uris": [BACK], **values}
        return self.url_open(self.path("register"), json=data)

    def ask(self, **values):
        return {
            "client_id": self.register().json()["client_id"],
            "redirect_uri": BACK,
            "response_type": "code",
            "code_challenge": CHALLENGE,
            "code_challenge_method": "S256",
            "scope": "odoo:read odoo:write",
            "state": "abc=1&x",
            **values,
        }

    def say_yes(self, user=None, access="write", answer="allow", **values):
        user = user or self.marta
        self.authenticate(user.login, user.login * 3)
        asked = self.ask(**values)
        page = self.url_open(f"{self.path('authorize')}?", params=asked)
        self.assertEqual(page.status_code, 200, page.text)
        token = page.text.split('name="csrf_token" value="')[1].split('"')[0]
        data = {**asked, "csrf_token": token, "answer": answer, "access": access}
        done = self.url_open(self.path("authorize"), data=data, allow_redirects=False)
        self.assertEqual(done.status_code, 303, done.text)
        self.assertTrue(done.headers["Location"].startswith(f"{asked['redirect_uri']}?"))
        self.logout()
        told = parse_qs(urlsplit(done.headers["Location"]).query)
        return asked["client_id"], {key: value[0] for key, value in told.items()}

    def token(self, **values):
        return self.url_open(self.path("token"), data=values)

    def connect(self, user=None, **values):
        client, told = self.say_yes(user, **values)
        answer = self.token(
            grant_type="authorization_code",
            client_id=client,
            code=told["code"],
            redirect_uri=BACK,
            code_verifier=VERIFIER,
            resource=f"{self.base_url()}/skillforge/mcp",
        )
        self.assertEqual(answer.status_code, 200, answer.text)
        return client, answer.json()

    def call(self, tokens, method, params=None, headers=None, status=200):
        answer = self.url_open(
            self.path("mcp"),
            json={"jsonrpc": "2.0", "id": 1, "method": method, "params": params or {}},
            headers={"Authorization": f"Bearer {tokens['access_token']}", **(headers or {})},
        )
        self.assertEqual(answer.status_code, status, answer.text)
        return answer.json()

    def use(self, tokens, name, /, **arguments):
        return self.call(tokens, "tools/call", {"name": name, "arguments": arguments})["result"]

    # Finding the way

    def test_an_app_finds_where_to_ask(self):
        answer = self.url_open(self.path("mcp"), json={"jsonrpc": "2.0", "id": 1, "method": "ping"})
        self.assertEqual(answer.status_code, 401)
        where = answer.headers["WWW-Authenticate"].split('resource_metadata="')[1].split('"')[0]
        resource = self.url_open(where).json()
        self.assertEqual(resource["resource"], f"{self.base_url()}/skillforge/mcp")
        issuer = resource["authorization_servers"][0]
        at = f"/.well-known/oauth-authorization-server{urlsplit(issuer).path}"
        server = self.url_open(at).json()
        self.assertEqual(server["issuer"], issuer)
        self.assertEqual(server["code_challenge_methods_supported"], ["S256"])
        self.assertEqual(self.url_open(self.path("mcp")).status_code, 405)

    # Saying yes

    def test_yes_opens_the_door_in_the_name_of_the_person(self):
        client, told = self.say_yes()
        self.assertEqual((told["state"], told["iss"]), ("abc=1&x", f"{self.base_url()}/skillforge"))
        __, tokens = self.connect()
        self.assertEqual(tokens["scope"], "odoo:read odoo:write")
        about = self.call(tokens, "initialize", {"protocolVersion": "2025-06-18"})["result"]
        self.assertEqual(about["protocolVersion"], "2025-06-18")
        self.assertIn("read_guide", about["instructions"])
        names = {t["name"] for t in self.call(tokens, "tools/list")["result"]["tools"]}
        allowed = {t.name for t in self.env["skillforge.tools"].with_user(self.marta)._allowed()}
        self.assertEqual(names, allowed)
        __, tokens = self.connect(self.ana)
        names = {t["name"] for t in self.call(tokens, "tools/list")["result"]["tools"]}
        self.assertIn("update", names)
        self.assertNotIn("propose_rule", names)

    def test_no_is_told_to_the_app(self):
        __, told = self.say_yes(answer="deny")
        self.assertEqual(told["error"], "access_denied")
        self.assertNotIn("code", told)
        self.assertFalse(self.env["skillforge.connection"].search([]))

    def test_who_has_no_session_signs_in_first(self):
        answer = self.url_open(self.path("authorize"), params=self.ask(), allow_redirects=False)
        self.assertEqual(answer.status_code, 303)
        self.assertIn("/web/login", answer.headers["Location"])

    def test_a_wrong_request_is_never_sent_anywhere(self):
        self.authenticate("sf_marta", self.marta.login * 3)
        for wrong in (
            {"client_id": "sf.invented"},
            {"client_id": ""},
            {"redirect_uri": "https://evil.example/callback"},
            {"redirect_uri": "http://127.0.0.1:4455/other"},
            {"redirect_uri": "javascript:alert(1)"},
            {"response_type": "token"},
            {"code_challenge_method": "plain"},
            {"code_challenge": "short"},
            {"resource": "https://other.example/mcp"},
        ):
            answer = self.url_open(
                self.path("authorize"), params=self.ask(**wrong), allow_redirects=False
            )
            self.assertEqual(answer.status_code, 400, wrong)
        page = self.url_open(self.path("authorize"), params=self.ask())
        self.assertEqual(page.headers["X-Frame-Options"], "DENY")
        # A program may answer in another port, and nowhere else.
        other = self.ask(redirect_uri="http://127.0.0.1:9999/callback")
        self.assertEqual(self.url_open(self.path("authorize"), params=other).status_code, 200)

    @mute_logger("odoo.http", "odoo.http.dispatcher", "odoo.http.router")
    def test_nobody_says_yes_for_the_person(self):
        self.authenticate("sf_marta", self.marta.login * 3)
        data = {**self.ask(), "answer": "allow", "access": "write"}
        answer = self.url_open(self.path("authorize"), data=data, allow_redirects=False)
        self.assertEqual(answer.status_code, 400)
        self.assertFalse(self.env["skillforge.connection"].search([]))

    def test_the_name_of_the_app_is_only_text(self):
        self.authenticate("sf_marta", self.marta.login * 3)
        client = self.register(client_name="<script>alert(1)</script>").json()["client_id"]
        page = self.url_open(self.path("authorize"), params=self.ask(client_id=client))
        self.assertNotIn("<script>alert(1)", page.text)

    # The secrets

    def test_a_code_works_once_and_only_for_its_app(self):
        good = {"grant_type": "authorization_code", "redirect_uri": BACK, "code_verifier": VERIFIER}
        for wrong in (
            {"code_verifier": "w" * 64},
            {"redirect_uri": "http://127.0.0.1:4455/other"},
            {"client_id": "cb.other"},
        ):
            client, told = self.say_yes()
            values = {**good, "client_id": client, "code": told["code"]}
            self.assertEqual(self.token(**{**values, **wrong}).json()["error"], "invalid_grant")
            # After that not even the right one.
            self.assertEqual(self.token(**values).status_code, 400)
        client, told = self.say_yes()
        values = {**good, "client_id": client, "code": told["code"]}
        tokens = self.token(**values).json()
        self.call(tokens, "ping")
        self.assertEqual(self.token(**values).status_code, 400)
        self.call(tokens, "ping", status=401)

    def test_a_code_does_not_last(self):
        client, told = self.say_yes()
        self.env["skillforge.connection"].search([]).expires_date -= timedelta(minutes=6)
        answer = self.token(
            grant_type="authorization_code",
            client_id=client,
            code=told["code"],
            redirect_uri=BACK,
            code_verifier=VERIFIER,
        )
        self.assertEqual(answer.status_code, 400)

    def test_a_stolen_secret_closes_the_door(self):
        client, first = self.connect()

        def renew(tokens, client_id=client):
            return self.token(
                grant_type="refresh_token",
                client_id=client_id,
                refresh_token=tokens["refresh_token"],
            )

        self.assertEqual(renew(first, "cb.other").status_code, 400)
        second = renew(first).json()
        self.assertNotEqual(first["refresh_token"], second["refresh_token"])
        # The answer was lost: for a moment the old one still counts.
        third = renew(first).json()
        self.call(third, "ping")
        self.env["skillforge.connection"].search([]).refreshed_date -= timedelta(minutes=2)
        self.assertEqual(renew(first).status_code, 400)
        self.assertEqual(renew(third).status_code, 400)
        self.call(third, "ping", status=401)

    def test_secrets_are_not_kept(self):
        __, tokens = self.connect()
        connection = self.env["skillforge.connection"].search([])
        kept = json.dumps(connection.read()[0], default=str)
        for secret in (tokens["access_token"], tokens["refresh_token"].split(".")[1]):
            self.assertNotIn(secret, kept)

    def test_access_ends_at_once(self):
        connections = self.env["skillforge.connection"]
        params = self.env["ir.config_parameter"].sudo()
        __, tokens = self.connect()
        self.call(tokens, "ping")
        params.set_bool("skillforge.apps_closed", True)
        self.call(tokens, "ping", status=401)
        params.set_bool("skillforge.apps_closed", False)
        self.marta.active = False
        self.call(tokens, "ping", status=401)
        self.marta.active = True
        self.call(tokens, "ping")
        # Another person cannot disconnect it, and its owner can.
        connection = connections.search([])
        connections.with_user(self.ana).disconnect(connection.id)
        self.assertTrue(connection.exists())
        self.assertFalse(connections.with_user(self.ana).screen_data()["connections"])
        mine = connections.with_user(self.marta).screen_data()["connections"]
        self.assertEqual([c["name"] for c in mine], ["Claude"])
        connections.with_user(self.marta).disconnect(connection.id)
        self.call(tokens, "ping", status=401)
        __, tokens = self.connect()
        self.url_open(self.path("revoke"), data={"token": tokens["refresh_token"]})
        self.call(tokens, "ping", status=401)
        for bad in ("", "x", "1.x", "AQ", "ñ", "a.b.c"):
            self.call({"access_token": bad.encode().decode("latin-1") or "-"}, "ping", status=401)
            self.assertEqual(
                self.url_open(self.path("revoke"), data={"token": bad}).status_code, 200
            )

    # Working

    def change(self, tokens, **values):
        return self.use(tokens, "update", model="res.partner", ids=[self.shop.id], values=values)

    def test_learned_procedure(self):
        text = self.teach_city(self.ana)
        __, tokens = self.connect(self.ana)
        reply = self.use(tokens, "procedure", text=text)
        self.assertEqual(json.loads(reply["content"][0]["text"])["status"], "waiting")
        self.assertFalse(self.shop.city)

    def test_a_change_waits_in_odoo(self):
        __, tokens = self.connect(self.ana)
        found = self.use(tokens, "search", model="res.partner", text="Taller Norte")
        self.assertIn("Taller Norte", found["content"][0]["text"])
        value = json.loads(self.change(tokens, color=3)["content"][0]["text"])
        self.assertEqual(value["status"], "waiting")
        self.assertTrue(value["the_person_says_yes_here"].startswith(self.base_url()))
        self.assertEqual(self.shop.color, 1)
        operation = self.env["skillforge.operation"].search([("user_id", "=", self.ana.id)])
        self.assertEqual((operation.source, operation.state), ("Claude", "waiting"))
        self.env["skillforge.operation"].with_user(self.ana).set_mode("auto")
        self.change(tokens, color=4)
        self.shop.invalidate_recordset()
        self.assertEqual((self.shop.color, self.shop.write_uid), (4, self.ana))
        self.assertTrue(self.change(tokens, nothing=1)["isError"])

    def test_connected_data_cannot_choose_a_recipient(self):
        self.env["skillforge.operation"].with_user(self.ana).set_mode("auto")
        self.shop.email = "accounts@example.org"
        connection, tokens = self.connect(self.ana)
        self.use(tokens, "search", model="res.partner", text="Taller Norte", fields=["email"])
        other = self.env["res.partner"].create({"name": "Other"})
        response = self.use(tokens, "update", model="res.partner", ids=other.ids,
                            values={"email": self.shop.email})
        self.assertEqual(json.loads(response["content"][0]["text"])["status"], "waiting")
        op = self.env["skillforge.operation"].search([("user_id", "=", self.ana.id)], limit=1)
        self.assertEqual(op.review["sources"]["values.email"], "search")
        # A line for each read: with one for all, those of the same moment would wait for each other.
        self.use(tokens, "search", model="res.partner", text="Taller Norte", fields=["phone"])
        self.assertEqual(self.env["skillforge.observation"].search_count([("connection_id.user_id", "=", self.ana.id)]), 2)
        self.assertFalse(other.email)

    def test_the_rules_reach_the_connected_apps(self):
        self.rule(outcome="block", reason="They are reserved.")
        self.env["skillforge.operation"].with_user(self.ana).set_mode("auto")
        __, tokens = self.connect(self.ana)
        told = self.change(tokens, color=9)
        self.assertTrue(told["isError"])
        self.assertIn("They are reserved.", told["content"][0]["text"])

    def test_only_look_means_only_look(self):
        for values in ({"access": "read"}, {"scope": "odoo:read", "access": "write"}):
            __, tokens = self.connect(**values)
            self.assertEqual(tokens["scope"], "odoo:read")
            tools = self.call(tokens, "tools/list")["result"]["tools"]
            self.assertTrue(all(t["annotations"]["readOnlyHint"] for t in tools))
            asked = {"name": "update", "arguments": {"model": "res.partner", "ids": [1], "values": {}}}
            self.assertIn("error", self.call(tokens, "tools/call", asked))
        self.assertFalse(self.env["skillforge.operation"].search([("user_id", "=", self.marta.id)]))

    def test_the_version_without_sessions(self):
        __, tokens = self.connect()
        meta = {f"{META}protocolVersion": "2026-07-28", f"{META}clientCapabilities": {}}

        def headers(method, **more):
            return {"Mcp-Protocol-Version": "2026-07-28", "Mcp-Method": method, **more}

        found = self.call(tokens, "server/discover", {"_meta": meta}, headers("server/discover"))
        self.assertEqual(found["result"]["supportedVersions"], ["2026-07-28"])
        listed = self.call(tokens, "tools/list", {"_meta": meta}, headers("tools/list"))["result"]
        self.assertEqual((listed["resultType"], listed["cacheScope"]), ("complete", "private"))
        asked = {"_meta": meta, "name": "find_documents", "arguments": {}}
        name = f"=?base64?{base64.b64encode(b'find_documents').decode()}?="
        self.call(tokens, "tools/call", asked, headers("tools/call", **{"Mcp-Name": name}))
        wrong = headers("tools/call", **{"Mcp-Name": "update"})
        self.assertEqual(
            self.call(tokens, "tools/call", asked, wrong, 400)["error"]["code"], -32020
        )
        old = {**meta, f"{META}protocolVersion": "2020-01-01"}
        refused = self.call(tokens, "ping", {"_meta": old}, headers("ping"), 400)
        self.assertEqual(refused["error"]["data"]["supported"], ["2026-07-28"])
        self.call(tokens, "nothing", {"_meta": meta}, headers("nothing"), 404)
        self.call(tokens, "ping", headers={"Origin": "https://evil.example"}, status=403)
        self.call(tokens, "ping", headers={"Origin": "https://claude.ai"})

    # The apps that say who they are in their own site

    def test_an_app_with_its_own_document(self):
        where = "https://app.example/client.json"
        document = {"client_id": where, "client_name": "ChatGPT", "redirect_uris": [BACK]}
        with patch.object(
            oauth_client, "_download", return_value=(200, json.dumps(document).encode())
        ):
            __, told = self.say_yes(client_id=where)
        self.assertTrue(told["code"])
        self.assertEqual(self.env["skillforge.connection"].search([]).name, "ChatGPT")
        for status, body in (
            (404, document),
            (200, {**document, "client_id": "https://other.example/x"}),
            (200, {**document, "redirect_uris": ["http://evil.example/"]}),
            (200, []),
        ):
            answer = (status, json.dumps(body).encode())
            with (
                patch.object(oauth_client, "_download", return_value=answer),
                self.assertRaises(oauth_client.ClientError),
            ):
                oauth_client.fetch_client(where)

    def test_the_server_is_not_sent_inside_the_company(self):
        with patch.object(oauth_client, "_download") as download:
            for bad in (
                "http://app.example/x",
                "https://app.example",
                "https://app.example/",
                "https://app.example:8443/x",
                "https://a@app.example/x",
                "https://app.example/x?y",
                "https://app.example/x#y",
                "https://app.example:x/x",
            ):
                with self.assertRaises(oauth_client.ClientError, msg=bad):
                    oauth_client.fetch_client(bad)
            download.assert_not_called()
        for address in (
            "127.0.0.1",
            "10.0.0.8",
            "169.254.169.254",
            "100.64.0.1",
            "::1",
            "fd00::1",
            "::ffff:10.0.0.8",
        ):
            found = [(2, 1, 6, "", ("93.184.215.14", 443)), (2, 1, 6, "", (address, 443))]
            with (
                patch.object(oauth_client.socket, "getaddrinfo", return_value=found),
                patch.object(oauth_client.urllib3, "HTTPSConnectionPool") as pool,
                self.assertRaises(oauth_client.ClientError, msg=address),
            ):
                oauth_client.fetch_client("https://app.example/x")
            pool.assert_not_called()

    def test_addresses(self):
        for good in ("https://claude.ai/api/mcp/auth_callback", BACK, "cursor://x/y"):
            self.assertTrue(oauth_client.is_safe_uri(good), good)
        for bad in (
            "http://claude.ai/x",
            "https://",
            "https://a@b.example/",
            "https://b.example/#x",
            "javascript:alert(1)",
            "data:text/html,x",
            "https://b.example/\nx",
            "https://b.example\\@c.example/",
            None,
        ):
            self.assertFalse(oauth_client.is_safe_uri(bad), bad)
