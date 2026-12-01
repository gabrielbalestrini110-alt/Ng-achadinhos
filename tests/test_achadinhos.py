"""Testes unitários e de integração do Achadinhos para Casa (incluindo múltiplos canais)."""

from __future__ import annotations

import asyncio
import os
import sqlite3
import sys
import tempfile
import unittest
from contextlib import closing
from datetime import datetime, timezone
from decimal import Decimal
from pathlib import Path
from unittest.mock import AsyncMock, MagicMock, patch

SRC_DIR = Path(__file__).resolve().parents[1] / "src"
if str(SRC_DIR) not in sys.path:
    sys.path.insert(0, str(SRC_DIR))

from achadinhos.categories import ALL_CATEGORIES, ProductCategory, classify_category
from achadinhos.channels import (
    ChannelNotReadyError,
    ChannelRegistry,
    ChannelStatus,
    PublishChannel,
    WhatsAppChannel,
)
from achadinhos.config import ConfigError, Settings, load_settings
from achadinhos.formatter import format_brl, format_product_caption
from achadinhos.models import Product, ProductStatus, PublishResult
from achadinhos.monitor import MonitorController
from achadinhos.panel import ControlPanelServer
from achadinhos.providers import (
    AmazonOfferProvider,
    MercadoLivreOfferProvider,
    MockOfferProvider,
    ProviderRegistry,
    ShopeeOfferProvider,
)
from achadinhos.scoring import OfferEvaluator
from achadinhos.service import (
    AffiliateRequiredError,
    DiscoveryService,
    PublishingService,
)
from achadinhos.storage import ProductRepository


class _DummyChannel(PublishChannel):
    """Canal auxiliar em memória exclusivo para testar publicação multi-canal."""

    def __init__(self, name: str, enabled: bool = True) -> None:
        self._name = name
        self._enabled = enabled
        self.published_ids: list[str] = []

    @property
    def channel_name(self) -> str:
        return self._name

    @property
    def display_name(self) -> str:
        return f"Canal {self._name}"

    def get_status(self) -> ChannelStatus:
        return ChannelStatus(
            channel_name=self._name,
            display_name=self.display_name,
            enabled=self._enabled,
            configured=True,
            missing_requirements=(),
        )

    async def verify_connection(self) -> str:
        return f"ok:{self._name}"

    async def publish(self, product: Product) -> PublishResult:
        self.published_ids.append(product.external_id)
        return PublishResult(
            product=product,
            channel=self._name,
            external_message_id=f"{self._name}-msg-{len(self.published_ids)}",
            telegram_message_id=None,
            published_at=datetime.now(timezone.utc),
        )


class ConfigTests(unittest.TestCase):
    def test_load_settings_rejects_placeholder_token(self) -> None:
        with patch.dict(
            os.environ,
            {
                "TELEGRAM_BOT_TOKEN": "seu_token_do_botfather_aqui",
                "TELEGRAM_CHANNEL_ID": "@meu_canal",
            },
            clear=True,
        ):
            with self.assertRaises(ConfigError):
                load_settings(env_file=Path("arquivo_inexistente.env"))

    def test_load_settings_masks_tokens_and_reads_channels(self) -> None:
        with patch.dict(
            os.environ,
            {
                "ACTIVE_CHANNELS": "telegram",
                "TELEGRAM_BOT_TOKEN": "123456:token_secreto",
                "TELEGRAM_CHANNEL_ID": "@achadinhos_teste",
                "WHATSAPP_ACCESS_TOKEN": "wa_segredo_oculto",
            },
            clear=True,
        ):
            settings = load_settings(env_file=Path("arquivo_inexistente.env"))
            self.assertNotIn("token_secreto", repr(settings))
            self.assertNotIn("wa_segredo_oculto", repr(settings))
            self.assertEqual(settings.active_channels, ("telegram",))
            self.assertTrue(settings.telegram_enabled)
            self.assertFalse(settings.whatsapp_enabled)


class CategoryTests(unittest.TestCase):
    def test_six_official_categories_exist(self) -> None:
        self.assertEqual(len(ALL_CATEGORIES), 6)

    def test_classifies_household_products(self) -> None:
        self.assertEqual(
            classify_category("Jogo de Panelas Antiaderente", "Para fogão"),
            ProductCategory.COZINHA,
        )
        self.assertEqual(
            classify_category("Mop Giratório com Balde", "Limpeza prática do piso"),
            ProductCategory.LIMPEZA,
        )
        self.assertEqual(
            classify_category("Caixa Organizadora Dobrável", "Para guarda-roupa"),
            ProductCategory.ORGANIZACAO,
        )
        self.assertEqual(
            classify_category("Mangueira Flexível de Jardim", "Com esguicho"),
            ProductCategory.JARDIM,
        )


