"""Cliente OAuth 2.0 oficial do Mercado Livre com validação de state e suporte a PKCE."""

from __future__ import annotations

import base64
import hashlib
import hmac
import json
import logging
import secrets
import threading
import time
from dataclasses import dataclass
from datetime import datetime, timezone
from typing import Callable
from urllib.error import HTTPError, URLError
from urllib.parse import urlencode
from urllib.request import Request, urlopen

from achadinhos.oauth_store import (
    OAuthTokenRecord,
    OAuthTokenStore,
    compute_expires_at,
)

logger = logging.getLogger(__name__)

MELI_AUTHORIZATION_URL = "https://auth.mercadolivre.com.br/authorization"
MELI_TOKEN_URL = "https://api.mercadolibre.com/oauth/token"


class OAuthConfigError(ValueError):
    """Lançado quando as credenciais OAuth do Mercado Livre estão incompletas."""


class OAuthStateError(ValueError):
    """Lançado quando o parâmetro state está ausente, inválido, expirado ou reutilizado."""


class OAuthTokenExchangeError(RuntimeError):
    """Lançado quando a troca do authorization code pelo token falha."""


@dataclass(frozen=True, slots=True)
class OAuthStateEntry:
    """Representa um state de autorização de uso único e opcionalmente seu verifier PKCE."""

    state: str
    expires_at_monotonic: float
    code_verifier: str | None = None
    code_challenge: str | None = None

    def __repr__(self) -> str:
        return "OAuthStateEntry(state='***', pkce=" + str(self.code_verifier is not None) + ")"


def generate_pkce_pair() -> tuple[str, str]:
    """Gera par (code_verifier, code_challenge) no método S256 (RFC 7636)."""
    verifier = secrets.token_urlsafe(64)
    digest = hashlib.sha256(verifier.encode("ascii")).digest()
    challenge = base64.urlsafe_b64encode(digest).rstrip(b"=").decode("ascii")
    return verifier, challenge


class OAuthStateStore:
    """Gerenciador thread-safe de states OAuth com expiração e uso único."""

    def __init__(
        self,
        ttl_seconds: int = 600,
        clock: Callable[[], float] | None = None,
    ) -> None:
        self._ttl_seconds = max(30, ttl_seconds)
        self._clock = clock or time.monotonic
        self._lock = threading.Lock()
        self._entries: dict[str, OAuthStateEntry] = {}

    def create_state(self, use_pkce: bool = False) -> OAuthStateEntry:
        """Cria e registra um novo state aleatório com validade limitada."""
        state = secrets.token_urlsafe(32)
        verifier: str | None = None
        challenge: str | None = None
        if use_pkce:
            verifier, challenge = generate_pkce_pair()

        now = self._clock()
        entry = OAuthStateEntry(
            state=state,
            expires_at_monotonic=now + self._ttl_seconds,
            code_verifier=verifier,
            code_challenge=challenge,
        )
        with self._lock:
            self._prune_expired_locked(now)
            self._entries[state] = entry
        return entry

    def consume_state(self, candidate_state: str) -> OAuthStateEntry:
        """Valida e consome o state (uso único), impedindo CSRF e replay."""
        cleaned = candidate_state.strip()
        if not cleaned:
            raise OAuthStateError("Parâmetro 'state' ausente.")

        now = self._clock()
        with self._lock:
            self._prune_expired_locked(now)
            matched_key: str | None = None
            for key in self._entries:
                if hmac.compare_digest(key, cleaned):
                    matched_key = key
                    break

            if matched_key is None:
                raise OAuthStateError("Parâmetro 'state' inválido, expirado ou já utilizado.")

            entry = self._entries.pop(matched_key)

        if now > entry.expires_at_monotonic:
            raise OAuthStateError("Parâmetro 'state' expirado.")
        return entry

    def _prune_expired_locked(self, now: float) -> None:
        expired = [k for k, v in self._entries.items() if now > v.expires_at_monotonic]
        for key in expired:
            del self._entries[key]


TokenHttpTransport = Callable[[str, bytes, dict[str, str], float], tuple[int, str]]


def _default_form_post(
    url: str,
    body: bytes,
    headers: dict[str, str],
    timeout_seconds: float,
) -> tuple[int, str]:
    req = Request(url=url, data=body, headers=headers, method="POST")
    try:
        with urlopen(req, timeout=timeout_seconds) as resp:
            return int(resp.status), resp.read().decode("utf-8", errors="replace")
    except HTTPError as exc:
        err_body = exc.read().decode("utf-8", errors="replace") if exc.fp else ""
        return int(exc.code), err_body


