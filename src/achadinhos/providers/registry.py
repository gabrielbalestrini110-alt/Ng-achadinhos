"""Registro central de provedores de descoberta e status de ativação."""

from __future__ import annotations

from achadinhos.config import Settings
from achadinhos.providers.amazon import AmazonOfferProvider
from achadinhos.providers.base import OfferProvider, ProviderStatus
from achadinhos.providers.mercadolivre import MercadoLivreOfferProvider
from achadinhos.providers.mock_provider import MockOfferProvider
from achadinhos.providers.shopee import ShopeeOfferProvider


class ProviderRegistry:
    """Agrupa todos os provedores configurados e expõe seus estados de ativação."""

    def __init__(self, providers: list[OfferProvider]) -> None:
        self._providers = providers

    @classmethod
    def from_settings(cls, settings: Settings) -> ProviderRegistry:
        """Constrói o registro completo de provedores a partir do Settings."""
        providers: list[OfferProvider] = [
            ShopeeOfferProvider(
                app_id=settings.shopee_app_id,
                app_secret=settings.shopee_app_secret,
                affiliate_approved=settings.shopee_affiliate_approved,
            ),
            AmazonOfferProvider(
                access_key=settings.amazon_access_key,
                secret_key=settings.amazon_secret_key,
                partner_tag=settings.amazon_partner_tag,
            ),
            MercadoLivreOfferProvider(
                access_token=settings.meli_access_token,
                affiliate_tag=settings.meli_affiliate_tag,
            ),
            MockOfferProvider(enabled=settings.test_mode),
        ]
        return cls(providers)

    def all_providers(self) -> list[OfferProvider]:
        """Retorna todos os provedores registrados."""
        return list(self._providers)

    def active_providers(self, include_test: bool = True) -> list[OfferProvider]:
        """Retorna apenas os provedores ativos no momento."""
        result: list[OfferProvider] = []
        for provider in self._providers:
            status = provider.get_status()
            if not status.enabled:
                continue
            if not include_test and provider.source_name == "mock_teste":
                continue
            result.append(provider)
        return result

    def list_statuses(self) -> list[ProviderStatus]:
        """Retorna o status detalhado de cada provedor."""
        return [provider.get_status() for provider in self._providers]
