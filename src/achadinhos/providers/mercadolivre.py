"""Estrutura preparada para a integração oficial com o Mercado Livre e Afiliados."""

from __future__ import annotations

import logging

from achadinhos.models import Product
from achadinhos.providers.base import AffiliateLinkBuilder, OfferProvider, ProviderStatus

logger = logging.getLogger(__name__)


class MercadoLivreOfferProvider(OfferProvider, AffiliateLinkBuilder):
    """Provedor oficial do Mercado Livre (desativado sem token OAuth e tag de afiliado)."""

    def __init__(
        self,
        access_token: str = "",
        affiliate_tag: str = "",
    ) -> None:
        self._access_token = access_token.strip()
        self._affiliate_tag = affiliate_tag.strip()

    @property
    def source_name(self) -> str:
        return "mercadolivre"

    @property
    def display_name(self) -> str:
        return "Mercado Livre (API Oficial / Afiliados)"

    def is_ready(self) -> bool:
        return bool(self._access_token and self._affiliate_tag)

    def get_status(self) -> ProviderStatus:
        missing: list[str] = []
        if not self._access_token:
            missing.append("MELI_ACCESS_TOKEN obtido via OAuth oficial do Mercado Livre Developers.")
        if not self._affiliate_tag:
            missing.append("MELI_AFFILIATE_TAG do Programa de Afiliados do Mercado Livre.")

        return ProviderStatus(
            source_name=self.source_name,
            display_name=self.display_name,
            enabled=len(missing) == 0,
            missing_requirements=tuple(missing),
            notes="Utiliza exclusivamente a API oficial do Mercado Livre com autenticação OAuth.",
        )

    async def fetch_offers(self, limit: int = 10) -> list[Product]:
        status = self.get_status()
        if not status.enabled:
            logger.info(
                "Provedor Mercado Livre desativado. Pendências: %s",
                "; ".join(status.missing_requirements),
            )
            return []

        logger.warning(
            "Credenciais do Mercado Livre detectadas, mas a consulta oficial ainda não foi ativada."
        )
        return []

    async def build_affiliate_url(self, product_url: str) -> str | None:
        if not self.is_ready():
            return None
        return None
