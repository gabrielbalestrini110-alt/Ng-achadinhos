"""Contratos abstratos e status para fontes de ofertas e APIs de afiliados."""

from __future__ import annotations

from abc import ABC, abstractmethod
from dataclasses import dataclass

from achadinhos.models import Product


@dataclass(frozen=True, slots=True)
class ProviderStatus:
    """Descreve o estado de ativação e requisitos de um provedor de ofertas."""

    source_name: str
    display_name: str
    enabled: bool
    missing_requirements: tuple[str, ...]
    notes: str = ""


class OfferProvider(ABC):
    """Interface base para provedores de ofertas (APIs oficiais e feeds autorizados)."""

    @property
    @abstractmethod
    def source_name(self) -> str:
        """Identificador único da fonte (ex.: 'shopee', 'amazon', 'mercadolivre')."""

    @property
    @abstractmethod
    def display_name(self) -> str:
        """Nome amigável da loja/fonte para exibição no painel."""

    @abstractmethod
    def get_status(self) -> ProviderStatus:
        """Informa se o provedor está ativo e o que falta para ativá-lo."""

    @abstractmethod
    async def fetch_offers(self, limit: int = 10) -> list[Product]:
        """Busca produtos elegíveis para descoberta/avaliação.

        Se o provedor estiver desativado, deve retornar lista vazia sem simular dados reais.
        """


class AffiliateLinkBuilder(ABC):
    """Interface para geração/conversão de links de afiliado via API oficial."""

    @abstractmethod
    def is_ready(self) -> bool:
        """Indica se as credenciais de afiliado estão prontas para gerar links."""

    @abstractmethod
    async def build_affiliate_url(self, product_url: str) -> str | None:
        """Converte uma URL original em link rastreável de afiliado, ou None se indisponível."""