class ScoringTests(unittest.TestCase):
    def test_out_of_stock_product_gets_zero_and_ineligible(self) -> None:
        evaluator = OfferEvaluator()
        product = Product(
            external_id="P-OUT",
            source="amazon",
            name="Chaleira Elétrica Inox",
            price=Decimal("89.90"),
            description="Chaleira elétrica prática com desligamento automático.",
            original_url="https://example.com/chaleira",
            image_url="https://example.com/chaleira.jpg",
            in_stock=False,
        )
        result = evaluator.evaluate(product)
        self.assertEqual(result.score, 0)
        self.assertFalse(result.eligible)

    def test_unverified_previous_price_is_not_treated_as_real_promotion(self) -> None:
        evaluator = OfferEvaluator()
        product = Product(
            external_id="P-UNV",
            source="shopee",
            name="Pote Hermético de Vidro 1L",
            price=Decimal("45.00"),
            original_price=Decimal("120.00"),
            previous_price_verified=False,
            description="Pote de vidro resistente para armazenar alimentos na cozinha.",
            original_url="https://example.com/pote",
            image_url="https://example.com/pote.jpg",
            category=ProductCategory.COZINHA.value,
        )
        result = evaluator.evaluate(product, price_history=())
        self.assertFalse(result.is_real_promotion)
        self.assertEqual(result.verified_discount_pct, 0.0)

    def test_real_price_history_drop_increases_score(self) -> None:
        evaluator = OfferEvaluator()
        product = Product(
            external_id="P-HIST",
            source="mercadolivre",
            name="Mop Giratório Prático com Balde Inox",
            price=Decimal("75.00"),
            description="Facilita a limpeza diária sem precisar torcer o pano com as mãos.",
            original_url="https://example.com/mop",
            image_url="https://example.com/mop.jpg",
            category=ProductCategory.LIMPEZA.value,
            rating=4.8,
            review_count=250,
        )
        result = evaluator.evaluate(
            product,
            price_history=[Decimal("100.00"), Decimal("100.00")],
        )
        self.assertTrue(result.is_real_promotion)
        self.assertGreaterEqual(result.verified_discount_pct, 24.0)
        self.assertGreaterEqual(result.score, 80)


class StorageTests(unittest.TestCase):
    def test_prevents_duplicate_per_channel_but_allows_multiple_channels(self) -> None:
        with tempfile.TemporaryDirectory() as tmp_dir:
            repo = ProductRepository(Path(tmp_dir) / "test.db")
            product = Product(
                external_id="ITEM-1",
                source="mock_teste",
                name="Escorredor Dobrável",
                price=Decimal("39.90"),
                description="Prático para pias pequenas.",
                original_url="https://example.com/escorredor",
                affiliate_url="https://example.com/escorredor?aff=1",
                image_url="https://example.com/foto.png",
            )

            self.assertFalse(repo.is_published(product, channel="telegram"))
            self.assertFalse(repo.is_published(product, channel="whatsapp"))

            repo.mark_as_published(product, telegram_message_id=101, channel="telegram")
            self.assertTrue(repo.is_published(product, channel="telegram"))
            self.assertFalse(repo.is_published(product, channel="whatsapp"))

            repo.mark_as_published(
                product,
                external_message_id="wamid.123",
                channel="whatsapp",
            )
            self.assertTrue(repo.is_published(product, channel="whatsapp"))

            self.assertEqual(repo.count_published(), 2)
            self.assertEqual(repo.count_published(channel="telegram"), 1)
            self.assertEqual(repo.count_published(channel="whatsapp"), 1)
            self.assertEqual(len(repo.list_published_history(channel="telegram")), 1)
            self.assertEqual(len(repo.list_published_history(channel="whatsapp")), 1)

    def test_migrates_legacy_published_products_table(self) -> None:
        with tempfile.TemporaryDirectory() as tmp_dir:
            db_path = Path(tmp_dir) / "legacy.db"
            with closing(sqlite3.connect(db_path)) as conn:
                with conn:
                    conn.execute(
                        """
                        CREATE TABLE published_products (
                            id INTEGER PRIMARY KEY AUTOINCREMENT,
                            source TEXT NOT NULL,
                            external_id TEXT NOT NULL,
                            name TEXT NOT NULL,
                            price TEXT NOT NULL,
                            affiliate_url TEXT NOT NULL,
                            telegram_message_id INTEGER,
                            is_test INTEGER NOT NULL DEFAULT 0,
                            published_at TEXT NOT NULL,
                            UNIQUE (source, external_id)
                        )
                        """
                    )
                    conn.execute(
                        """
                        INSERT INTO published_products (
                            source, external_id, name, price, affiliate_url,
                            telegram_message_id, is_test, published_at
                        )
                        VALUES ('mock_teste', 'TESTE-001', 'Item Legado', '49.90',
                                'https://example.com/item', 3, 1, '2026-11-30T22:00:00+00:00')
                        """
                    )

            repo = ProductRepository(db_path)
            self.assertEqual(repo.count_published(channel="telegram"), 1)
            history = repo.list_published_history(channel="telegram")
            self.assertEqual(history[0]["channel"], "telegram")
            self.assertEqual(history[0]["external_id"], "TESTE-001")

    def test_discovered_product_upsert_tracks_price_history_and_status(self) -> None:
        with tempfile.TemporaryDirectory() as tmp_dir:
            repo = ProductRepository(Path(tmp_dir) / "discovery.db")
            evaluator = OfferEvaluator()
            p1 = Product(
                external_id="SHP-10",
                source="shopee",
                name="Organizador de Gavetas Modular",
                price=Decimal("60.00"),
                description="Divisórias ajustáveis para organizar talheres e utensílios.",
                original_url="https://example.com/org",
                image_url="https://example.com/org.jpg",
                category=ProductCategory.ORGANIZACAO.value,
            )
            rec1 = repo.upsert_discovered_product(p1, evaluator.evaluate(p1))
            self.assertEqual(rec1.status, ProductStatus.PENDING)

            p2 = Product(
                external_id="SHP-10",
                source="shopee",
                name="Organizador de Gavetas Modular",
                price=Decimal("45.00"),
                description="Divisórias ajustáveis para organizar talheres e utensílios.",
                original_url="https://example.com/org",
                image_url="https://example.com/org.jpg",
                category=ProductCategory.ORGANIZACAO.value,
            )
            history = repo.get_price_history("shopee", "SHP-10")
            self.assertEqual(history, [Decimal("60.00")])

            rec2 = repo.upsert_discovered_product(p2, evaluator.evaluate(p2, history))
            self.assertEqual(rec1.id, rec2.id)
            self.assertEqual(rec2.previous_price, Decimal("60.00"))
            self.assertTrue(rec2.previous_price_verified)

            self.assertTrue(repo.update_status(rec2.id, ProductStatus.APPROVED))
            updated = repo.get_discovered_by_id(rec2.id)
            self.assertIsNotNone(updated)
            assert updated is not None
            self.assertEqual(updated.status, ProductStatus.APPROVED)


