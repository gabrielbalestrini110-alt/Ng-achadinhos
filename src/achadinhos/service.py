"""Serviços desacoplados de descoberta/avaliação e publicação em múltiplos canais."""

from __future__ import annotations

import logging
from dataclasses import dataclass

from achadinhos.categories import classify_category
from achadinhos.channels.base import ChannelNotReadyError, PublishChannel
from achadinhos.channels.registry import ChannelRegistry
from achadinhos.models import Product, ProductStatus, PublishResult
from achadinhos.providers.base import OfferProvider
from achadinhos.providers.registry import ProviderRegistry
from achadinhos.scoring import OfferEvaluator
from achadinhos.storage import ProductRepository
from achadinhos.telegram_client import TelegramPublisher

logger = logging.getLogger(__name__)


@dataclass(frozen=True, slots=True)
class RunSummary:
    """Resumo da execução do ciclo de publicação direta (modo de teste)."""

    fetched: int
    published: int
    skipped_duplicates: int


@dataclass(frozen=True, slots=True)
class DiscoverySummary:
    """Resumo de um ciclo de descoberta e avaliação de ofertas."""

    providers_checked: int
    discovered: int
    eligible: int


@dataclass(frozen=True, slots=True)
class MultiChannelPublishReport:
    """Resultado de publicação de um produto em um ou mais canais."""

    results: tuple[PublishResult, ...]
    skipped_duplicates: tuple[str, ...]
    errors: dict[str, str]


class AffiliateRequiredError(RuntimeError):
    """Lançado ao tentar publicar um produto real sem link de afiliado válido."""


class OfferPublisherService:
    """Mantém o fluxo direto do modo de teste da Etapa 1 no Telegram."""

    def __init__(
        self,
        provider: OfferProvider,
        repository: ProductRepository,
        publisher: TelegramPublisher,
    ) -> None:
        self._provider = provider
        self._repository = repository
        self._publisher = publisher

    async def run_once(self, limit: int = 5) -> RunSummary:
        """Executa um ciclo único: valida conexão, filtra duplicados e publica no Telegram."""
        await self._publisher.verify_connection()

        offers = await self._provider.fetch_offers(limit=limit)
        published = 0
        skipped = 0

        for product in offers:
            if not product.is_test and not product.has_valid_affiliate_link:
                logger.warning(
                    "Produto real '%s' ignorado na publicação automática: sem link de afiliado.",
                    product.name,
                )
                continue

            if self._repository.is_published(product, channel="telegram"):
                logger.info(
                    "Produto '%s' (%s) já publicado no canal telegram. Ignorando duplicata.",
                    product.name,
                    product.external_id,
                )
                skipped += 1
                continue

            result = await self._publisher.publish_product(product)
            self._repository.mark_as_published(
                product=product,
                telegram_message_id=result.telegram_message_id,
                published_at=result.published_at,
                channel="telegram",
                external_message_id=result.external_message_id,
            )
            published += 1

        return RunSummary(
            fetched=len(offers),
            published=published,
            skipped_duplicates=skipped,
        )


