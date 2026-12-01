"""Armazenamento seguro e persistente de tokens OAuth (access_token e refresh_token)."""

from __future__ import annotations

import os
import sqlite3
from abc import ABC, abstractmethod
from contextlib import closing
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from pathlib import Path


@dataclass(frozen=True, slots=True)
class OAuthTokenRecord:
    """Registro persistido de credenciais OAuth de um provedor."""

    provider: str
    access_token: str
    refresh_token: str | None
    token_type: str
    expires_at: str | None
    scope: str
    user_id: str | None
    updated_at: str

    def __repr__(self) -> str:
        """Mascara tokens sensíveis para evitar exposição em logs ou depuração."""
        return (
            "OAuthTokenRecord("
            f"provider={self.provider!r}, "
            "access_token='***', "
            f"refresh_token={'***' if self.refresh_token else None!r}, "
            f"token_type={self.token_type!r}, "
            f"expires_at={self.expires_at!r}, "
            f"user_id={self.user_id!r}"
            ")"
        )


class OAuthTokenStore(ABC):
    """Contrato para persistência segura de tokens OAuth."""

    @abstractmethod
    def save_token(self, record: OAuthTokenRecord) -> None:
        """Persiste ou atualiza o conjunto de tokens de um provedor."""

    @abstractmethod
    def get_token(self, provider: str) -> OAuthTokenRecord | None:
        """Recupera o token armazenado para o provedor, se existir."""

    @abstractmethod
    def delete_token(self, provider: str) -> bool:
        """Remove o token armazenado do provedor."""


def compute_expires_at(expires_in_seconds: int | None) -> str | None:
    """Calcula timestamp ISO-8601 UTC de expiração a partir de expires_in."""
    if expires_in_seconds is None or expires_in_seconds <= 0:
        return None
    dt = datetime.now(timezone.utc) + timedelta(seconds=expires_in_seconds)
    return dt.isoformat()


def is_ephemeral_render_path(db_path: Path) -> bool:
    """Indica se o app está no Render usando caminho relativo provavelmente efêmero."""
    in_render = bool(os.getenv("RENDER", "").strip() or os.getenv("PORT", "").strip())
    return in_render and str(db_path) != ":memory:" and not db_path.is_absolute()


class SQLiteOAuthTokenStore(OAuthTokenStore):
    """Persistência de tokens OAuth em SQLite (compatível com disco persistente no Render)."""

    def __init__(self, db_path: Path) -> None:
        self._db_path = db_path
        if str(db_path) != ":memory:":
            db_path.parent.mkdir(parents=True, exist_ok=True)
        self._init_schema()

    def _connect(self) -> sqlite3.Connection:
        conn = sqlite3.connect(self._db_path)
        conn.row_factory = sqlite3.Row
        return conn

    def _init_schema(self) -> None:
        with closing(self._connect()) as conn:
            with conn:
                conn.execute(
                    """
                    CREATE TABLE IF NOT EXISTS oauth_tokens (
                        provider TEXT PRIMARY KEY,
                        access_token TEXT NOT NULL,
                        refresh_token TEXT,
                        token_type TEXT NOT NULL DEFAULT 'Bearer',
                        expires_at TEXT,
                        scope TEXT NOT NULL DEFAULT '',
                        user_id TEXT,
                        updated_at TEXT NOT NULL
                    )
                    """
                )
        if str(self._db_path) != ":memory:" and os.name == "posix" and self._db_path.exists():
            os.chmod(self._db_path, 0o600)

    def save_token(self, record: OAuthTokenRecord) -> None:
        with closing(self._connect()) as conn:
            with conn:
                conn.execute(
                    """
                    INSERT INTO oauth_tokens (
                        provider, access_token, refresh_token, token_type,
                        expires_at, scope, user_id, updated_at
                    )
                    VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                    ON CONFLICT(provider) DO UPDATE SET
                        access_token = excluded.access_token,
                        refresh_token = COALESCE(excluded.refresh_token, oauth_tokens.refresh_token),
                        token_type = excluded.token_type,
                        expires_at = excluded.expires_at,
                        scope = excluded.scope,
                        user_id = excluded.user_id,
                        updated_at = excluded.updated_at
                    """,
                    (
                        record.provider,
                        record.access_token,
                        record.refresh_token,
                        record.token_type,
                        record.expires_at,
                        record.scope,
                        record.user_id,
                        record.updated_at,
                    ),
                )

    def get_token(self, provider: str) -> OAuthTokenRecord | None:
        with closing(self._connect()) as conn:
            row = conn.execute(
                """
                SELECT provider, access_token, refresh_token, token_type,
                       expires_at, scope, user_id, updated_at
                FROM oauth_tokens
                WHERE provider = ?
                LIMIT 1
                """,
                (provider,),
            ).fetchone()
        if row is None:
            return None
        return OAuthTokenRecord(
            provider=row["provider"],
            access_token=row["access_token"],
            refresh_token=row["refresh_token"],
            token_type=row["token_type"],
            expires_at=row["expires_at"],
            scope=row["scope"],
            user_id=row["user_id"],
            updated_at=row["updated_at"],
        )

    def delete_token(self, provider: str) -> bool:
        with closing(self._connect()) as conn:
            with conn:
                cursor = conn.execute(
                    "DELETE FROM oauth_tokens WHERE provider = ?",
                    (provider,),
                )
        return cursor.rowcount > 0
