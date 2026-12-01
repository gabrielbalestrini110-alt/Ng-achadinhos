"""Persistência em SQLite para descoberta, histórico de preços e publicações por canal."""

from __future__ import annotations

import json
import sqlite3
from contextlib import closing
from datetime import datetime, timezone
from decimal import Decimal
from pathlib import Path

from achadinhos.models import (
    DiscoveredProductRecord,
    OfferEvaluation,
    Product,
    ProductStatus,
)


class ProductRepository:
    """Repositório SQLite para produtos descobertos, histórico de preços e publicações por canal."""

    def __init__(self, db_path: Path) -> None:
        self._db_path = db_path
        if str(db_path) != ":memory:":
            db_path.parent.mkdir(parents=True, exist_ok=True)
        self._init_schema()

    def _connect(self) -> sqlite3.Connection:
        conn = sqlite3.connect(self._db_path)
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA foreign_keys = ON")
        return conn

    def _init_schema(self) -> None:
        with closing(self._connect()) as conn:
            with conn:
                self._ensure_published_products_table(conn)
                conn.execute(
                    """
                    CREATE TABLE IF NOT EXISTS discovered_products (
                        id INTEGER PRIMARY KEY AUTOINCREMENT,
                        source TEXT NOT NULL,
                        external_id TEXT NOT NULL,
                        name TEXT NOT NULL,
                        description TEXT NOT NULL,
                        current_price TEXT NOT NULL,
                        previous_price TEXT,
                        previous_price_verified INTEGER NOT NULL DEFAULT 0,
                        image_url TEXT,
                        image_path TEXT,
                        original_url TEXT NOT NULL,
                        affiliate_url TEXT,
                        category TEXT NOT NULL,
                        quality_score INTEGER NOT NULL DEFAULT 0,
                        score_details TEXT NOT NULL DEFAULT '[]',
                        rating REAL,
                        review_count INTEGER,
                        in_stock INTEGER NOT NULL DEFAULT 1,
                        status TEXT NOT NULL DEFAULT 'pending',
                        is_test INTEGER NOT NULL DEFAULT 0,
                        created_at TEXT NOT NULL,
                        last_checked_at TEXT NOT NULL,
                        UNIQUE (source, external_id)
                    )
                    """
                )
                conn.execute(
                    """
                    CREATE INDEX IF NOT EXISTS idx_discovered_original_url
                    ON discovered_products (original_url)
                    """
                )
                conn.execute(
                    """
                    CREATE INDEX IF NOT EXISTS idx_discovered_status
                    ON discovered_products (status)
                    """
                )
                conn.execute(
                    """
                    CREATE TABLE IF NOT EXISTS price_history (
                        id INTEGER PRIMARY KEY AUTOINCREMENT,
                        product_id INTEGER NOT NULL,
                        price TEXT NOT NULL,
                        recorded_at TEXT NOT NULL,
                        FOREIGN KEY (product_id) REFERENCES discovered_products(id) ON DELETE CASCADE
                    )
                    """
                )

    def _ensure_published_products_table(self, conn: sqlite3.Connection) -> None:
        table_exists = conn.execute(
            "SELECT 1 FROM sqlite_master WHERE type = 'table' AND name = 'published_products'"
        ).fetchone()

        if table_exists is None:
            self._create_published_products_table(conn, "published_products")
        else:
            columns = {
                row["name"]
                for row in conn.execute("PRAGMA table_info(published_products)").fetchall()
            }
            if "channel" not in columns:
                # Migra tabela antiga (Etapa 1/2) preservando registros existentes como 'telegram'
                self._create_published_products_table(conn, "published_products_v2")
                conn.execute(
                    """
                    INSERT INTO published_products_v2 (
                        id, channel, source, external_id, name, price,
                        affiliate_url, telegram_message_id, external_message_id,
                        is_test, published_at
                    )
                    SELECT
                        id,
                        'telegram',
                        source,
                        external_id,
                        name,
                        price,
                        affiliate_url,
                        telegram_message_id,
                        CAST(telegram_message_id AS TEXT),
                        is_test,
                        published_at
                    FROM published_products
                    """
                )
                conn.execute("DROP TABLE published_products")
                conn.execute("ALTER TABLE published_products_v2 RENAME TO published_products")

        conn.execute(
            """
            CREATE INDEX IF NOT EXISTS idx_published_channel_url
            ON published_products (channel, affiliate_url)
            """
        )

    @staticmethod
    def _create_published_products_table(conn: sqlite3.Connection, table_name: str) -> None:
        conn.execute(
            f"""
            CREATE TABLE {table_name} (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                channel TEXT NOT NULL DEFAULT 'telegram',
                source TEXT NOT NULL,
                external_id TEXT NOT NULL,
                name TEXT NOT NULL,
                price TEXT NOT NULL,
                affiliate_url TEXT NOT NULL,
                telegram_message_id INTEGER,
                external_message_id TEXT,
                is_test INTEGER NOT NULL DEFAULT 0,
                published_at TEXT NOT NULL,
                UNIQUE (channel, source, external_id)
            )
            """
        )

    def is_published(self, product: Product, channel: str = "telegram") -> bool:
        """Verifica se o produto já foi publicado no canal informado."""
        target = product.target_url
        with closing(self._connect()) as conn:
            row = conn.execute(
                """
                SELECT 1
                FROM published_products
                WHERE (channel = ? AND source = ? AND external_id = ?)
                   OR (channel = ? AND affiliate_url = ?)
                LIMIT 1
                """,
                (channel, product.source, product.external_id, channel, target),
            ).fetchone()
        return row is not None

    def mark_as_published(
        self,
        product: Product,
        telegram_message_id: int | None = None,
        published_at: datetime | None = None,
        channel: str = "telegram",
        external_message_id: str | None = None,
    ) -> None:
        """Registra o produto como publicado em um canal específico."""
        timestamp = (published_at or datetime.now(timezone.utc)).isoformat()
        resolved_ext_id = external_message_id or (
            str(telegram_message_id) if telegram_message_id is not None else ""
        )
        with closing(self._connect()) as conn:
            with conn:
                conn.execute(
                    """
                    INSERT INTO published_products (
                        channel,
                        source,
                        external_id,
                        name,
                        price,
                        affiliate_url,
                        telegram_message_id,
                        external_message_id,
                        is_test,
                        published_at
                    )
                    VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                    """,
                    (
                        channel,
                        product.source,
                        product.external_id,
                        product.name,
                        f"{product.price:.2f}",
                        product.target_url,
                        telegram_message_id,
                        resolved_ext_id,
                        int(product.is_test),
                        timestamp,
                    ),
                )
                conn.execute(
                    """
                    UPDATE discovered_products
                    SET status = ?, last_checked_at = ?
                    WHERE source = ? AND external_id = ?
                    """,
                    (ProductStatus.PUBLISHED.value, timestamp, product.source, product.external_id),
                )

    def count_published(self, channel: str | None = None) -> int:
        """Retorna o total de publicações registradas (geral ou por canal)."""
        with closing(self._connect()) as conn:
            if channel is not None:
                row = conn.execute(
                    "SELECT COUNT(*) AS total FROM published_products WHERE channel = ?",
                    (channel,),
                ).fetchone()
            else:
                row = conn.execute("SELECT COUNT(*) AS total FROM published_products").fetchone()
        return int(row["total"]) if row else 0

    def list_published_history(
        self,
        limit: int = 50,
        channel: str | None = None,
    ) -> list[dict]:
        """Retorna o histórico de publicações em ordem decrescente (geral ou por canal)."""
        with closing(self._connect()) as conn:
            if channel is not None:
                rows = conn.execute(
                    """
                    SELECT id, channel, source, external_id, name, price, affiliate_url,
                           telegram_message_id, external_message_id, is_test, published_at
                    FROM published_products
                    WHERE channel = ?
                    ORDER BY id DESC
                    LIMIT ?
                    """,
                    (channel, limit),
                ).fetchall()
            else:
                rows = conn.execute(
                    """
                    SELECT id, channel, source, external_id, name, price, affiliate_url,
                           telegram_message_id, external_message_id, is_test, published_at
                    FROM published_products
                    ORDER BY id DESC
                    LIMIT ?
                    """,
                    (limit,),
                ).fetchall()
        return [dict(row) for row in rows]

    def get_price_history(self, source: str, external_id: str) -> list[Decimal]:
        """Retorna os preços históricos registrados para um produto."""
        with closing(self._connect()) as conn:
            rows = conn.execute(
                """
                SELECT ph.price
                FROM price_history ph
                JOIN discovered_products dp ON dp.id = ph.product_id
                WHERE dp.source = ? AND dp.external_id = ?
                ORDER BY ph.id ASC
                """,
                (source, external_id),
            ).fetchall()
        return [Decimal(row["price"]) for row in rows]

    def upsert_discovered_product(
        self,
        product: Product,
        evaluation: OfferEvaluation,
        checked_at: datetime | None = None,
    ) -> DiscoveredProductRecord:
        """Insere ou atualiza um produto descoberto evitando duplicidades e registrando histórico."""
        now_iso = (checked_at or datetime.now(timezone.utc)).isoformat()
        details_json = json.dumps(list(evaluation.reasons), ensure_ascii=False)
        image_path_str = str(product.image_path) if product.image_path else None
        prev_price_str = f"{product.original_price:.2f}" if product.original_price is not None else None

        with closing(self._connect()) as conn:
            with conn:
                existing = conn.execute(
                    """
                    SELECT id, current_price, previous_price, previous_price_verified, status
                    FROM discovered_products
                    WHERE (source = ? AND external_id = ?)
                       OR (original_url != '' AND original_url = ?)
                    LIMIT 1
                    """,
                    (product.source, product.external_id, product.original_url),
                ).fetchone()

                if existing is None:
                    cursor = conn.execute(
                        """
                        INSERT INTO discovered_products (
                            source, external_id, name, description,
                            current_price, previous_price, previous_price_verified,
                            image_url, image_path, original_url, affiliate_url,
                            category, quality_score, score_details,
                            rating, review_count, in_stock, status, is_test,
                            created_at, last_checked_at
                        )
                        VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                        """,
                        (
                            product.source,
                            product.external_id,
                            product.name,
                            product.description,
                            f"{product.price:.2f}",
                            prev_price_str,
                            int(product.previous_price_verified),
                            product.image_url,
                            image_path_str,
                            product.original_url or product.target_url,
                            product.affiliate_url,
                            product.category,
                            evaluation.score,
                            details_json,
                            product.rating,
                            product.review_count,
                            int(product.in_stock),
                            ProductStatus.PENDING.value,
                            int(product.is_test),
                            now_iso,
                            now_iso,
                        ),
                    )
                    product_id = int(cursor.lastrowid)
                else:
                    product_id = int(existing["id"])
                    old_price = Decimal(existing["current_price"])
                    resolved_prev = prev_price_str or existing["previous_price"]
                    resolved_verified = int(
                        product.previous_price_verified or bool(existing["previous_price_verified"])
                    )
                    if old_price != product.price:
                        resolved_prev = f"{old_price:.2f}"
                        resolved_verified = 1

                    conn.execute(
                        """
                        UPDATE discovered_products
                        SET name = ?,
                            description = ?,
                            current_price = ?,
                            previous_price = ?,
                            previous_price_verified = ?,
                            image_url = ?,
                            image_path = ?,
                            affiliate_url = COALESCE(?, affiliate_url),
                            category = ?,
                            quality_score = ?,
                            score_details = ?,
                            rating = ?,
                            review_count = ?,
                            in_stock = ?,
                            last_checked_at = ?
                        WHERE id = ?
                        """,
                        (
                            product.name,
                            product.description,
                            f"{product.price:.2f}",
                            resolved_prev,
                            resolved_verified,
                            product.image_url,
                            image_path_str,
                            product.affiliate_url,
                            product.category,
                            evaluation.score,
                            details_json,
                            product.rating,
                            product.review_count,
                            int(product.in_stock),
                            now_iso,
                            product_id,
                        ),
                    )

                conn.execute(
                    """
                    INSERT INTO price_history (product_id, price, recorded_at)
                    VALUES (?, ?, ?)
                    """,
                    (product_id, f"{product.price:.2f}", now_iso),
                )

                row = conn.execute(
                    "SELECT * FROM discovered_products WHERE id = ?",
                    (product_id,),
                ).fetchone()

        assert row is not None
        return self._row_to_record(row)

    def get_discovered_by_id(self, product_id: int) -> DiscoveredProductRecord | None:
        """Busca um produto descoberto pelo ID interno."""
        with closing(self._connect()) as conn:
            row = conn.execute(
                "SELECT * FROM discovered_products WHERE id = ?",
                (product_id,),
            ).fetchone()
        return self._row_to_record(row) if row else None

    def list_discovered_products(
        self,
        status: ProductStatus | None = None,
        limit: int = 100,
    ) -> list[DiscoveredProductRecord]:
        """Lista produtos descobertos com filtro opcional de status."""
        with closing(self._connect()) as conn:
            if status is not None:
                rows = conn.execute(
                    """
                    SELECT * FROM discovered_products
                    WHERE status = ?
                    ORDER BY quality_score DESC, id DESC
                    LIMIT ?
                    """,
                    (status.value, limit),
                ).fetchall()
            else:
                rows = conn.execute(
                    """
                    SELECT * FROM discovered_products
                    ORDER BY id DESC
                    LIMIT ?
                    """,
                    (limit,),
                ).fetchall()
        return [self._row_to_record(row) for row in rows]

    def update_status(self, product_id: int, status: ProductStatus) -> bool:
        """Atualiza o status de aprovação de um produto descoberto."""
        now_iso = datetime.now(timezone.utc).isoformat()
        with closing(self._connect()) as conn:
            with conn:
                cursor = conn.execute(
                    """
                    UPDATE discovered_products
                    SET status = ?, last_checked_at = ?
                    WHERE id = ?
                    """,
                    (status.value, now_iso, product_id),
                )
        return cursor.rowcount > 0

    def _row_to_record(self, row: sqlite3.Row) -> DiscoveredProductRecord:
        return DiscoveredProductRecord(
            id=int(row["id"]),
            source=row["source"],
            external_id=row["external_id"],
            name=row["name"],
            description=row["description"],
            current_price=Decimal(row["current_price"]),
            previous_price=Decimal(row["previous_price"]) if row["previous_price"] else None,
            previous_price_verified=bool(row["previous_price_verified"]),
            image_url=row["image_url"],
            image_path=row["image_path"],
            original_url=row["original_url"],
            affiliate_url=row["affiliate_url"],
            category=row["category"],
            quality_score=int(row["quality_score"]),
            score_details=tuple(json.loads(row["score_details"] or "[]")),
            rating=float(row["rating"]) if row["rating"] is not None else None,
            review_count=int(row["review_count"]) if row["review_count"] is not None else None,
            in_stock=bool(row["in_stock"]),
            status=ProductStatus(row["status"]),
            is_test=bool(row["is_test"]),
            created_at=row["created_at"],
            last_checked_at=row["last_checked_at"],
        )
