"""Servidor HTTP dedicado exclusivamente ao fluxo OAuth do Mercado Livre."""

from __future__ import annotations

import json
import logging
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from typing import Any
from urllib.parse import parse_qs, urlparse

from achadinhos.providers.mercadolivre_oauth import (
    MercadoLivreOAuthClient,
    OAuthConfigError,
    OAuthStateError,
    OAuthStateStore,
    OAuthTokenExchangeError,
)

logger = logging.getLogger(__name__)


def _render_status_page(title: str, message: str) -> str:
    return f"""<!DOCTYPE html>
<html lang="pt-BR">
<head>
  <meta charset="utf-8" />
  <meta name="viewport" content="width=device-width, initial-scale=1" />
  <title>{title}</title>
  <style>
    body {{
      font-family: "Segoe UI", system-ui, -apple-system, sans-serif;
      background: #f6f4ef;
      color: #1f2933;
      display: flex;
      justify-content: center;
      align-items: center;
      min-height: 100vh;
      margin: 0;
      padding: 20px;
    }}
    .box {{
      background: #ffffff;
      border: 1px solid #d9e2ec;
      border-radius: 10px;
      padding: 28px;
      max-width: 480px;
      width: 100%;
      box-shadow: 0 2px 6px rgba(0, 0, 0, 0.05);
    }}
    h1 {{ margin-top: 0; font-size: 1.3rem; color: #245c4f; }}
    p {{ margin-bottom: 0; line-height: 1.5; }}
  </style>
</head>
<body>
  <main class="box">
    <h1>{title}</h1>
    <p>{message}</p>
  </main>
</body>
</html>
"""


class OAuthCallbackServer:
    """Servidor isolado para /health e OAuth do Mercado Livre (sem rotas administrativas)."""

    def __init__(
        self,
        host: str,
        port: int,
        oauth_client: MercadoLivreOAuthClient,
        state_store: OAuthStateStore,
    ) -> None:
        self._host = host
        self._port = port
        self._oauth_client = oauth_client
        self._state_store = state_store

    def create_http_server(self) -> ThreadingHTTPServer:
        """Cria o ThreadingHTTPServer pronto para atender apenas rotas OAuth e /health."""
        oauth_server = self

        class Handler(BaseHTTPRequestHandler):
            def log_message(self, format: str, *args: Any) -> None:
                # Nunca registra query strings para evitar vazamento de code/state em logs.
                path_only = urlparse(self.path).path
                logger.info("OAuth HTTP %s %s", self.command, path_only)

            def _send_json(self, status: HTTPStatus, payload: dict[str, Any]) -> None:
                body = json.dumps(payload, ensure_ascii=False).encode("utf-8")
                self.send_response(status)
                self.send_header("Content-Type", "application/json; charset=utf-8")
                self.send_header("Cache-Control", "no-store")
                self.send_header("Content-Length", str(len(body)))
                self.end_headers()
                self.wfile.write(body)

            def _send_html(self, status: HTTPStatus, html_body: str) -> None:
                body = html_body.encode("utf-8")
                self.send_response(status)
                self.send_header("Content-Type", "text/html; charset=utf-8")
                self.send_header("Cache-Control", "no-store")
                self.send_header("Content-Length", str(len(body)))
                self.end_headers()
                self.wfile.write(body)

            def do_GET(self) -> None:
                parsed = urlparse(self.path)

                if parsed.path == "/health":
                    self._send_json(HTTPStatus.OK, {"status": "ok"})
                    return

                if parsed.path == "/oauth/mercadolivre/start":
                    try:
                        entry = oauth_server._state_store.create_state(
                            use_pkce=oauth_server._oauth_client.use_pkce
                        )
                        auth_url = oauth_server._oauth_client.build_authorization_url(
                            state=entry.state,
                            code_challenge=entry.code_challenge,
                        )
                    except OAuthConfigError:
                        self._send_html(
                            HTTPStatus.SERVICE_UNAVAILABLE,
                            _render_status_page(
                                "Configuração pendente",
                                "As credenciais OAuth do Mercado Livre não estão configuradas.",
                            ),
                        )
                        return

                    self.send_response(HTTPStatus.FOUND)
                    self.send_header("Location", auth_url)
                    self.send_header("Cache-Control", "no-store")
                    self.end_headers()
                    return

                if parsed.path == "/oauth/mercadolivre/callback":
                    qs = parse_qs(parsed.query)
                    if "error" in qs:
                        logger.warning("Autorização OAuth recusada ou cancelada pelo usuário.")
                        self._send_html(
                            HTTPStatus.BAD_REQUEST,
                            _render_status_page(
                                "Autorização não concluída",
                                "A autorização no Mercado Livre foi cancelada ou recusada.",
                            ),
                        )
                        return

                    raw_state = qs.get("state", [""])[0]
                    try:
                        state_entry = oauth_server._state_store.consume_state(raw_state)
                    except OAuthStateError:
                        logger.warning("Callback OAuth rejeitado por state inválido ou expirado.")
                        self._send_html(
                            HTTPStatus.BAD_REQUEST,
                            _render_status_page(
                                "Solicitação inválida",
                                "Parâmetro de segurança (state) inválido, expirado ou já utilizado.",
                            ),
                        )
                        return

                    raw_code = qs.get("code", [""])[0]
                    if not raw_code.strip():
                        self._send_html(
                            HTTPStatus.BAD_REQUEST,
                            _render_status_page(
                                "Código ausente",
                                "O código de autorização não foi informado na requisição.",
                            ),
                        )
                        return

                    try:
                        oauth_server._oauth_client.exchange_code_for_token(
                            code=raw_code,
                            code_verifier=state_entry.code_verifier,
                        )
                    except OAuthConfigError:
                        self._send_html(
                            HTTPStatus.SERVICE_UNAVAILABLE,
                            _render_status_page(
                                "Configuração pendente",
                                "As credenciais OAuth do Mercado Livre não estão configuradas.",
                            ),
                        )
                        return
                    except OAuthTokenExchangeError:
                        self._send_html(
                            HTTPStatus.BAD_GATEWAY,
                            _render_status_page(
                                "Falha na autenticação",
                                "Não foi possível concluir a troca do código com o Mercado Livre. Tente novamente.",
                            ),
                        )
                        return

                    self._send_html(
                        HTTPStatus.OK,
                        _render_status_page(
                            "Autorização concluída",
                            "A conexão com o Mercado Livre foi autorizada e os tokens foram armazenados com segurança. Você já pode fechar esta página.",
                        ),
                    )
                    return

                self._send_json(HTTPStatus.NOT_FOUND, {"message": "Rota não encontrada."})

        return ThreadingHTTPServer((self._host, self._port), Handler)

    def serve_forever(self) -> None:
        """Inicia o servidor OAuth até interrupção do processo."""
        server = self.create_http_server()
        logger.info("Servidor OAuth escutando em http://%s:%d", self._host, self._port)
        try:
            server.serve_forever()
        finally:
            server.server_close()
