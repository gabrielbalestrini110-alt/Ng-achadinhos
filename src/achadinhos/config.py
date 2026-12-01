"""Carregamento e validação das configurações do projeto via arquivo .env."""

from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path

from dotenv import load_dotenv

_PLACEHOLDER_VALUES = {
    "",
    "seu_token_do_botfather_aqui",
    "@seu_canal_ou_id_numerico",
}


class ConfigError(ValueError):
    """Erro lançado quando a configuração obrigatória está ausente ou inválida."""


def _parse_bool(raw: str | None, default: bool = False) -> bool:
    if raw is None or not raw.strip():
        return default
    return raw.strip().lower() in {"1", "true", "yes", "sim", "on"}


def _parse_csv(raw: str | None, default: tuple[str, ...]) -> tuple[str, ...]:
    if raw is None or not raw.strip():
        return default
    items = tuple(part.strip().lower() for part in raw.split(",") if part.strip())
    return items or default


@dataclass(frozen=True, slots=True)
class Settings:
    """Configurações da aplicação carregadas do ambiente."""

    telegram_bot_token: str
    telegram_channel_id: str
    database_path: Path
    log_level: str = "INFO"
    telegram_timeout_seconds: float = 20.0
    test_mode: bool = True
    auto_publish_real_offers: bool = False
    monitor_interval_seconds: int = 300
    panel_host: str = "127.0.0.1"
    panel_port: int = 8080
    # Servidor dedicado de callback OAuth (ex.: Render)
    oauth_host: str = "127.0.0.1"
    oauth_port: int = 8080
    # Controle de canais de publicação
    active_channels: tuple[str, ...] = ("telegram",)
    telegram_enabled: bool = True
    whatsapp_enabled: bool = False
    whatsapp_access_token: str = ""
    whatsapp_phone_number_id: str = ""
    whatsapp_target_id: str = ""
    # Credenciais futuras de afiliados (opcionais nesta etapa)
    shopee_app_id: str = ""
    shopee_app_secret: str = ""
    shopee_affiliate_approved: bool = False
    amazon_access_key: str = ""
    amazon_secret_key: str = ""
    amazon_partner_tag: str = ""
    meli_access_token: str = ""
    meli_affiliate_tag: str = ""
    # OAuth oficial Mercado Livre
    meli_client_id: str = ""
    meli_client_secret: str = ""
    meli_redirect_uri: str = ""
    meli_use_pkce: bool = False

    def __repr__(self) -> str:
        """Evita expor tokens ou segredos em logs ou representações de depuração."""
        return (
            "Settings("
            "telegram_bot_token='***', "
            f"telegram_channel_id={self.telegram_channel_id!r}, "
            f"active_channels={self.active_channels!r}, "
            "whatsapp_access_token='***', "
            "meli_client_secret='***', "
            "meli_access_token='***', "
            f"database_path={str(self.database_path)!r}, "
            f"log_level={self.log_level!r}, "
            f"test_mode={self.test_mode!r}, "
            f"auto_publish_real_offers={self.auto_publish_real_offers!r}"
            ")"
        )


def _read_required_env(name: str) -> str:
    value = os.getenv(name, "").strip()
    if value in _PLACEHOLDER_VALUES:
        raise ConfigError(
            f"A variável de ambiente '{name}' não foi configurada corretamente no arquivo .env."
        )
    return value


def _parse_port(raw: str, env_name: str) -> int:
    try:
        port = int(raw)
        if not (1 <= port <= 65535):
            raise ValueError
        return port
    except ValueError as exc:
        raise ConfigError(f"{env_name} deve estar entre 1 e 65535.") from exc


