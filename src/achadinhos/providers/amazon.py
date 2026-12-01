"""Estrutura preparada para a integração oficial com a Amazon Associados (PA-API 5.0)."""

from __future__ import annotations

import logging

from achadinhos.models import Product
from achadinhos.providers.base import AffiliateLinkBuilder, OfferProvider, ProviderStatus

logger = logging.getLogger(__name__)


class AmazonOfferProvider(OfferProvider, AffiliateLinkBuilder):
    """Provedor oficial da Amazon Brasil (desativado sem credenciais PA-API 5.0)."""

    def __init__(
        self,
        access_key: str = "",
        secret_key: str = "",
        partner_tag: str = "",
    ) -> None:
        self._access_key = access_key.strip()
        self._secret_key = secret_key.strip()
        self._partner_tag = partner_tag.strip()

    @property
    def source_name(self) -> str:
        return "amazon"

    @property
    def display_name(self) -> str:
        return "Amazon Brasil (Associados / PA-API)"

    def is_ready(self) -> bool:
        return bool(self._access_key and self._secret_key and self._partner_tag)

    def get_status(self) -> ProviderStatus:
        missing: list[str] = []
        if not self._partner_tag:
            missing.append("AMAZON_PARTNER_TAG (tag de associado ativa no Amazon Associados BR).")
        if not self._access_key:
            missing.append("AMAZON_ACCESS_KEY da Product Advertising API 5.0.")
        if not self._secret_key:
            missing.append("AMAZON_SECRET_KEY da Product Advertising API 5.0.")

        return ProviderStatus(
            source_name=self.source_name,
            display_name=self.display_name,
            enabled=len(missing) == 0,
            missing_requirements=tuple(missing),
            notes="Requer conta aprovada no Amazon Associados e acesso liberado à PA-API 5.0.",
        )

    async def fetch_offers(self, limit: int = 10) -> list[Product]:
        status = self.get_status()
        if not status.enabled:
            logger.info(
                "Provedor Amazon desativado. Pendências: %s",
                "; ".join(status.missing_requirements),
            )
            return []

        logger.warning(
            "Credenciais Amazon detectadas, mas a consulta PA-API 5.0 ainda não foi ativada."
        )
        return []

    async def build_affiliate_url(self, product_url: str) -> str | None:
        if not self.is_ready():
            return None
        return None
