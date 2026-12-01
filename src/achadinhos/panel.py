"""Painel de controle web local para monitoramento, avaliação e fila de publicação."""

from __future__ import annotations

import asyncio
import json
import logging
from dataclasses import asdict
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any
from urllib.parse import parse_qs, urlparse

from achadinhos.channels.base import ChannelNotReadyError
from achadinhos.channels.registry import ChannelRegistry
from achadinhos.models import ProductStatus
from achadinhos.monitor import MonitorController
from achadinhos.providers.registry import ProviderRegistry
from achadinhos.service import AffiliateRequiredError, PublishingService
from achadinhos.storage import ProductRepository

logger = logging.getLogger(__name__)

ASSETS_DIR = Path(__file__).resolve().parents[2] / "assets"

_PANEL_HTML = """<!DOCTYPE html>
<html lang="pt-BR">
<head>
  <meta charset="utf-8" />
  <meta name="viewport" content="width=device-width, initial-scale=1" />
  <title>Achadinhos para Casa — Painel de Controle</title>
  <style>
    :root {
      --bg: #f6f4ef;
      --card: #ffffff;
      --ink: #1f2933;
      --muted: #52606d;
      --accent: #245c4f;
      --accent-soft: #e6f2ef;
      --warn: #b45309;
      --warn-soft: #fef3c7;
      --danger: #b91c1c;
      --danger-soft: #fee2e2;
      --border: #d9e2ec;
    }
    * { box-sizing: border-box; }
    body {
      margin: 0;
      font-family: "Segoe UI", system-ui, -apple-system, sans-serif;
      background: var(--bg);
      color: var(--ink);
      line-height: 1.5;
    }
    header {
      background: var(--accent);
      color: #fff;
      padding: 20px 28px;
      display: flex;
      flex-wrap: wrap;
      justify-content: space-between;
      align-items: center;
      gap: 12px;
    }
    header h1 { margin: 0; font-size: 1.4rem; }
    header p { margin: 4px 0 0; opacity: 0.9; font-size: 0.95rem; }
    main { max-width: 1200px; margin: 24px auto; padding: 0 18px 40px; }
    .grid { display: grid; gap: 18px; grid-template-columns: repeat(auto-fit, minmax(320px, 1fr)); }
    .card {
      background: var(--card);
      border: 1px solid var(--border);
      border-radius: 10px;
      padding: 18px;
      box-shadow: 0 1px 3px rgba(0,0,0,0.04);
      margin-bottom: 18px;
    }
    h2 { margin: 0 0 12px; font-size: 1.15rem; color: var(--accent); }
    .row { display: flex; flex-wrap: wrap; gap: 10px; align-items: center; }
    button {
      border: 0;
      border-radius: 7px;
      padding: 9px 14px;
      font-size: 0.92rem;
      font-weight: 600;
      cursor: pointer;
    }
    .btn-primary { background: var(--accent); color: #fff; }
    .btn-secondary { background: #e2e8f0; color: var(--ink); }
    .btn-danger { background: var(--danger); color: #fff; }
    .btn-warn { background: var(--warn); color: #fff; }
    button:disabled { opacity: 0.5; cursor: not-allowed; }
    .badge {
      display: inline-block;
      padding: 3px 9px;
      border-radius: 999px;
      font-size: 0.8rem;
      font-weight: 600;
    }
    .badge-ok { background: var(--accent-soft); color: var(--accent); }
    .badge-warn { background: var(--warn-soft); color: var(--warn); }
    .badge-err { background: var(--danger-soft); color: var(--danger); }
    .provider-item {
      border-top: 1px solid var(--border);
      padding: 10px 0;
    }
    .provider-item:first-child { border-top: 0; padding-top: 0; }
    .muted { color: var(--muted); font-size: 0.9rem; }
    .products-grid {
      display: grid;
      gap: 16px;
      grid-template-columns: repeat(auto-fill, minmax(300px, 1fr));
    }
    .product-card {
      border: 1px solid var(--border);
      border-radius: 10px;
      overflow: hidden;
      background: #fff;
      display: flex;
      flex-direction: column;
    }
    .product-card img {
      width: 100%;
      height: 180px;
      object-fit: cover;
      background: #eef2f6;
    }
    .product-body { padding: 14px; flex: 1; display: flex; flex-direction: column; gap: 8px; }
    .price { font-size: 1.15rem; font-weight: 700; color: var(--accent); }
    .score { font-weight: 700; }
    .actions { display: flex; flex-wrap: wrap; gap: 8px; margin-top: auto; padding-top: 8px; }
    table { width: 100%; border-collapse: collapse; font-size: 0.92rem; }
    th, td { text-align: left; padding: 10px 8px; border-bottom: 1px solid var(--border); }
    #feedback {
      position: fixed;
      bottom: 18px;
      right: 18px;
      background: #1f2933;
      color: #fff;
      padding: 12px 16px;
      border-radius: 8px;
      display: none;
      max-width: 420px;
      z-index: 20;
    }
  </style>
</head>
<body>
  <header>
    <div>
      <h1>Achadinhos para Casa</h1>
      <p>Painel de descoberta, avaliação de ofertas, canais e histórico de publicações</p>
    </div>
    <div id="monitor-badge" class="badge badge-warn">Carregando...</div>
  </header>

  <main>
    <div class="grid">
      <section class="card">
        <h2>Monitoramento</h2>
        <p id="monitor-info" class="muted">Carregando status do monitoramento...</p>
        <div class="row">
          <button class="btn-primary" onclick="postAction('/api/monitor/start')">Iniciar monitoramento</button>
          <button class="btn-danger" onclick="postAction('/api/monitor/stop')">Parar monitoramento</button>
          <button class="btn-secondary" onclick="postAction('/api/monitor/run-now')">Verificar agora</button>
          <button class="btn-warn" onclick="postAction('/api/monitor/run-test')">Executar modo de teste</button>
        </div>
      </section>

      <section class="card">
        <h2>Fontes de Produtos (Provedores)</h2>
        <div id="providers-list" class="muted">Carregando provedores...</div>
      </section>

      <section class="card">
        <h2>Canais de Publicação</h2>
        <div id="channels-list" class="muted">Carregando canais...</div>
      </section>
    </div>

    <section class="card">
      <div class="row" style="justify-content: space-between; margin-bottom: 12px;">
        <h2 style="margin: 0;">Produtos Encontrados e Fila de Aprovação</h2>
        <div class="row">
          <button class="btn-secondary" onclick="setFilter('')">Todos</button>
          <button class="btn-secondary" onclick="setFilter('pending')">Aguardando</button>
          <button class="btn-secondary" onclick="setFilter('approved')">Aprovados</button>
          <button class="btn-secondary" onclick="setFilter('rejected')">Rejeitados</button>
          <button class="btn-secondary" onclick="setFilter('published')">Publicados</button>
        </div>
      </div>
      <div id="products-container" class="products-grid"></div>
    </section>

    <section class="card">
      <h2>Histórico de Publicações por Canal</h2>
      <div id="history-container" class="muted">Carregando histórico...</div>
    </section>
  </main>

  <div id="feedback"></div>

  <script>
    let currentFilter = '';

    function showFeedback(msg) {
      const el = document.getElementById('feedback');
      el.textContent = msg;
      el.style.display = 'block';
      setTimeout(() => { el.style.display = 'none'; }, 4500);
    }

    function setFilter(status) {
      currentFilter = status;
      loadDashboard();
    }

    async function postAction(url) {
      try {
        const res = await fetch(url, { method: 'POST' });
        const data = await res.json();
        showFeedback(data.message || (res.ok ? 'Ação concluída.' : 'Erro na operação.'));
        await loadDashboard();
      } catch (err) {
        showFeedback('Erro de comunicação com o painel.');
      }
    }

    function statusBadge(status) {
      if (status === 'approved') return '<span class="badge badge-ok">Aprovado</span>';
      if (status === 'published') return '<span class="badge badge-ok">Publicado</span>';
      if (status === 'rejected') return '<span class="badge badge-err">Rejeitado</span>';
      return '<span class="badge badge-warn">Aguardando aprovação</span>';
    }

    function escapeHtml(text) {
      const div = document.createElement('div');
      div.textContent = text || '';
      return div.innerHTML;
    }

    async function loadDashboard() {
      const query = currentFilter ? '?status=' + encodeURIComponent(currentFilter) : '';
      const res = await fetch('/api/dashboard' + query);
      const data = await res.json();

      const mon = data.monitor;
      const badge = document.getElementById('monitor-badge');
      badge.textContent = mon.running ? 'Monitoramento: ATIVO' : 'Monitoramento: PARADO';
      badge.className = 'badge ' + (mon.running ? 'badge-ok' : 'badge-warn');

      document.getElementById('monitor-info').textContent =
        `Intervalo: ${mon.interval_seconds}s | Última verificação: ${mon.last_run_at || 'Ainda não executado'}` +
        (mon.last_error ? ` | Último erro: ${mon.last_error}` : '');

      const providersEl = document.getElementById('providers-list');
      providersEl.innerHTML = data.providers.map(p => `
        <div class="provider-item">
          <div class="row" style="justify-content: space-between;">
            <strong>${escapeHtml(p.display_name)}</strong>
            <span class="badge ${p.enabled ? 'badge-ok' : 'badge-warn'}">${p.enabled ? 'Ativo' : 'Desativado'}</span>
          </div>
          ${p.missing_requirements.length ? `<div class="muted">Falta: ${escapeHtml(p.missing_requirements.join(' | '))}</div>` : ''}
        </div>
      `).join('');

      const channelsEl = document.getElementById('channels-list');
      channelsEl.innerHTML = data.channels.map(c => `
        <div class="provider-item">
          <div class="row" style="justify-content: space-between;">
            <strong>${escapeHtml(c.display_name)}</strong>
            <span class="badge ${c.enabled ? 'badge-ok' : 'badge-warn'}">${c.enabled ? 'Ativo' : 'Desativado'}</span>
          </div>
          ${c.missing_requirements.length ? `<div class="muted">Pendências: ${escapeHtml(c.missing_requirements.join(' | '))}</div>` : ''}
          ${c.notes ? `<div class="muted">${escapeHtml(c.notes)}</div>` : ''}
        </div>
      `).join('');

      const productsEl = document.getElementById('products-container');
      if (!data.products.length) {
        productsEl.innerHTML = '<p class="muted">Nenhum produto encontrado para este filtro.</p>';
      } else {
        productsEl.innerHTML = data.products.map(p => {
          const imgSrc = p.image_url || (p.image_asset_url ? p.image_asset_url : '');
          const prevText = (p.previous_price && p.previous_price_verified)
            ? `<span class="muted" style="text-decoration:line-through;">R$ ${escapeHtml(p.previous_price)}</span> `
            : '';
          const affText = p.affiliate_url
            ? `<a href="${escapeHtml(p.affiliate_url)}" target="_blank">Link de afiliado</a>`
            : '<span class="muted">Sem link de afiliado</span>';
          return `
            <article class="product-card">
              ${imgSrc ? `<img src="${escapeHtml(imgSrc)}" alt="${escapeHtml(p.name)}" />` : ''}
              <div class="product-body">
                <div class="row" style="justify-content: space-between;">
                  <span class="muted">${escapeHtml(p.source)} • ${escapeHtml(p.category)}</span>
                  ${statusBadge(p.status)}
                </div>
                <strong>${escapeHtml(p.name)}</strong>
                <div>${prevText}<span class="price">R$ ${escapeHtml(p.current_price)}</span></div>
                <div class="score">Pontuação: ${p.quality_score}/100</div>
                <div class="muted">${escapeHtml((p.score_details || []).slice(0, 2).join(' '))}</div>
                <div class="muted">${affText}</div>
                <div class="actions">
                  <button class="btn-primary" onclick="postAction('/api/products/${p.id}/approve')">Aprovar</button>
                  <button class="btn-danger" onclick="postAction('/api/products/${p.id}/reject')">Rejeitar</button>
                  <button class="btn-warn" onclick="postAction('/api/products/${p.id}/publish')">Publicar nos canais ativos</button>
                </div>
              </div>
            </article>
          `;
        }).join('');
      }

      const histEl = document.getElementById('history-container');
      if (!data.history.length) {
        histEl.innerHTML = '<p class="muted">Nenhuma publicação registrada até o momento.</p>';
      } else {
        histEl.innerHTML = `
          <table>
            <thead>
              <tr><th>Canal</th><th>Produto</th><th>Loja</th><th>Preço</th><th>ID Msg</th><th>Data (UTC)</th></tr>
            </thead>
            <tbody>
              ${data.history.map(h => `
                <tr>
                  <td><span class="badge badge-ok">${escapeHtml(h.channel || 'telegram')}</span></td>
                  <td>${escapeHtml(h.name)} ${h.is_test ? '<span class="badge badge-warn">Teste</span>' : ''}</td>
                  <td>${escapeHtml(h.source)}</td>
                  <td>R$ ${escapeHtml(h.price)}</td>
                  <td>${escapeHtml(h.external_message_id || String(h.telegram_message_id ?? '-'))}</td>
                  <td>${escapeHtml(h.published_at)}</td>
                </tr>
              `).join('')}
            </tbody>
          </table>
        `;
      }
    }

    loadDashboard();
  </script>
</body>
</html>
"""