class MercadoLivreOAuthClient:
    """Executa o fluxo OAuth oficial do Mercado Livre (autorização + troca de código)."""

    def __init__(
        self,
        client_id: str,
        client_secret: str,
        redirect_uri: str,
        token_store: OAuthTokenStore,
        use_pkce: bool = False,
        timeout_seconds: float = 20.0,
        transport: TokenHttpTransport | None = None,
    ) -> None:
        self._client_id = client_id.strip()
        self._client_secret = client_secret.strip()
        self._redirect_uri = redirect_uri.strip()
        self._token_store = token_store
        self._use_pkce = use_pkce
        self._timeout_seconds = timeout_seconds
        self._transport = transport or _default_form_post

    @property
    def use_pkce(self) -> bool:
        return self._use_pkce

    def ensure_configured(self) -> None:
        """Valida se as credenciais mínimas do aplicativo estão presentes."""
        missing: list[str] = []
        if not self._client_id:
            missing.append("MELI_CLIENT_ID")
        if not self._client_secret:
            missing.append("MELI_CLIENT_SECRET")
        if not self._redirect_uri:
            missing.append("MELI_REDIRECT_URI")
        if missing:
            raise OAuthConfigError(
                "Configuração OAuth do Mercado Livre incompleta. Faltando: "
                + ", ".join(missing)
            )

    def build_authorization_url(
        self,
        state: str,
        code_challenge: str | None = None,
    ) -> str:
        """Monta a URL oficial de autorização do Mercado Livre Brasil."""
        self.ensure_configured()
        params: dict[str, str] = {
            "response_type": "code",
            "client_id": self._client_id,
            "redirect_uri": self._redirect_uri,
            "state": state,
        }
        if code_challenge:
            params["code_challenge"] = code_challenge
            params["code_challenge_method"] = "S256"

        return f"{MELI_AUTHORIZATION_URL}?{urlencode(params)}"

    def exchange_code_for_token(
        self,
        code: str,
        code_verifier: str | None = None,
    ) -> OAuthTokenRecord:
        """Troca o authorization code por access_token e refresh_token via POST form-urlencoded."""
        self.ensure_configured()
        cleaned_code = code.strip()
        if not cleaned_code:
            raise OAuthTokenExchangeError("Código de autorização ausente.")

        form_data: dict[str, str] = {
            "grant_type": "authorization_code",
            "client_id": self._client_id,
            "client_secret": self._client_secret,
            "code": cleaned_code,
            "redirect_uri": self._redirect_uri,
        }
        if code_verifier:
            form_data["code_verifier"] = code_verifier

        encoded_body = urlencode(form_data).encode("utf-8")
        headers = {
            "Content-Type": "application/x-www-form-urlencoded",
            "Accept": "application/json",
        }

        try:
            status_code, response_text = self._transport(
                MELI_TOKEN_URL,
                encoded_body,
                headers,
                self._timeout_seconds,
            )
        except URLError as exc:
            logger.error("Erro de rede ao trocar código OAuth no Mercado Livre.")
            raise OAuthTokenExchangeError(
                "Falha de conexão com o servidor OAuth do Mercado Livre."
            ) from exc

        if status_code < 200 or status_code >= 300:
            # Não registra o corpo bruto para evitar vazamento acidental de dados sensíveis.
            logger.error(
                "Troca de token OAuth no Mercado Livre retornou status HTTP %d.",
                status_code,
            )
            raise OAuthTokenExchangeError(
                f"O servidor OAuth do Mercado Livre rejeitou a troca de código (HTTP {status_code})."
            )

        try:
            payload = json.loads(response_text)
        except json.JSONDecodeError as exc:
            raise OAuthTokenExchangeError(
                "Resposta inválida do servidor OAuth do Mercado Livre."
            ) from exc

        access_token = str(payload.get("access_token", "")).strip()
        if not access_token:
            raise OAuthTokenExchangeError(
                "Resposta OAuth do Mercado Livre não incluiu access_token."
            )

        refresh_token_raw = payload.get("refresh_token")
        refresh_token = str(refresh_token_raw).strip() if refresh_token_raw else None
        expires_in = payload.get("expires_in")
        expires_int = int(expires_in) if isinstance(expires_in, (int, float)) else None

        record = OAuthTokenRecord(
            provider="mercadolivre",
            access_token=access_token,
            refresh_token=refresh_token,
            token_type=str(payload.get("token_type") or "Bearer"),
            expires_at=compute_expires_at(expires_int),
            scope=str(payload.get("scope") or ""),
            user_id=str(payload["user_id"]) if payload.get("user_id") is not None else None,
            updated_at=datetime.now(timezone.utc).isoformat(),
        )
        self._token_store.save_token(record)
        logger.info(
            "Tokens OAuth do Mercado Livre armazenados com segurança (user_id=%s).",
            record.user_id or "desconhecido",
        )
        return record
