"""Sistema de avaliação de ofertas sem descontos ou avaliações inventadas."""

from __future__ import annotations

from decimal import Decimal
from typing import Sequence

from achadinhos.categories import ALL_CATEGORIES, classify_category
from achadinhos.models import OfferEvaluation, Product

_UTILITY_KEYWORDS = (
    "organizador",
    "cozinha",
    "limpeza",
    "geladeira",
    "despensa",
    "armário",
    "banheiro",
    "lavanderia",
    "jardim",
    "ferramenta",
    "antiderrapante",
    "prático",
    "resistente",
    "ergonômico",
    "multiuso",
    "fácil",
    "dobrável",
    "térmica",
)


class OfferEvaluator:
    """Calcula pontuação transparente (0 a 100) para produtos descobertos."""

    def __init__(self, min_eligible_score: int = 45) -> None:
        self._min_eligible_score = min_eligible_score

    def evaluate(
        self,
        product: Product,
        price_history: Sequence[Decimal] = (),
    ) -> OfferEvaluation:
        """Avalia um produto com base em preço, histórico, avaliações, utilidade e dados."""
        if not product.in_stock:
            return OfferEvaluation(
                score=0,
                reasons=("Produto indisponível no momento.",),
                verified_discount_pct=0.0,
                is_real_promotion=False,
                eligible=False,
            )

        score = 0
        reasons: list[str] = []
        verified_discount_pct = 0.0
        is_real_promotion = False

        # 1. Preço atual (até 20 pts)
        if product.price <= Decimal("80.00"):
            score += 20
            reasons.append("Preço acessível para compra cotidiana (+20).")
        elif product.price <= Decimal("150.00"):
            score += 16
            reasons.append("Boa faixa de preço para utilidades (+16).")
        elif product.price <= Decimal("300.00"):
            score += 12
            reasons.append("Faixa de preço intermediária (+12).")
        else:
            score += 6
            reasons.append("Preço mais elevado para achadinho (+6).")

        # 2. Histórico de preços e desconto real comprovado (até 30 pts)
        history_pts, pct, real_promo, history_reason = self._evaluate_price_and_discount(
            product=product,
            price_history=price_history,
        )
        score += history_pts
        verified_discount_pct = pct
        is_real_promotion = real_promo
        reasons.append(history_reason)

        # 3. Avaliações e quantidade de avaliações (até 20 pts)
        rating_pts, rating_reason = self._evaluate_ratings(product)
        score += rating_pts
        reasons.append(rating_reason)

        # 4. Utilidade do produto (até 15 pts)
        utility_pts, utility_reason = self._evaluate_utility(product)
        score += utility_pts
        reasons.append(utility_reason)

        # 5. Qualidade das informações (até 15 pts)
        info_pts, info_reason = self._evaluate_info_quality(product)
        score += info_pts
        reasons.append(info_reason)

        final_score = max(0, min(100, score))
        eligible = final_score >= self._min_eligible_score

        return OfferEvaluation(
            score=final_score,
            reasons=tuple(reasons),
            verified_discount_pct=round(verified_discount_pct, 1),
            is_real_promotion=is_real_promotion,
            eligible=eligible,
        )

    def _evaluate_price_and_discount(
        self,
        product: Product,
        price_history: Sequence[Decimal],
    ) -> tuple[int, float, bool, str]:
        if price_history:
            avg_price = sum(price_history, start=Decimal("0")) / Decimal(len(price_history))
            if avg_price > 0 and product.price < avg_price:
                pct = float(((avg_price - product.price) / avg_price) * Decimal("100"))
                if pct >= 20:
                    return (
                        30,
                        pct,
                        True,
                        f"Desconto real comprovado pelo histórico: {pct:.1f}% abaixo da média (+30).",
                    )
                if pct >= 10:
                    return (
                        22,
                        pct,
                        True,
                        f"Desconto real comprovado pelo histórico: {pct:.1f}% abaixo da média (+22).",
                    )
                if pct >= 5:
                    return (
                        15,
                        pct,
                        True,
                        f"Leve queda comprovada no histórico: {pct:.1f}% abaixo da média (+15).",
                    )
                return (10, pct, False, "Preço estável em relação ao histórico (+10).")

            if avg_price > 0 and product.price > avg_price * Decimal("1.05"):
                return (
                    -10,
                    0.0,
                    False,
                    "Preço atual acima da média histórica observada (-10).",
                )
            return (10, 0.0, False, "Preço alinhado ao histórico registrado (+10).")

        if (
            product.previous_price_verified
            and product.original_price is not None
            and product.original_price > product.price
        ):
            pct = float(
                ((product.original_price - product.price) / product.original_price)
                * Decimal("100")
            )
            if pct >= 20:
                return (
                    25,
                    pct,
                    True,
                    f"Desconto comprovado por fonte oficial: {pct:.1f}% (+25).",
                )
            if pct >= 10:
                return (
                    18,
                    pct,
                    True,
                    f"Desconto comprovado por fonte oficial: {pct:.1f}% (+18).",
                )
            if pct >= 5:
                return (
                    12,
                    pct,
                    True,
                    f"Desconto moderado comprovado por fonte oficial: {pct:.1f}% (+12).",
                )

        return (
            0,
            0.0,
            False,
            "Sem histórico ou preço anterior comprovado; não tratado como promoção (+0).",
        )

    def _evaluate_ratings(self, product: Product) -> tuple[int, str]:
        if product.rating is None:
            return (0, "Avaliações não informadas pela fonte (+0).")

        reviews = product.review_count or 0
        if product.rating >= 4.7 and reviews >= 100:
            return (20, f"Excelente avaliação ({product.rating:.1f} em {reviews} avaliações) (+20).")
        if product.rating >= 4.5 and reviews >= 30:
            return (16, f"Ótima avaliação ({product.rating:.1f} em {reviews} avaliações) (+16).")
        if product.rating >= 4.2 and reviews >= 10:
            return (12, f"Boa avaliação ({product.rating:.1f} em {reviews} avaliações) (+12).")
        if product.rating >= 4.0:
            return (8, f"Avaliação positiva ({product.rating:.1f}) (+8).")
        return (2, f"Avaliação média baixa ({product.rating:.1f}) (+2).")

    def _evaluate_utility(self, product: Product) -> tuple[int, str]:
        category = classify_category(product.name, product.description, product.category)
        text = f"{product.name} {product.description}".lower()
        matches = sum(1 for kw in _UTILITY_KEYWORDS if kw in text)
        if matches >= 2:
            return (15, f"Alta utilidade cotidiana em '{category.value}' (+15).")
        return (10, f"Utilidade doméstica compatível com '{category.value}' (+10).")

    def _evaluate_info_quality(self, product: Product) -> tuple[int, str]:
        pts = 0
        if len(product.name.strip()) >= 12:
            pts += 5
        if len(product.description.strip()) >= 30:
            pts += 5
        valid_categories = {cat.value for cat in ALL_CATEGORIES}
        has_image = bool(product.image_url or product.image_path)
        if has_image and product.category in valid_categories:
            pts += 5
        return (pts, f"Qualidade e clareza das informações (+{pts}).")
