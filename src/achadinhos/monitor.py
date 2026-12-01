"""Controlador de monitoramento contínuo para o painel de controle."""

from __future__ import annotations

import asyncio
import logging
import threading
from dataclasses import dataclass
from datetime import datetime, timezone

from achadinhos.service import DiscoveryService, DiscoverySummary

logger = logging.getLogger(__name__)


@dataclass(frozen=True, slots=True)
class MonitorSnapshot:
    """Estado atual do monitoramento em segundo plano."""

    running: bool
    interval_seconds: int
    include_test: bool
    last_run_at: str | None
    last_summary: DiscoverySummary | None
    last_error: str | None


class MonitorController:
    """Gerencia o ciclo periódico de descoberta de produtos em thread dedicada."""

    def __init__(
        self,
        discovery_service: DiscoveryService,
        interval_seconds: int = 300,
        include_test: bool = False,
    ) -> None:
        self._discovery_service = discovery_service
        self._interval_seconds = max(10, interval_seconds)
        self._include_test = include_test
        self._lock = threading.Lock()
        self._stop_event = threading.Event()
        self._thread: threading.Thread | None = None
        self._last_run_at: str | None = None
        self._last_summary: DiscoverySummary | None = None
        self._last_error: str | None = None

    def start(self) -> bool:
        """Inicia o monitoramento periódico caso não esteja em execução."""
        with self._lock:
            if self._thread is not None and self._thread.is_alive():
                return False
            self._stop_event.clear()
            self._thread = threading.Thread(
                target=self._run_loop,
                name="achadinhos-monitor",
                daemon=True,
            )
            self._thread.start()
            logger.info("Monitoramento iniciado (intervalo=%ds).", self._interval_seconds)
            return True

    def stop(self) -> bool:
        """Solicita parada do monitoramento periódico."""
        with self._lock:
            if self._thread is None or not self._thread.is_alive():
                return False
            self._stop_event.set()
            thread = self._thread
        thread.join(timeout=5.0)
        logger.info("Monitoramento parado.")
        return True

    def run_now(self, include_test: bool | None = None) -> DiscoverySummary:
        """Executa um ciclo imediato de descoberta de forma síncrona."""
        use_test = self._include_test if include_test is None else include_test
        try:
            summary = asyncio.run(
                self._discovery_service.discover_once(include_test=use_test)
            )
            with self._lock:
                self._last_run_at = datetime.now(timezone.utc).isoformat()
                self._last_summary = summary
                self._last_error = None
            return summary
        except Exception as exc:
            with self._lock:
                self._last_run_at = datetime.now(timezone.utc).isoformat()
                self._last_error = str(exc)
            raise

    def snapshot(self) -> MonitorSnapshot:
        """Retorna um retrato thread-safe do estado atual do monitoramento."""
        with self._lock:
            running = self._thread is not None and self._thread.is_alive()
            return MonitorSnapshot(
                running=running,
                interval_seconds=self._interval_seconds,
                include_test=self._include_test,
                last_run_at=self._last_run_at,
                last_summary=self._last_summary,
                last_error=self._last_error,
            )

    def _run_loop(self) -> None:
        while not self._stop_event.is_set():
            try:
                self.run_now()
            except Exception as exc:
                logger.error("Falha durante ciclo do monitoramento: %s", exc)
            if self._stop_event.wait(timeout=self._interval_seconds):
                break