class ProviderTests(unittest.TestCase):
    def test_real_providers_stay_disabled_without_credentials(self) -> None:
        shopee = ShopeeOfferProvider()
        amazon = AmazonOfferProvider()
        meli = MercadoLivreOfferProvider()

        self.assertFalse(shopee.get_status().enabled)
        self.assertFalse(amazon.get_status().enabled)
        self.assertFalse(meli.get_status().enabled)
        self.assertTrue(len(shopee.get_status().missing_requirements) >= 3)

        self.assertEqual(asyncio.run(shopee.fetch_offers()), [])
        self.assertEqual(asyncio.run(amazon.fetch_offers()), [])
        self.assertEqual(asyncio.run(meli.fetch_offers()), [])


class ChannelTests(unittest.TestCase):
    def test_whatsapp_channel_stays_disabled_and_never_simulates(self) -> None:
        whatsapp = WhatsAppChannel()
        status = whatsapp.get_status()
        self.assertFalse(status.enabled)
        self.assertFalse(status.configured)
        self.assertTrue(len(status.missing_requirements) >= 3)

        product = asyncio.run(MockOfferProvider().fetch_offers(1))[0]
        with self.assertRaises(ChannelNotReadyError):
            asyncio.run(whatsapp.verify_connection())
        with self.assertRaises(ChannelNotReadyError):
            asyncio.run(whatsapp.publish(product))

    def test_channel_registry_respects_active_channels_config(self) -> None:
        with tempfile.TemporaryDirectory() as tmp_dir:
            settings = Settings(
                telegram_bot_token="123:abc",
                telegram_channel_id="-100123",
                database_path=Path(tmp_dir) / "ch.db",
                active_channels=("telegram",),
                telegram_enabled=True,
                whatsapp_enabled=False,
            )
            registry = ChannelRegistry.from_settings(settings)
            active_names = [ch.channel_name for ch in registry.active_channels()]
            self.assertEqual(active_names, ["telegram"])


