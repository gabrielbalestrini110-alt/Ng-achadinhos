"""Provedores de ofertas e registro de fontes oficiais."""

from achadinhos.providers.amazon import AmazonOfferProvider
from achadinhos.providers.base import AffiliateLinkBuilder, OfferProvider, ProviderStatus
from achadinhos.providers.mercadolivre import MercadoLivreOfferProvider
from achadinhos.providers.mock_provider import MockOfferProvider
from achadinhos.providers.registry import ProviderRegistry
from achadinhos.providers.shopee import ShopeeOfferProvider

__all__ = [
    "AffiliateLinkBuilder",
    "AmazonOfferProvider",
    "MercadoLivreOfferProvider",
    "MockOfferProvider",
    "OfferProvider",
    "ProviderRegistry",
    "ProviderStatus",
    "ShopeeOfferProvider",
]