class DiscoveryService:
    """Responsável exclusivamente por descobrir, classificar, avaliar e enfileirar produtos."""

    def __init__(
        self,
        registry: ProviderRegistry,
        repository: ProductRepository,
        evaluator: OfferEvaluator,
    ) -> None:
        self._registry = registry
        self._repository = repository
        self._evaluator = evaluator

    async def discover_once(
        self,
        limit_per_provider: int = 10,
        include_test: bool = False,
    ) -> DiscoverySummary:
        """Consulta provedores ativos, avalia ofertas e grava na fila de descoberta."""
        active = self._registry.active_providers(include_test=include_test)
        discovered_count = 0
        eligible_count = 0

        for provider in active:
            try:
                products = await provider.fetch_offers(limit=limit_per_provider)
            except Exception as exc:
                logger.error(
                    "Erro ao consultar provedor '%s': %s",
                    provider.source_name,
                    exc,
                )
                continue

            for raw_product in products:
                category = classify_category(
                    raw_product.name,
                    raw_product.description,
                    raw_product.category,
                )
                normalized = Product(
                    external_id=raw_product.external_id,
                    source=raw_product.source,
                    name=raw_product.name,
                    price=raw_product.price,
                    description=raw_product.description,
                    original_url=raw_product.original_url,
                    affiliate_url=raw_product.affiliate_url,
                    category=category.value,
                    original_price=raw_product.original_price,
                    previous_price_verified=raw_product.previous_price_verified,
                    image_url=raw_product.image_url,
                    image_path=raw_product.image_path,
                    rating=raw_product.rating,
                    review_count=raw_product.review_count,
                    in_stock=raw_product.in_stock,
                    is_test=raw_product.is_test,
                )
                history = self._repository.get_price_history(
                    normalized.source,
                    normalized.external_id,
                )
                evaluation = self._evaluator.evaluate(normalized, price_history=history)
                self._repository.upsert_discovered_product(normalized, evaluation)
                discovered_count += 1
                if evaluation.eligible:
                    eligible_count += 1

        logger.info(
            "Descoberta concluída | Provedores ativos: %d | Produtos processados: %d | Elegíveis: %d",
            len(active),
            discovered_count,
            eligible_count,
        )
        return DiscoverySummary(
            providers_checked=len(active),
            discovered=discovered_count,
            eligible=eligible_count,
        )


class PublishingService:
    """Responsável exclusivamente por publicar produtos aprovados nos canais configurados."""

    def __init__(
        self,
        channel_registry: ChannelRegistry,
        repository: ProductRepository,
    ) -> None:
        self._channel_registry = channel_registry
        self._repository = repository

    async def publish_from_queue(
        self,
        product_id: int,
        channel_names: list[str] | None = None,
        allow_test_mode: bool = True,
    ) -> MultiChannelPublishReport:
        """Publica um produto aprovado nos canais selecionados (ou em todos os ativos)."""
        record = self._repository.get_discovered_by_id(product_id)
        if record is None:
            raise ValueError(f"Produto ID {product_id} não encontrado na fila.")

        product = record.to_product()

        if product.is_test and not allow_test_mode:
            raise ValueError("Modo de testes desativado; publicação de item fictício bloqueada.")

        if not product.is_test and not product.has_valid_affiliate_link:
            raise AffiliateRequiredError(
                "Produto real não possui link de afiliado válido. "
                "A publicação foi bloqueada até a ativação da integração de afiliados."
            )

        if record.status not in {ProductStatus.APPROVED, ProductStatus.PUBLISHED}:
            raise ValueError("Apenas produtos com status 'aprovado' podem ser publicados.")

        targets = self._resolve_target_channels(channel_names)
        if not targets:
            raise ChannelNotReadyError("Nenhum canal de publicação ativo disponível.")

        results: list[PublishResult] = []
        skipped_duplicates: list[str] = []
        errors: dict[str, str] = {}

        for channel in targets:
            ch_name = channel.channel_name
            if self._repository.is_published(product, channel=ch_name):
                logger.info(
                    "Produto '%s' já publicado no canal '%s'. Ignorando duplicata.",
                    product.external_id,
                    ch_name,
                )
                skipped_duplicates.append(ch_name)
                continue

            try:
                await channel.verify_connection()
                res = await channel.publish(product)
                self._repository.mark_as_published(
                    product=product,
                    telegram_message_id=res.telegram_message_id,
                    published_at=res.published_at,
                    channel=ch_name,
                    external_message_id=res.external_message_id,
                )
                results.append(res)
            except Exception as exc:
                logger.error("Erro ao publicar no canal '%s': %s", ch_name, exc)
                errors[ch_name] = str(exc)

        return MultiChannelPublishReport(
            results=tuple(results),
            skipped_duplicates=tuple(skipped_duplicates),
            errors=errors,
        )

    def _resolve_target_channels(
        self,
        channel_names: list[str] | None,
    ) -> list[PublishChannel]:
        if channel_names is None:
            return self._channel_registry.active_channels()

        resolved: list[PublishChannel] = []
        for name in channel_names:
            ch = self._channel_registry.get(name)
            if ch is None:
                raise ValueError(f"Canal desconhecido: '{name}'.")
            if not ch.get_status().enabled:
                raise ChannelNotReadyError(
                    f"Canal '{name}' não está ativo/configurado."
                )
            resolved.append(ch)
        return resolved
