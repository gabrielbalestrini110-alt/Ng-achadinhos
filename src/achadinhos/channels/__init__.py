"""Pacote de canais de publicação independentes (Telegram, futuro WhatsApp, etc.)."""

from achadinhos.channels.base import ChannelNotReadyError, ChannelStatus, PublishChannel
from achadinhos.channels.registry import ChannelRegistry
from achadinhos.channels.telegram_channel import TelegramChannel
from achadinhos.channels.whatsapp_channel import WhatsAppChannel

__all__ = [
    "ChannelNotReadyError",
    "ChannelRegistry",
    "ChannelStatus",
    "PublishChannel",
    "TelegramChannel",
    "WhatsAppChannel",
]
