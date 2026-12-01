"""Registro central de canais de publicação configurados."""

from __future__ import annotations

from achadinhos.channels.base import ChannelStatus, PublishChannel
from achadinhos.channels.telegram_channel import TelegramChannel
from achadinhos.channels.whatsapp_channel import WhatsAppChannel
from achadinhos.config import Settings


class ChannelRegistry:
    """Gerencia os canais de publicação disponíveis e quais estão ativos."""

    def __init__(self, channels: list[PublishChannel]) -> None:
        self._channels = {ch.channel_name: ch for ch in channels}

    @classmethod
    def from_settings(cls, settings: Settings) -> ChannelRegistry:
        """Instancia os canais respeitando ACTIVE_CHANNELS e flags individuais."""
        active_set = set(settings.active_channels)

        telegram_enabled = settings.telegram_enabled and ("telegram" in active_set)
        whatsapp_enabled = settings.whatsapp_enabled and ("whatsapp" in active_set)

        channels: list[PublishChannel] = [
            TelegramChannel(
                bot_token=settings.telegram_bot_token,
                channel_id=settings.telegram_channel_id,
                timeout_seconds=settings.telegram_timeout_seconds,
                enabled=telegram_enabled,
            ),
            WhatsAppChannel(
                access_token=settings.whatsapp_access_token,
                phone_number_id=settings.whatsapp_phone_number_id,
                target_id=settings.whatsapp_target_id,
                enabled=whatsapp_enabled,
            ),
        ]
        return cls(channels)

    def get(self, channel_name: str) -> PublishChannel | None:
        """Retorna um canal pelo nome identificador."""
        return self._channels.get(channel_name)

    def all_channels(self) -> list[PublishChannel]:
        """Retorna todos os canais registrados."""
        return list(self._channels.values())

    def active_channels(self) -> list[PublishChannel]:
        """Retorna apenas os canais ativos e devidamente configurados."""
        return [ch for ch in self._channels.values() if ch.get_status().enabled]

    def list_statuses(self) -> list[ChannelStatus]:
        """Retorna o status detalhado de cada canal."""
        return [ch.get_status() for ch in self._channels.values()]
