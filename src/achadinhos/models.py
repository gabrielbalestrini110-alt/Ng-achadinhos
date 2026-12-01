"""Modelos de domínio para produtos, descoberta, avaliação e publicação."""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime
from decimal import Decimal
from enum import StrEnum
from pathlib import Path

from achadinhos.categories import ProductCategory


class ProductStatus(StrEnum):
    """Status do produto na fila de aprovação."""

    PENDING = "pending"
    APPROVED = "approved"
    REJECTED = "rejected"
    PUBLISHED = "published"


@dataclass(frozen=True, slots=True)
class Product:
    """Representa um produto descoberto ou elegível para publicação."""

    external_id: str
    source: str
    name: str
    price: Decimal
    description: str
    original_url: str = ""
    affiliate_url: str | None = None
    category: str = ProductCategory.UTILIDADES.value
    original_price: Decimal | None = None
    previous_price_verified: bool = False
    image_url: str | None = None
    image_path: Path | None = None
    rating: float | None = None
    review_count: int | None = None
    in_stock: bool = True
    is_test: bool = False

    def __post_init__(self) -> None:
        if not self.external_id.strip():
            raise ValueError("external_id não pode ser vazio.")
        if not self.source.strip():
            raise ValueError("source não pode ser vazio.")
        if not self.name.strip():
            raise ValueError("name não pode ser vazio.")
        if self.price <= 0:
            raise ValueError("price deve ser maior que zero.")
        if not self.original_url.strip() and not (self.affiliate_url and self.affiliate_url.strip()):
            raise ValueError("Informe original_url ou affiliate_url para o produto.")
        if not self.image_url and not self.image_path:
            raise ValueError("Informe image_url ou image_path para a foto do produto.")

    @property
    def target_url(self) -> str:
        """Retorna o link de afiliado se disponível; caso contrário, o link original."""
        if self.affiliate_url and self.affiliate_url.strip():
            return self.affiliate_url
        return self.original_url

    @property
    def has_valid_affiliate_link(self) -> bool:
        """Indica se o produto possui link de afiliado configurado."""
        return bool(self.affiliate_url and self.affiliate_url.strip())


@dataclass(frozen=True, slots=True)
class OfferEvaluation:
    """Resultado da avaliação automática de qualidade de uma oferta."""

    score: int
    reasons: tuple[str, ...] = field(default_factory=tuple)
    verified_discount_pct: float = 0.0
    is_real_promotion: bool = False
    eligible: bool = True


@dataclass(frozen=True, slots=True)
class DiscoveredProductRecord:
    """Registro persistido de um produto descoberto no SQLite."""

    id: int
    source: str
    external_id: str
    name: str
    description: str
    current_price: Decimal
    previous_price: Decimal | None
    previous_price_verified: bool
    image_url: str | None
    image_path: str | None
    original_url: str
    affiliate_url: str | None
    category: str
    quality_score: int
    score_details: tuple[str, ...]
    rating: float | None
    review_count: int | None
    in_stock: bool
    status: ProductStatus
    is_test: bool
    created_at: str
    last_checked_at: str

    def to_product(self) -> Product:
        """Converte o registro do banco de volta para o modelo de domínio."""
        return Product(
            external_id=self.external_id,
            source=self.source,
            name=self.name,
            price=self.current_price,
            description=self.description,
            original_url=self.original_url,
            affiliate_url=self.affiliate_url,
            category=self.category,
            original_price=self.previous_price,
            previous_price_verified=self.previous_price_verified,
            image_url=self.image_url,
            image_path=Path(self.image_path) if self.image_path else None,
            rating=self.rating,
            review_count=self.review_count,
            in_stock=self.in_stock,
            is_test=self.is_test,
        )


@dataclass(frozen=True, slots=True)
class PublishResult:
    """Resultado de uma tentativa de publicação em um canal."""

    product: Product
    published_at: datetime
    channel: str = "telegram"
    external_message_id: str = ""
    telegram_message_id: int | None = None

    def __post_init__(self) -> None:
        if not self.external_message_id and self.telegram_message_id is not None:
            object.__setattr__(self, "external_message_id", str(self.telegram_message_id))