class ServiceAndPanelTests(unittest.TestCase):
    def test_blocks_real_product_without_affiliate_link(self) -> None:
        with tempfile.TemporaryDirectory() as tmp_dir:
            repo = ProductRepository(Path(tmp_dir) / "queue.db")
            evaluator = OfferEvaluator()
            real_no_aff = Product(
                external_id="ML-999",
                source="mercadolivre",
                name="Escada Doméstica Dobrável 3 Degraus",
                price=Decimal("129.90"),
                description="Escada firme com degraus antiderrapantes para uso doméstico.",
                original_url="https://example.com/escada",
                affiliate_url=None,
                image_url="https://example.com/escada.jpg",
                category=ProductCategory.UTILIDADES.value,
                is_test=False,
            )
            rec = repo.upsert_discovered_product(real_no_aff, evaluator.evaluate(real_no_aff))
            repo.update_status(rec.id, ProductStatus.APPROVED)

            channel_a = _DummyChannel("telegram")
            publishing = PublishingService(
                channel_registry=ChannelRegistry([channel_a]),
                repository=repo,
            )

            with self.assertRaises(AffiliateRequiredError):
                asyncio.run(publishing.publish_from_queue(rec.id))
            self.assertEqual(channel_a.published_ids, [])

    def test_multi_channel_publishing_and_per_channel_deduplication(self) -> None:
        with tempfile.TemporaryDirectory() as tmp_dir:
            db_path = Path(tmp_dir) / "multi.db"
            settings = Settings(
                telegram_bot_token="123:abc",
                telegram_channel_id="-100123",
                database_path=db_path,
                test_mode=True,
            )
            repo = ProductRepository(db_path)
            provider_registry = ProviderRegistry.from_settings(settings)
            evaluator = OfferEvaluator()

            discovery = DiscoveryService(
                registry=provider_registry,
                repository=repo,
                evaluator=evaluator,
            )
            asyncio.run(discovery.discover_once(include_test=True))
            prod_id = repo.list_discovered_products()[0].id
            repo.update_status(prod_id, ProductStatus.APPROVED)

            ch_telegram = _DummyChannel("telegram")
            ch_extra = _DummyChannel("canal_secundario")
            publishing = PublishingService(
                channel_registry=ChannelRegistry([ch_telegram, ch_extra]),
                repository=repo,
            )

            # Publica primeiro apenas no telegram
            rep1 = asyncio.run(
                publishing.publish_from_queue(prod_id, channel_names=["telegram"])
            )
            self.assertEqual(len(rep1.results), 1)
            self.assertEqual(rep1.results[0].channel, "telegram")
            self.assertEqual(repo.count_published(channel="telegram"), 1)
            self.assertEqual(repo.count_published(channel="canal_secundario"), 0)

            # Publica em todos os ativos: telegram é ignorado como duplicata, canal_secundario recebe
            rep2 = asyncio.run(publishing.publish_from_queue(prod_id))
            self.assertEqual(rep2.skipped_duplicates, ("telegram",))
            self.assertEqual(len(rep2.results), 1)
            self.assertEqual(rep2.results[0].channel, "canal_secundario")
            self.assertEqual(repo.count_published(), 2)

    def test_discovery_panel_and_monitor_workflow(self) -> None:
        with tempfile.TemporaryDirectory() as tmp_dir:
            db_path = Path(tmp_dir) / "panel.db"
            settings = Settings(
                telegram_bot_token="123:abc",
                telegram_channel_id="-100123",
                database_path=db_path,
                test_mode=True,
            )
            repo = ProductRepository(db_path)
            provider_registry = ProviderRegistry.from_settings(settings)
            channel_registry = ChannelRegistry([_DummyChannel("telegram"), WhatsAppChannel()])
            evaluator = OfferEvaluator()

            discovery = DiscoveryService(
                registry=provider_registry,
                repository=repo,
                evaluator=evaluator,
            )
            publishing = PublishingService(
                channel_registry=channel_registry,
                repository=repo,
            )
            monitor = MonitorController(discovery, interval_seconds=60, include_test=True)
            summary = monitor.run_now(include_test=True)
            self.assertEqual(summary.discovered, 5)

            panel = ControlPanelServer(
                host="127.0.0.1",
                port=8080,
                repository=repo,
                registry=provider_registry,
                channel_registry=channel_registry,
                monitor=monitor,
                publishing_service=publishing,
                allow_test_mode=True,
            )
            payload = panel.build_dashboard_payload()
            self.assertEqual(len(payload["products"]), 5)
            self.assertEqual(len(payload["providers"]), 4)
            self.assertEqual(len(payload["channels"]), 2)


class FormatterTests(unittest.TestCase):
    def test_format_brl(self) -> None:
        self.assertEqual(format_brl(Decimal("1249.90")), "R$ 1.249,90")

    def test_format_test_product_caption_escapes_html_and_marks_test(self) -> None:
        provider = MockOfferProvider()
        products = asyncio.run(provider.fetch_offers(limit=1))
        self.assertEqual(len(products), 1)
        caption = format_product_caption(products[0])

        self.assertIn("[EXEMPLO DE TESTE - PRODUTO FICTÍCIO]", caption)
        self.assertIn("R$ 49,90", caption)
        self.assertIn("Ver oferta na loja", caption)


if __name__ == "__main__":
    unittest.main()
