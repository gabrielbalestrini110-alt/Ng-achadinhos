"""Ponto de entrada do bot Achadinhos para Casa."""

from __future__ import annotations

import argparse
import asyncio
import logging
import sys
from pathlib import Path

# Garante importação do pacote em src/ mesmo sem instalação editável prévia.
SRC_DIR = Path(__file__).resolve().parent / "src"
if str(SRC_DIR) not in sys.path:
    sys.path.insert(0, str(SRC_DIR))

from achadinhos.channels import ChannelRegistry
from achadinhos.config import ConfigError, load_settings
from achadinhos.monitor import MonitorController
from achadinhos.oauth_server import OAuthCallbackServer
from achadinhos.oauth_store import SQLiteOAuthTokenStore, is_ephemeral_render_path
from achadinhos.panel import ControlPanelServer
from achadinhos.providers import MockOfferProvider, ProviderRegistry
from achadinhos.providers.mercadolivre_oauth import (
    MercadoLivreOAuthClient,
    OAuthStateStore,
)
from achadinhos.scoring import OfferEvaluator
from achadinhos.service import DiscoveryService, OfferPublisherService, PublishingService
from achadinhos.storage import ProductRepository
from achadinhos.telegram_client import (
    TelegramConnectionError,
    TelegramPublishError,
    TelegramPublisher,
)


def _configure_logging(level_name: str) -> None:
    level = getattr(logging, level_name, logging.INFO)
    logging.basicConfig(
        level=level,
        format="%(asctime)s | %(levelname)s | %(name)s | %(message)s",
        datefmt="%Y-%m-%d %H:%M:%S",
    )
    # Evita que bibliotecas HTTP registrem URLs contendo o token do bot.
    logging.getLogger("httpx").setLevel(logging.WARNING)
    logging.getLogger("httpcore").setLevel(logging.WARNING)


def _build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="Achadinhos para Casa — Bot de ofertas, descoberta e múltiplos canais."
    )
    group = parser.add_mutually_exclusive_group()
    group.add_argument(
        "--test-mode",
        action="store_true",
        help="Executa o fluxo de publicação de teste no Telegram (padrão).",
    )
    group.add_argument(
        "--discover",
        action="store_true",
        help="Executa um ciclo de descoberta e avaliação nos provedores ativos.",
    )
    group.add_argument(
        "--panel",
        action="store_true",
        help="Inicia o painel de controle web local.",
    )
    group.add_argument(
        "--oauth-server",
        action="store_true",
        help="Inicia exclusivamente o servidor de callback OAuth (ex.: Render).",
    )
    return parser


async def _run_test_mode(
    repository: ProductRepository,
    publisher: TelegramPublisher,
) -> int:
    logger = logging.getLogger("achadinhos.main")
    provider = MockOfferProvider()
    service = OfferPublisherService(
        provider=provider,
        repository=repository,
        publisher=publisher,
    )

    try:
        summary = await service.run_once(limit=1)
    except (TelegramConnectionError, TelegramPublishError) as exc:
        logger.error("%s", exc)
        return 2

    logger.info(
        "Execução concluída | Encontrados: %d | Publicados: %d | Duplicados ignorados: %d | Total no canal telegram: %d",
        summary.fetched,
        summary.published,
        summary.skipped_duplicates,
        repository.count_published(channel="telegram"),
    )
    return 0


async def _run_discovery(
    discovery_service: DiscoveryService,
    include_test: bool,
) -> int:
    logger = logging.getLogger("achadinhos.main")
    summary = await discovery_service.discover_once(include_test=include_test)
    logger.info(
        "Descoberta finalizada | Provedores ativos: %d | Produtos salvos/atualizados: %d | Elegíveis: %d",
        summary.providers_checked,
        summary.discovered,
        summary.eligible,
    )
    return 0


def main(argv: list[str] | None = None) -> int:
    """Executa o modo selecionado via linha de comando."""
    args = _build_parser().parse_args(argv)

    try:
        settings = load_settings(require_telegram=not args.oauth_server)
    except ConfigError as exc:
        print(f"Erro de configuração: {exc}", file=sys.stderr)
        return 1

    _configure_logging(settings.log_level)

    if args.oauth_server:
        logger = logging.getLogger("achadinhos.oauth")
        if is_ephemeral_render_path(settings.database_path):
            logger.warning(
                "DATABASE_PATH (%s) parece relativo no Render; configure um Persistent Disk "
                "(ex.: /var/data/achadinhos.db) para não perder os tokens OAuth ao reiniciar.",
                settings.database_path,
            )
        token_store = SQLiteOAuthTokenStore(settings.database_path)
        oauth_client = MercadoLivreOAuthClient(
            client_id=settings.meli_client_id,
            client_secret=settings.meli_client_secret,
            redirect_uri=settings.meli_redirect_uri,
            token_store=token_store,
            use_pkce=settings.meli_use_pkce,
        )
        state_store = OAuthStateStore(ttl_seconds=600)
        server = OAuthCallbackServer(
            host=settings.oauth_host,
            port=settings.oauth_port,
            oauth_client=oauth_client,
            state_store=state_store,
        )
        print(f"Servidor OAuth iniciado em http://{settings.oauth_host}:{settings.oauth_port}")
        server.serve_forever()
        return 0

    repository = ProductRepository(settings.database_path)
    provider_registry = ProviderRegistry.from_settings(settings)
    channel_registry = ChannelRegistry.from_settings(settings)
    evaluator = OfferEvaluator()

    discovery_service = DiscoveryService(
        registry=provider_registry,
        repository=repository,
        evaluator=evaluator,
    )
    publishing_service = PublishingService(
        channel_registry=channel_registry,
        repository=repository,
    )

    if args.panel:
        monitor = MonitorController(
            discovery_service=discovery_service,
            interval_seconds=settings.monitor_interval_seconds,
            include_test=False,
        )
        panel = ControlPanelServer(
            host=settings.panel_host,
            port=settings.panel_port,
            repository=repository,
            registry=provider_registry,
            channel_registry=channel_registry,
            monitor=monitor,
            publishing_service=publishing_service,
            allow_test_mode=settings.test_mode,
        )
        print(
            f"Painel de controle iniciado em http://{settings.panel_host}:{settings.panel_port}"
        )
        panel.serve_forever()
        return 0

    if args.discover:
        return asyncio.run(
            _run_discovery(discovery_service, include_test=settings.test_mode)
        )

    publisher = TelegramPublisher(
        bot_token=settings.telegram_bot_token,
        channel_id=settings.telegram_channel_id,
        timeout_seconds=settings.telegram_timeout_seconds,
    )
    return asyncio.run(_run_test_mode(repository, publisher))


if __name__ == "__main__":
    raise SystemExit(main())
