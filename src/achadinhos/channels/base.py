"""Contrato abstrato para canais de publicação do Achadinhos para Casa."""

from __future__ import annotations

from abc import ABC, abstractmethod
from dataclasses import dataclass

from achadinhos.models import Product, PublishResult


class ChannelNotReadyError(RuntimeError):
    """Lançado quando um canal está desativado ou sem credenciais válidas."""


@dataclass(frozen=True, slots=True)
class ChannelStatus:
    """Estado de configuração e ativação de um canal de publicação."""

    channel_name: str
    display_name: str
    enabled: bool
    configured: bool
    missing_requirements: tuple[str, ...]
    notes: str = ""


class PublishChannel(ABC):
    """Interface abstrata que todo canal de publicação deve implementar."""

    @property
    @abstractmethod
    def channel_name(self) -> str:
        """Identificador único do canal (ex.: 'telegram', 'whatsapp')."""

    @property
    @abstractmethod
    def display_name(self) -> str:
        """Nome amigável do canal para exibição no painel e logs."""

    @abstractmethod
    def get_status(self) -> ChannelStatus:
        """Retorna se o canal está ativo, configurado e o que falta para ativá-lo."""

    @abstractmethod
    async def verify_connection(self) -> str:
        """Valida a conexão e credenciais com o serviço externo do canal."""

    @abstractmethod
    async def publish(self, product: Product) -> PublishResult:
        """Publica o produto no canal e retorna o resultado com ID externo."""
