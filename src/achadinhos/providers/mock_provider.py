"""Provedor fictício exclusivo para o modo de testes."""

from __future__ import annotations

from decimal import Decimal
from pathlib import Path

from achadinhos.categories import ProductCategory
from achadinhos.models import Product
from achadinhos.providers.base import OfferProvider, ProviderStatus

DEFAULT_TEST_IMAGE = Path(__file__).resolve().parents[3] / "assets" / "produto_teste.png"


class MockOfferProvider(OfferProvider):
    """Fornece produtos de teste com dados fictícios claramente identificados."""

    def __init__(self, test_image_path: Path | None = None, enabled: bool = True) -> None:
        self._test_image_path = test_image_path or DEFAULT_TEST_IMAGE
        self._enabled = enabled

    @property
    def source_name(self) -> str:
        return "mock_teste"

    @property
    def display_name(self) -> str:
        return "Modo de Teste (Dados Fictícios)"

    def get_status(self) -> ProviderStatus:
        return ProviderStatus(
            source_name=self.source_name,
            display_name=self.display_name,
            enabled=self._enabled,
            missing_requirements=() if self._enabled else ("TEST_MODE=false no .env",),
            notes="Usado apenas para validar publicação e fluxo de fila sem lojas reais.",
        )

    async def fetch_offers(self, limit: int = 10) -> list[Product]:
        if not self._enabled or limit <= 0:
            return []

        test_products = [
            Product(
                external_id="TESTE-001",
                source=self.source_name,
                name="Organizador Multiuso Transparente para Geladeira (EXEMPLO FICTÍCIO)",
                category=ProductCategory.COZINHA.value,
                original_price=Decimal("79.90"),
                previous_price_verified=True,
                price=Decimal("49.90"),
                description=(
                    "Cesto acrílico resistente com alças laterais, ideal para organizar "
                    "frutas, potes e temperos na geladeira ou despensa sem esforço.\n"
                    "(Dados meramente ilustrativos para teste de publicação.)"
                ),
                original_url="https://example.com/achadinhos-teste-organizador-geladeira",
                affiliate_url="https://example.com/achadinhos-teste-organizador-geladeira?ref=teste",
                image_path=self._test_image_path,
                rating=4.8,
                review_count=142,
                in_stock=True,
                is_test=True,
            ),
            Product(
                external_id="TESTE-002",
                source=self.source_name,
                name="Mop Giratório Prático com Balde Inox (EXEMPLO FICTÍCIO)",
                category=ProductCategory.LIMPEZA.value,
                original_price=Decimal("149.90"),
                previous_price_verified=True,
                price=Decimal("99.90"),
                description=(
                    "Sistema de centrifugação leve que evita torcer o pano com as mãos, "
                    "ideal para limpar pisos sem esforço nas costas.\n"
                    "(Dados meramente ilustrativos para teste de publicação.)"
                ),
                original_url="https://example.com/achadinhos-teste-mop-giratorio",
                affiliate_url="https://example.com/achadinhos-teste-mop-giratorio?ref=teste",
                image_path=self._test_image_path,
                rating=4.9,
                review_count=320,
                in_stock=True,
                is_test=True,
            ),
            Product(
                external_id="TESTE-003",
                source=self.source_name,
                name="Kit 3 Caixas Organizadoras Dobráveis com Tampa (EXEMPLO FICTÍCIO)",
                category=ProductCategory.ORGANIZACAO.value,
                original_price=Decimal("89.90"),
                previous_price_verified=True,
                price=Decimal("59.90"),
                description=(
                    "Caixas em tecido respirável com visor frontal para organizar roupas, "
                    "toalhas e cobertores no guarda-roupa com facilidade.\n"
                    "(Dados meramente ilustrativos para teste de publicação.)"
                ),
                original_url="https://example.com/achadinhos-teste-caixas-organizadoras",
                affiliate_url="https://example.com/achadinhos-teste-caixas-organizadoras?ref=teste",
                image_path=self._test_image_path,
                rating=4.7,
                review_count=85,
                in_stock=True,
                is_test=True,
            ),
            Product(
                external_id="TESTE-004",
                source=self.source_name,
                name="Tapete Antiderrapante Macio para Banheiro (EXEMPLO FICTÍCIO)",
                category=ProductCategory.UTILIDADES.value,
                original_price=Decimal("54.90"),
                previous_price_verified=True,
                price=Decimal("34.90"),
                description=(
                    "Base emborrachada antiderrapante para maior segurança ao sair do banho, "
                    "com secagem rápida e toque confortável.\n"
                    "(Dados meramente ilustrativos para teste de publicação.)"
                ),
                original_url="https://example.com/achadinhos-teste-tapete-banheiro",
                affiliate_url="https://example.com/achadinhos-teste-tapete-banheiro?ref=teste",
                image_path=self._test_image_path,
                rating=4.8,
                review_count=210,
                in_stock=True,
                is_test=True,
            ),
            Product(
                external_id="TESTE-005",
                source=self.source_name,
                name="Mangueira Retrátil Flexível 15m com Esguicho (EXEMPLO FICTÍCIO)",
                category=ProductCategory.JARDIM.value,
                original_price=Decimal("119.90"),
                previous_price_verified=True,
                price=Decimal("74.90"),
                description=(
                    "Leve, não dobra e ocupa pouco espaço para guardar; acompanha gatilho "
                    "com 7 tipos de jato para regar plantas e lavar quintal.\n"
                    "(Dados meramente ilustrativos para teste de publicação.)"
                ),
                original_url="https://example.com/achadinhos-teste-mangueira-jardim",
                affiliate_url="https://example.com/achadinhos-teste-mangueira-jardim?ref=teste",
                image_path=self._test_image_path,
                rating=4.6,
                review_count=64,
                in_stock=True,
                is_test=True,
            ),
        ]
        return test_products[:limit]
