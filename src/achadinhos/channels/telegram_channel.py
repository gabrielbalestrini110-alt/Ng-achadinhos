"""Adaptador do canal Telegram implementando a interface PublishChannel."""

from __future__ import annotations

from achadinhos.channels.base import ChannelNotReadyError, ChannelStatus, PublishChannel
from achadinhos.models import Product, PublishResult
from achadinhos.telegram_client import TelegramPublisher


class TelegramChannel(PublishChannel):
    """Canal de publicação para Telegram usando o TelegramPublisher existente."""

    def __init__(
        self,
        bot_token: str,
        channel_id: str,
        timeout_seconds: float = 20.0,
        enabled: bool = True,
        publisher: TelegramPublisher | None = None,
    ) -> None:
        self._bot_token = bot_token.strip()
        self._target_channel_id = channel_id.strip()
        self._enabled = enabled
        self._publisher = publisher or TelegramPublisher(
            bot_token=self._bot_token,
            channel_id=self._target_channel_id,
            timeout_seconds=timeout_seconds,
        )

    @property
    def channel_name(self) -> str:
        return "telegram"

    @property
    def display_name(self) -> str:
        return "Telegram"

    def get_status(self) -> ChannelStatus:
        missing: list[str] = []
        if not self._bot_token:
            missing.append("TELEGRAM_BOT_TOKEN não configurado no .env.")
        if not self._target_channel_id:
            missing.append("TELEGRAM_CHANNEL_ID não configurado no .env.")
        if not self._enabled:
            missing.append("Canal desativado na configuração (TELEGRAM_ENABLED=false ou fora de ACTIVE_CHANNELS).")

        configured = bool(self._bot_token and self._target_channel_id)
        return ChannelStatus(
            channel_name=self.channel_name,
            display_name=self.display_name,
            enabled=self._enabled and configured,
            configured=configured,
            missing_requirements=tuple(missing),
            notes="Canal principal ativo via Telegram Bot API.",
        )

    async def verify_connection(self) -> str:
        status = self.get_status()
        if not status.enabled:
            raise ChannelNotReadyError("; ".join(status.missing_requirements))
        return await self._publisher.verify_connection()

    async def publish(self, product: Product) -> PublishResult:
        status = self.get_status()
        if not status.enabled:
            raise ChannelNotReadyError("; ".join(status.missing_requirements))
        result = await self._publisher.publish_product(product)
        return PublishResult(
            product=result.product,
            external_message_id=str(result.telegram_message_id),
            telegram_message_id=result.telegram_message_id,
            channel=self.channel_name,
            published_at=result.published_at,
        )