def load_settings(
    env_file: str | Path | None = None,
    require_telegram: bool = True,
) -> Settings:
    """Carrega e valida as configurações a partir do arquivo .env e variáveis do sistema."""
    load_dotenv(dotenv_path=env_file, override=False)

    active_channels = _parse_csv(os.getenv("ACTIVE_CHANNELS"), default=("telegram",))
    telegram_enabled = _parse_bool(os.getenv("TELEGRAM_ENABLED"), default=True)
    whatsapp_enabled = _parse_bool(os.getenv("WHATSAPP_ENABLED"), default=False)

    if require_telegram and telegram_enabled and "telegram" in active_channels:
        token = _read_required_env("TELEGRAM_BOT_TOKEN")
        channel_id = _read_required_env("TELEGRAM_CHANNEL_ID")
    else:
        token = os.getenv("TELEGRAM_BOT_TOKEN", "").strip()
        channel_id = os.getenv("TELEGRAM_CHANNEL_ID", "").strip()

    raw_db_path = os.getenv("DATABASE_PATH", "data/achadinhos.db").strip() or "data/achadinhos.db"
    log_level = os.getenv("LOG_LEVEL", "INFO").strip().upper() or "INFO"

    raw_timeout = os.getenv("TELEGRAM_TIMEOUT_SECONDS", "20").strip() or "20"
    try:
        timeout_seconds = float(raw_timeout)
        if timeout_seconds <= 0:
            raise ValueError
    except ValueError as exc:
        raise ConfigError(
            "TELEGRAM_TIMEOUT_SECONDS deve ser um número positivo."
        ) from exc

    raw_interval = os.getenv("MONITOR_INTERVAL_SECONDS", "300").strip() or "300"
    try:
        monitor_interval = max(10, int(raw_interval))
    except ValueError as exc:
        raise ConfigError(
            "MONITOR_INTERVAL_SECONDS deve ser um número inteiro."
        ) from exc

    panel_port = _parse_port(
        os.getenv("PANEL_PORT", "8080").strip() or "8080",
        "PANEL_PORT",
    )

    render_port = os.getenv("PORT", "").strip()
    is_render = bool(os.getenv("RENDER", "").strip() or render_port)
    oauth_port = _parse_port(
        render_port or os.getenv("OAUTH_PORT", "8080").strip() or "8080",
        "PORT/OAUTH_PORT",
    )
    default_oauth_host = "0.0.0.0" if is_render else "127.0.0.1"
    oauth_host = os.getenv("OAUTH_HOST", default_oauth_host).strip() or default_oauth_host

    return Settings(
        telegram_bot_token=token,
        telegram_channel_id=channel_id,
        database_path=Path(raw_db_path),
        log_level=log_level,
        telegram_timeout_seconds=timeout_seconds,
        test_mode=_parse_bool(os.getenv("TEST_MODE"), default=True),
        auto_publish_real_offers=_parse_bool(os.getenv("AUTO_PUBLISH_REAL_OFFERS"), default=False),
        monitor_interval_seconds=monitor_interval,
        panel_host=os.getenv("PANEL_HOST", "127.0.0.1").strip() or "127.0.0.1",
        panel_port=panel_port,
        oauth_host=oauth_host,
        oauth_port=oauth_port,
        active_channels=active_channels,
        telegram_enabled=telegram_enabled,
        whatsapp_enabled=whatsapp_enabled,
        whatsapp_access_token=os.getenv("WHATSAPP_ACCESS_TOKEN", "").strip(),
        whatsapp_phone_number_id=os.getenv("WHATSAPP_PHONE_NUMBER_ID", "").strip(),
        whatsapp_target_id=os.getenv("WHATSAPP_TARGET_ID", "").strip(),
        shopee_app_id=os.getenv("SHOPEE_APP_ID", "").strip(),
        shopee_app_secret=os.getenv("SHOPEE_APP_SECRET", "").strip(),
        shopee_affiliate_approved=_parse_bool(os.getenv("SHOPEE_AFFILIATE_APPROVED"), default=False),
        amazon_access_key=os.getenv("AMAZON_ACCESS_KEY", "").strip(),
        amazon_secret_key=os.getenv("AMAZON_SECRET_KEY", "").strip(),
        amazon_partner_tag=os.getenv("AMAZON_PARTNER_TAG", "").strip(),
        meli_access_token=os.getenv("MELI_ACCESS_TOKEN", "").strip(),
        meli_affiliate_tag=os.getenv("MELI_AFFILIATE_TAG", "").strip(),
        meli_client_id=os.getenv("MELI_CLIENT_ID", "").strip(),
        meli_client_secret=os.getenv("MELI_CLIENT_SECRET", "").strip(),
        meli_redirect_uri=os.getenv("MELI_REDIRECT_URI", "").strip(),
        meli_use_pkce=_parse_bool(os.getenv("MELI_USE_PKCE"), default=False),
    )
