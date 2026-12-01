"""Categorias oficiais de produtos do Achadinhos para Casa."""

from __future__ import annotations

from enum import StrEnum


class ProductCategory(StrEnum):
    """Categorias prioritárias voltadas ao cotidiano doméstico."""

    COZINHA = "Cozinha e utensílios"
    ORGANIZACAO = "Organização doméstica"
    LIMPEZA = "Limpeza"
    DECORACAO = "Decoração"
    UTILIDADES = "Utilidades para casa"
    JARDIM = "Jardim e ferramentas domésticas"


ALL_CATEGORIES: tuple[ProductCategory, ...] = tuple(ProductCategory)

_CATEGORY_KEYWORDS: tuple[tuple[ProductCategory, tuple[str, ...]], ...] = (
    (
        ProductCategory.COZINHA,
        (
            "cozinha",
            "panela",
            "frigideira",
            "pote",
            "talher",
            "escorredor",
            "forma",
            "garrafa térmica",
            "chaleira",
            "cafeteira",
            "liquidificador",
            "geladeira",
            "utensílio",
        ),
    ),
    (
        ProductCategory.ORGANIZACAO,
        (
            "organizador",
            "organização",
            "cabide",
            "cesto",
            "caixa organizadora",
            "sapateira",
            "prateleira",
            "gaveta",
            "armário",
            "porta-tempero",
            "suporte",
        ),
    ),
    (
        ProductCategory.LIMPEZA,
        (
            "limpeza",
            "mop",
            "esfregão",
            "vassoura",
            "rodo",
            "aspirador",
            "pano",
            "lixeira",
            "lavanderia",
            "sabão",
            "desinfetante",
        ),
    ),
    (
        ProductCategory.DECORACAO,
        (
            "decoração",
            "quadro",
            "vaso",
            "luminária",
            "abajur",
            "tapete",
            "cortina",
            "almofada",
            "relógio de parede",
            "espelho",
        ),
    ),
    (
        ProductCategory.JARDIM,
        (
            "jardim",
            "jardinagem",
            "mangueira",
            "regador",
            "ferramenta",
            "parafusadeira",
            "chave de fenda",
            "alicate",
            "trena",
            "planta",
            "horta",
        ),
    ),
    (
        ProductCategory.UTILIDADES,
        (
            "casa",
            "banheiro",
            "toalha",
            "chuveiro",
            "extensão",
            "lâmpada",
            "escada",
            "varal",
            "utilidade",
        ),
    ),
)


def classify_category(
    name: str,
    description: str = "",
    hint: str | ProductCategory | None = None,
) -> ProductCategory:
    """Classifica um produto em uma das categorias oficiais do projeto."""
    if isinstance(hint, ProductCategory):
        return hint

    if isinstance(hint, str) and hint.strip():
        normalized_hint = hint.strip().lower()
        for category in ALL_CATEGORIES:
            if category.value.lower() == normalized_hint:
                return category

    text = f"{name} {description} {hint or ''}".lower()
    for category, keywords in _CATEGORY_KEYWORDS:
        if any(keyword in text for keyword in keywords):
            return category

    return ProductCategory.UTILIDADES
