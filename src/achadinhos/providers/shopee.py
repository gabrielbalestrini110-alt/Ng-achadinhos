"""Estrutura preparada para a integração oficial com a Shopee Affiliate Open Platform."""

from __future__ import annotations

import logging

from achadinhos.models import Product
from achadinhos.providers.base import AffiliateLinkBuilder, OfferProvider, ProviderStatus

logger = logging.getLogger(__name__)


class ShopeeOfferProvider(OfferProvider, AffiliateLinkBuilder):
    """Provedor oficial da Shopee (desativado até aprovação e configuração das chaves)."""

    def __init__(
        self,
        app_id: str = "",
        app_secret: str = "",
        affiliate_approved: bool = False,
    ) -> None:
        self._app_id = app_id.strip()
        self._app_secret = app_secret.strip()
        self._affiliate_approved = affiliate_approved

    @property
    def source_name(self) -> str:
        return "shopee"

    @property
    def display_name(self) -> str:
        return "Shopee (Open Platform Afiliados)"

    def is_ready(self) -> bool:
        return bool(self._affiliate_approved and self._app_id and self._app_secret)

    def get_status(self) -> ProviderStatus:
        missing: list[str] = []
        if not self._affiliate_approved:
            missing.append("Aprovação no Programa de Afiliados da Shopee (SHOPEE_AFFILIATE_APPROVED=true).")
        if not self._app_id:
            missing.append("SHOPEE_APP_ID obtido no painel Open Platform da Shopee após aprovação.")
        if not self._app_secret:
            missing.append("SHOPEE_APP_SECRET obtido no painel Open Platform da Shopee após aprovação.")

        return ProviderStatus(
            source_name=self.source_name,
            display_name=self.display_name,
            enabled=len(missing) == 0,
            missing_requirements=tuple(missing),
            notes=(
                "Integração oficial via Shopee Affiliate Open Platform (API GraphQL autenticada). "
                "Mantida desativada enquanto o cadastro aguarda aprovação."
            ),
        )

    async def fetch_offers(self, limit: int = 10) -> list[Product]:
        status = self.get_status()
        if not status.enabled:
            logger.info(
                "Provedor Shopee desativado. Pendências: %s",
                "; ".join(status.missing_requirements),
            )
            return []

        # Quando aprovado e com credenciais válidas, implementar aqui a consulta oficial
        # autenticada na Shopee Affiliate Open Platform dentro do escopo autorizado.
        logger.warning(
            "Credenciais da Shopee configuradas, mas a chamada à API oficial ainda "
            "precisa ser habilitada após validação das permissões da conta aprovada."
        )
        return []

    async def build_affiliate_url(self, product_url: str) -> str | None:
        if not self.is_ready():
            return None
        return None
