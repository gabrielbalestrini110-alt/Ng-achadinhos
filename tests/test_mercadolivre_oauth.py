"""Testes automatizados para o servidor OAuth do Mercado Livre e persistência segura."""

from __future__ import annotations

import json
import logging
import os
import sys
import tempfile
import threading
import unittest
from pathlib import Path
from unittest.mock import patch
from urllib.error import HTTPError
from urllib.parse import parse_qs, urlparse
from urllib.request import OpenerDirector, HTTPRedirectHandler, Request, build_opener, urlopen

SRC_DIR = Path(__file__).resolve().parents[1] / "src"
if str(SRC_DIR) not in sys.path:
    sys.path.insert(0, str(SRC_DIR))

from achadinhos.config import load_settings
from achadinhos.oauth_server import OAuthCallbackServer
from achadinhos.oauth_store import SQLiteOAuthTokenStore
from achadinhos.providers.mercadolivre_oauth import (
    MELI_AUTHORIZATION_URL,
    MELI_TOKEN_URL,
    MercadoLivreOAuthClient,
    OAuthStateError,
    OAuthStateStore,
)


class _NoRedirectHandler(HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


class OAuthStateAndPKCETests(unittest.TestCase):
    def test_state_is_single_use_and_expires(self) -> None:
        now = [1000.0]
        store = OAuthStateStore(ttl_seconds=60, clock=lambda: now[0])

        entry = store.create_state(use_pkce=True)
        self.assertIsNotNone(entry.code_verifier)
        self.assertIsNotNone(entry.code_challenge)

        consumed = store.consume_state(entry.state)
        self.assertEqual(consumed.state, entry.state)

        with self.assertRaises(OAuthStateError):
            store.consume_state(entry.state)

        expired_entry = store.create_state(use_pkce=False)
        now[0] += 61.0
        with self.assertRaises(OAuthStateError):
            store.consume_state(expired_entry.state)


class OAuthClientAndPersistenceTests(unittest.TestCase):
    def test_token_exchange_uses_form_urlencoded_pkce_and_persists_in_sqlite(self) -> None:
        captured: dict[str, object] = {}

        def fake_transport(url: str, body: bytes, headers: dict[str, str], timeout: float):
            captured["url"] = url
            captured["body"] = body.decode("utf-8")
            captured["headers"] = headers
            return (
                200,
                json.dumps(
                    {
                        "access_token": "APP_USR-secret-access-token",
                        "token_type": "Bearer",
                        "expires_in": 21600,
                        "scope": "read offline_access",
                        "user_id": 987654,
                        "refresh_token": "TG-secret-refresh-token",
                    }
                ),
            )

        with tempfile.TemporaryDirectory() as tmp_dir:
            db_path = Path(tmp_dir) / "oauth.db"
            token_store = SQLiteOAuthTokenStore(db_path)
            client = MercadoLivreOAuthClient(
                client_id="123456789",
                client_secret="segredo_super_confidencial",
                redirect_uri="https://ng-achadinhos.onrender.com/oauth/mercadolivre/callback",
                token_store=token_store,
                use_pkce=True,
                transport=fake_transport,
            )

            state_store = OAuthStateStore(ttl_seconds=300)
            entry = state_store.create_state(use_pkce=True)
            auth_url = client.build_authorization_url(
                state=entry.state,
                code_challenge=entry.code_challenge,
            )
            self.assertTrue(auth_url.startswith(MELI_AUTHORIZATION_URL))
            auth_qs = parse_qs(urlparse(auth_url).query)
            self.assertEqual(auth_qs["code_challenge_method"], ["S256"])

            record = client.exchange_code_for_token(
                code="TG-auth-code-123",
                code_verifier=entry.code_verifier,
            )

            self.assertEqual(captured["url"], MELI_TOKEN_URL)
            headers = captured["headers"]
            assert isinstance(headers, dict)
            self.assertEqual(headers["Content-Type"], "application/x-www-form-urlencoded")

            sent_form = parse_qs(str(captured["body"]))
            self.assertEqual(sent_form["grant_type"], ["authorization_code"])
            self.assertEqual(sent_form["client_id"], ["123456789"])
            self.assertEqual(sent_form["client_secret"], ["segredo_super_confidencial"])
            self.assertEqual(sent_form["code"], ["TG-auth-code-123"])
            self.assertEqual(sent_form["code_verifier"], [entry.code_verifier])

            self.assertNotIn("APP_USR-secret-access-token", repr(record))
            self.assertNotIn("TG-secret-refresh-token", repr(record))

            # Garante persistência em disco abrindo nova instância do store
            reopened = SQLiteOAuthTokenStore(db_path)
            loaded = reopened.get_token("mercadolivre")
            self.assertIsNotNone(loaded)
            assert loaded is not None
            self.assertEqual(loaded.access_token, "APP_USR-secret-access-token")
            self.assertEqual(loaded.refresh_token, "TG-secret-refresh-token")
            self.assertEqual(loaded.user_id, "987654")


class OAuthServerTests(unittest.TestCase):
    def test_render_config_binds_0_0_0_0_and_port_without_telegram(self) -> None:
        with patch.dict(
            os.environ,
            {
                "RENDER": "true",
                "PORT": "10000",
                "MELI_CLIENT_ID": "999",
                "MELI_CLIENT_SECRET": "segredo_meli",
                "MELI_REDIRECT_URI": "https://app.onrender.com/oauth/mercadolivre/callback",
            },
            clear=True,
        ):
            settings = load_settings(
                env_file=Path("arquivo_inexistente.env"),
                require_telegram=False,
            )
            self.assertEqual(settings.oauth_host, "0.0.0.0")
            self.assertEqual(settings.oauth_port, 10000)
            self.assertNotIn("segredo_meli", repr(settings))

    def test_oauth_server_isolates_admin_routes_and_protects_secrets(self) -> None:
        with tempfile.TemporaryDirectory() as tmp_dir:
            db_path = Path(tmp_dir) / "server_oauth.db"
            token_store = SQLiteOAuthTokenStore(db_path)

            def fake_transport(url: str, body: bytes, headers: dict[str, str], timeout: float):
                return (
                    200,
                    json.dumps(
                        {
                            "access_token": "APP_USR-never-expose-me",
                            "refresh_token": "TG-never-expose-refresh",
                            "expires_in": 21600,
                            "user_id": 112233,
                        }
                    ),
                )

            client = MercadoLivreOAuthClient(
                client_id="client_123",
                client_secret="secret_never_expose",
                redirect_uri="http://127.0.0.1/oauth/mercadolivre/callback",
                token_store=token_store,
                use_pkce=True,
                transport=fake_transport,
            )
            state_store = OAuthStateStore(ttl_seconds=300)
            oauth_srv = OAuthCallbackServer(
                host="127.0.0.1",
                port=0,
                oauth_client=client,
                state_store=state_store,
            )
            httpd = oauth_srv.create_http_server()
            port = httpd.server_address[1]
            thread = threading.Thread(target=httpd.serve_forever, daemon=True)
            thread.start()

            try:
                base_url = f"http://127.0.0.1:{port}"

                # 1. /health responde 200
                with urlopen(f"{base_url}/health", timeout=5) as resp:
                    self.assertEqual(resp.status, 200)
                    self.assertEqual(json.loads(resp.read().decode("utf-8")), {"status": "ok"})

                # 2. Rotas do painel administrativo retornam 404
                for admin_path in ("/", "/api/dashboard", "/api/monitor/start"):
                    with self.assertRaises(HTTPError) as ctx:
                        urlopen(f"{base_url}{admin_path}", timeout=5)
                    self.assertEqual(ctx.exception.code, 404)

                # 3. /oauth/mercadolivre/start redireciona para URL oficial com state e PKCE
                opener: OpenerDirector = build_opener(_NoRedirectHandler())
                try:
                    opener.open(f"{base_url}/oauth/mercadolivre/start", timeout=5)
                    self.fail("Era esperado redirecionamento 302.")
                except HTTPError as redir:
                    self.assertEqual(redir.code, 302)
                    location = redir.headers["Location"]
                    self.assertTrue(location.startswith(MELI_AUTHORIZATION_URL))
                    state_value = parse_qs(urlparse(location).query)["state"][0]

                # 4. Callback válido troca código, salva token e não expõe segredos no HTML nem nos logs
                with self.assertLogs("achadinhos", level=logging.INFO) as captured_logs:
                    callback_url = (
                        f"{base_url}/oauth/mercadolivre/callback"
                        f"?code=TG-secret-code-xyz&state={state_value}"
                    )
                    with urlopen(callback_url, timeout=5) as resp:
                        self.assertEqual(resp.status, 200)
                        html = resp.read().decode("utf-8")

                self.assertIn("Autorização concluída", html)
                for secret in (
                    "APP_USR-never-expose-me",
                    "TG-never-expose-refresh",
                    "secret_never_expose",
                    "TG-secret-code-xyz",
                ):
                    self.assertNotIn(secret, html)
                    self.assertNotIn(secret, "\n".join(captured_logs.output))

                # 5. Reuso do mesmo state é rejeitado com 400
                with self.assertRaises(HTTPError) as ctx:
                    urlopen(
                        f"{base_url}/oauth/mercadolivre/callback?code=TG-2&state={state_value}",
                        timeout=5,
                    )
                self.assertEqual(ctx.exception.code, 400)
            finally:
                httpd.shutdown()
                httpd.server_close()
                thread.join(timeout=3)


if __name__ == "__main__":
    unittest.main()
