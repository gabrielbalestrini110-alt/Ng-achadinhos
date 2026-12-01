"""Formatação de publicações simples, legíveis e acolhedoras para o Telegram."""

from __future__ import annotations

import html
from decimal import Decimal

from achadinhos.models import Product

TELEGRAM_CAPTION_LIMIT = 1024


def format_brl(value: Decimal) -> str:
    """Formata um valor decimal no padrão monetário brasileiro (ex.: R$ 59,90)."""
    formatted = f"{value:,.2f}".replace(",", "X").replace(".", ",").replace("X", ".")
    return f"R$ {formatted}"


def format_product_caption(product: Product) -> str:
    """Gera a legenda em HTML para publicação no Telegram.

    A estrutura prioriza leitura fácil, frases diretas e espaçamento confortável
    para o público adulto e mais velho.
    """
    lines: list[str] = []

    if product.is_test:
        lines.append("⚠️ <b>[EXEMPLO DE TESTE - PRODUTO FICTÍCIO]</b>")
        lines.append("")

    safe_category = html.escape(product.category)
    safe_name = html.escape(product.name)
    safe_description = html.escape(product.description.strip())
    safe_url = html.escape(product.target_url, quote=True)

    lines.append(f"🏡 <b>{safe_category}</b>")
    lines.append("")
    lines.append(f"<b>{safe_name}</b>")
    lines.append("")

    if product.original_price and product.previous_price_verified and product.original_price > product.price:
        lines.append(f"De: <s>{format_brl(product.original_price)}</s>")
        lines.append(f"💰 <b>Por: {format_brl(product.price)}</b>")
    else:
        lines.append(f"💰 <b>Preço: {format_brl(product.price)}</b>")

    lines.append("")
    lines.append(safe_description)
    lines.append("")
    lines.append(f'👉 <a href="{safe_url}">Ver oferta na loja</a>')

    if product.is_test:
        lines.append("")
        lines.append("<i>Aviso: publicação automática de teste com dados fictícios.</i>")

    caption = "\n".join(lines)
    if len(caption) > TELEGRAM_CAPTION_LIMIT:
        raise ValueError(
            f"Legenda excede o limite de {TELEGRAM_CAPTION_LIMIT} caracteres do Telegram "
            f"({len(caption)} caracteres)."
        )
    return caption
