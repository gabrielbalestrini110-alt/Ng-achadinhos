"""Cliente do Telegram com verificação de canal e tratamento de erros de conexão."""

from __future__ import annotations

import asyncio
import logging
from datetime import datetime, timezone

from telegram import Bot
from telegram.constants import ParseMode
from telegram.error import BadRequest, Forbidden, NetworkError, RetryAfter, TelegramError, TimedOut
from telegram.request import HTTPXRequest

from achadinhos.formatter import format_product_caption
from achadinhos.models import Product, PublishResult

logger = logging.getLogger(__name__)


class TelegramConnectionError(RuntimeError):
    """Erro de conexão ou autenticação ao se comunicar com o Telegram."""


class TelegramPublishError(RuntimeError):
    """Erro ao publicar uma oferta no canal do Telegram."""


class TelegramPublisher:
    """Responsável por validar a conexão e publicar produtos no canal."""

    def __init__(
        self,
        bot_token: str,
        channel_id: str,
        timeout_seconds: float = 20.0,
        max_retries: int = 3,
    ) -> None:
        self._bot_token = bot_token
        self._channel_id = channel_id
        self._timeout_seconds = timeout_seconds
        self._max_retries = max(1, max_retries)

    def _create_bot(self) -> Bot:
        """Cria uma instância de Bot com cliente HTTP vinculado ao event loop atual."""
        request = HTTPXRequest(
            connect_timeout=self._timeout_seconds,
            read_timeout=self._timeout_seconds,
            write_timeout=self._timeout_seconds,
            pool_timeout=self._timeout_seconds,
        )
        return Bot(token=self._bot_token, request=request)

    async def verify_connection(self) -> str:
        """Valida o token do bot e verifica acesso ao canal configurado.

        Retorna o @username do bot em caso de sucesso.
        """
        try:
            async with self._create_bot() as bot:
                me = await bot.get_me()
                chat = await bot.get_chat(chat_id=self._channel_id)
                logger.info(
                    "Conexão validada: bot @%s conectado ao canal '%s'.",
                    me.username,
                    chat.title or self._channel_id,
                )
                return me.username or str(me.id)
        except (TimedOut, NetworkError) as exc:
            logger.error("Erro de rede ao conectar no Telegram: %s", exc)
            raise TelegramConnectionError(
                "Não foi possível conectar aos servidores do Telegram. "
                "Verifique sua internet ou tente novamente em instantes."
            ) from exc
        except Forbidden as exc:
            raise TelegramConnectionError(
                "O bot não tem permissão para acessar o canal. "
                "Confirme se ele foi adicionado como administrador com permissão de postar."
            ) from exc
        except BadRequest as exc:
            raise TelegramConnectionError(
                f"Canal '{self._channel_id}' não encontrado ou inválido: {exc.message}"
            ) from exc
        except TelegramError as exc:
            raise TelegramConnectionError(
                f"Falha ao validar conexão com o Telegram: {exc.message}"
            ) from exc

    async def publish_product(self, product: Product) -> PublishResult:
        """Publica um produto (foto + legenda formatada) com retentativas para falhas de rede."""
        caption = format_product_caption(product)
        last_error: Exception | None = None

        for attempt in range(1, self._max_retries + 1):
            try:
                async with self._create_bot() as bot:
                    message = await self._send_photo(bot, product, caption)
                logger.info(
                    "Produto '%s' publicado com sucesso (message_id=%s).",
                    product.external_id,
                    message.message_id,
                )
                return PublishResult(
                    product=product,
                    telegram_message_id=message.message_id,
                    published_at=datetime.now(timezone.utc),
                )
            except RetryAfter as exc:
                wait_seconds = float(exc.retry_after) + 1.0
                logger.warning(
                    "Limite de requisições do Telegram atingido. Aguardando %.1fs (tentativa %d/%d).",
                    wait_seconds,
                    attempt,
                    self._max_retries,
                )
                last_error = exc
                await asyncio.sleep(wait_seconds)
            except (TimedOut, NetworkError) as exc:
                wait_seconds = float(attempt * 2)
                logger.warning(
                    "Erro de conexão ao enviar para o Telegram (%s: %s). Tentativa %d/%d em %.1fs.",
                    type(exc).__name__,
                    exc,
                    attempt,
                    self._max_retries,
                    wait_seconds,
                )
                last_error = exc
                if attempt < self._max_retries:
                    await asyncio.sleep(wait_seconds)
            except Forbidden as exc:
                raise TelegramPublishError(
                    "Permissão negada ao publicar no canal. "
                    "Verifique se o bot é administrador do canal."
                ) from exc
            except BadRequest as exc:
                raise TelegramPublishError(
                    f"Requisição rejeitada pelo Telegram ao publicar '{product.name}': {exc.message}"
                ) from exc
            except TelegramError as exc:
                raise TelegramPublishError(
                    f"Erro inesperado da API do Telegram: {exc.message}"
                ) from exc

        raise TelegramPublishError(
            f"Falha ao publicar após {self._max_retries} tentativas por erro de conexão."
        ) from last_error

    async def _send_photo(self, bot: Bot, product: Product, caption: str):
        if product.image_path is not None:
            if not product.image_path.is_file():
                raise TelegramPublishError(
                    f"Arquivo de imagem não encontrado: {product.image_path}"
                )
            with product.image_path.open("rb") as photo_file:
                return await bot.send_photo(
                    chat_id=self._channel_id,
                    photo=photo_file,
                    caption=caption,
                    parse_mode=ParseMode.HTML,
                )

        assert product.image_url is not None
        return await bot.send_photo(
            chat_id=self._channel_id,
            photo=product.image_url,
            caption=caption,
            parse_mode=ParseMode.HTML,
        )