class ControlPanelServer:
    """Servidor HTTP local para o painel de controle do Achadinhos para Casa."""

    def __init__(
        self,
        host: str,
        port: int,
        repository: ProductRepository,
        registry: ProviderRegistry,
        channel_registry: ChannelRegistry,
        monitor: MonitorController,
        publishing_service: PublishingService,
        allow_test_mode: bool = True,
    ) -> None:
        self._host = host
        self._port = port
        self._repository = repository
        self._registry = registry
        self._channel_registry = channel_registry
        self._monitor = monitor
        self._publishing_service = publishing_service
        self._allow_test_mode = allow_test_mode

    def build_dashboard_payload(self, status_filter: str = "") -> dict[str, Any]:
        """Monta o JSON completo do painel a partir do estado real do sistema."""
        parsed_status: ProductStatus | None = None
        if status_filter:
            parsed_status = ProductStatus(status_filter)

        records = self._repository.list_discovered_products(status=parsed_status, limit=100)
        products_payload = []
        for rec in records:
            asset_url = None
            if rec.image_path:
                asset_name = Path(rec.image_path).name
                asset_url = f"/assets/{asset_name}"
            products_payload.append(
                {
                    "id": rec.id,
                    "source": rec.source,
                    "external_id": rec.external_id,
                    "name": rec.name,
                    "description": rec.description,
                    "current_price": f"{rec.current_price:.2f}",
                    "previous_price": f"{rec.previous_price:.2f}" if rec.previous_price else None,
                    "previous_price_verified": rec.previous_price_verified,
                    "image_url": rec.image_url,
                    "image_asset_url": asset_url,
                    "original_url": rec.original_url,
                    "affiliate_url": rec.affiliate_url,
                    "category": rec.category,
                    "quality_score": rec.quality_score,
                    "score_details": list(rec.score_details),
                    "status": rec.status.value,
                    "is_test": rec.is_test,
                    "last_checked_at": rec.last_checked_at,
                }
            )

        mon = self._monitor.snapshot()
        return {
            "monitor": {
                "running": mon.running,
                "interval_seconds": mon.interval_seconds,
                "last_run_at": mon.last_run_at,
                "last_summary": asdict(mon.last_summary) if mon.last_summary else None,
                "last_error": mon.last_error,
            },
            "providers": [asdict(st) for st in self._registry.list_statuses()],
            "channels": [asdict(ch) for ch in self._channel_registry.list_statuses()],
            "products": products_payload,
            "history": self._repository.list_published_history(limit=50),
        }

    def create_http_server(self) -> ThreadingHTTPServer:
        """Instancia o servidor HTTP pronto para servir requisições."""
        panel = self

        class Handler(BaseHTTPRequestHandler):
            def log_message(self, format: str, *args: Any) -> None:
                logger.debug("Painel HTTP: " + format, *args)

            def _send_json(self, status: HTTPStatus, payload: dict[str, Any]) -> None:
                body = json.dumps(payload, ensure_ascii=False).encode("utf-8")
                self.send_response(status)
                self.send_header("Content-Type", "application/json; charset=utf-8")
                self.send_header("Content-Length", str(len(body)))
                self.end_headers()
                self.wfile.write(body)

            def _send_html(self, html_body: str) -> None:
                body = html_body.encode("utf-8")
                self.send_response(HTTPStatus.OK)
                self.send_header("Content-Type", "text/html; charset=utf-8")
                self.send_header("Content-Length", str(len(body)))
                self.end_headers()
                self.wfile.write(body)

            def do_GET(self) -> None:
                parsed = urlparse(self.path)
                if parsed.path == "/":
                    self._send_html(_PANEL_HTML)
                    return

                if parsed.path == "/api/dashboard":
                    qs = parse_qs(parsed.query)
                    status_filter = qs.get("status", [""])[0]
                    try:
                        payload = panel.build_dashboard_payload(status_filter=status_filter)
                        self._send_json(HTTPStatus.OK, payload)
                    except ValueError:
                        self._send_json(HTTPStatus.BAD_REQUEST, {"message": "Filtro inválido."})
                    return

                if parsed.path.startswith("/assets/"):
                    filename = Path(parsed.path).name
                    asset_file = (ASSETS_DIR / filename).resolve()
                    if asset_file.parent == ASSETS_DIR.resolve() and asset_file.is_file():
                        data = asset_file.read_bytes()
                        self.send_response(HTTPStatus.OK)
                        self.send_header("Content-Type", "image/png")
                        self.send_header("Content-Length", str(len(data)))
                        self.end_headers()
                        self.wfile.write(data)
                        return

                self._send_json(HTTPStatus.NOT_FOUND, {"message": "Rota não encontrada."})

            def do_POST(self) -> None:
                parsed = urlparse(self.path)
                path = parsed.path

                if path == "/api/monitor/start":
                    started = panel._monitor.start()
                    msg = "Monitoramento iniciado." if started else "Monitoramento já está ativo."
                    self._send_json(HTTPStatus.OK, {"message": msg})
                    return

                if path == "/api/monitor/stop":
                    stopped = panel._monitor.stop()
                    msg = "Monitoramento parado." if stopped else "Monitoramento já estava parado."
                    self._send_json(HTTPStatus.OK, {"message": msg})
                    return

                if path == "/api/monitor/run-now":
                    summary = panel._monitor.run_now(include_test=False)
                    self._send_json(
                        HTTPStatus.OK,
                        {
                            "message": (
                                f"Verificação concluída: {summary.providers_checked} provedor(es) ativo(s), "
                                f"{summary.discovered} produto(s) encontrado(s)."
                            )
                        },
                    )
                    return

                if path == "/api/monitor/run-test":
                    summary = panel._monitor.run_now(include_test=True)
                    self._send_json(
                        HTTPStatus.OK,
                        {
                            "message": (
                                f"Modo de teste executado: {summary.discovered} item(ns) enviado(s) "
                                "para a fila de aprovação."
                            )
                        },
                    )
                    return

                if path.startswith("/api/products/"):
                    parts = [p for p in path.split("/") if p]
                    if len(parts) == 4 and parts[2].isdigit():
                        product_id = int(parts[2])
                        action = parts[3]
                        if action == "approve":
                            ok = panel._repository.update_status(product_id, ProductStatus.APPROVED)
                            self._send_json(
                                HTTPStatus.OK if ok else HTTPStatus.NOT_FOUND,
                                {"message": "Produto aprovado." if ok else "Produto não encontrado."},
                            )
                            return
                        if action == "reject":
                            ok = panel._repository.update_status(product_id, ProductStatus.REJECTED)
                            self._send_json(
                                HTTPStatus.OK if ok else HTTPStatus.NOT_FOUND,
                                {"message": "Produto rejeitado." if ok else "Produto não encontrado."},
                            )
                            return
                        if action == "publish":
                            try:
                                report = asyncio.run(
                                    panel._publishing_service.publish_from_queue(
                                        product_id=product_id,
                                        allow_test_mode=panel._allow_test_mode,
                                    )
                                )
                                published_chs = [r.channel for r in report.results]
                                msg_parts = []
                                if published_chs:
                                    msg_parts.append(f"Publicado em: {', '.join(published_chs)}.")
                                if report.skipped_duplicates:
                                    msg_parts.append(
                                        f"Já publicado em: {', '.join(report.skipped_duplicates)}."
                                    )
                                if report.errors:
                                    msg_parts.append(f"Erros: {report.errors}")
                                self._send_json(
                                    HTTPStatus.OK,
                                    {"message": " ".join(msg_parts) or "Nenhuma publicação realizada."},
                                )
                            except (
                                AffiliateRequiredError,
                                ChannelNotReadyError,
                                ValueError,
                                RuntimeError,
                            ) as exc:
                                self._send_json(HTTPStatus.BAD_REQUEST, {"message": str(exc)})
                            return

                self._send_json(HTTPStatus.NOT_FOUND, {"message": "Rota não encontrada."})

        return ThreadingHTTPServer((self._host, self._port), Handler)

    def serve_forever(self) -> None:
        """Inicia o servidor web local até interrupção do usuário (Ctrl+C)."""
        server = self.create_http_server()
        logger.info("Painel de controle disponível em http://%s:%d", self._host, self._port)
        try:
            server.serve_forever()
        finally:
            self._monitor.stop()
            server.server_close()
