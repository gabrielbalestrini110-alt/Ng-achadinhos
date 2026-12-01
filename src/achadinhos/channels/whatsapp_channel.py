"""Estrutura preparada para futuro envio no WhatsApp via API oficial da Meta."""

from __future__ import annotations

from achadinhos.channels.base import ChannelNotReadyError, ChannelStatus, PublishChannel
from achadinhos.models import Product, PublishResult


class WhatsAppChannel(PublishChannel):
    """Canal WhatsApp (Meta Cloud API) mantido desativado até integração oficial futura."""

    def __init__(
        self,
        access_token: str = "",
        phone_number_id: str = "",
        target_id: str = "",
        enabled: bool = False,
    ) -> None:
        self._access_token = access_token.strip()
        self._phone_number_id = phone_number_id.strip()
        self._target_id = target_id.strip()
        self._enabled = enabled

    @property
    def channel_name(self) -> str:
        return "whatsapp"

    @property
    def display_name(self) -> str:
        return "WhatsApp (API Oficial Meta)"

    def get_status(self) -> ChannelStatus:
        missing: list[str] = []
        if not self._enabled:
            missing.append("Canal desativado (WHATSAPP_ENABLED=false / fora de ACTIVE_CHANNELS).")
        if not self._access_token:
            missing.append("WHATSAPP_ACCESS_TOKEN da Meta Cloud API.")
        if not self._phone_number_id:
            missing.append("WHATSAPP_PHONE_NUMBER_ID da conta WhatsApp Business.")
        if not self._target_id:
            missing.append("WHATSAPP_TARGET_ID (destino autorizado na Meta Cloud API).")

        configured = bool(self._access_token and self._phone_number_id and self._target_id)
        return ChannelStatus(
            channel_name=self.channel_name,
            display_name=self.display_name,
            enabled=self._enabled and configured,
            configured=configured,
            missing_requirements=tuple(missing),
            notes=(
                "Estrutura preparada para futura integração oficial via Meta WhatsApp Cloud API. "
                "Nenhuma conexão ou envio simulado está implementado."
            ),
        )

    async def verify_connection(self) -> str:
        status = self.get_status()
        if not status.enabled:
            raise ChannelNotReadyError(
                "WhatsApp não está ativo/configurado: " + "; ".join(status.missing_requirements)
            )
        raise NotImplementedError(
            "A integração HTTP com a Meta WhatsApp Cloud API ainda não foi implementada nesta etapa."
        )

    async def publish(self, product: Product) -> PublishResult:
        status = self.get_status()
        if not status.enabled:
            raise ChannelNotReadyError(
                "WhatsApp não está ativo/configurado: " + "; ".join(status.missing_requirements)
            )
        raise NotImplementedError(
            "A publicação via Meta WhatsApp Cloud API ainda não foi implementada nesta etapa."
        )
