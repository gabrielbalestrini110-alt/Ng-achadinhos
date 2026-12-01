# Achadinhos para Casa

Bot e sistema de descoberta de ofertas em Python para publicação em múltiplos canais, focado em produtos úteis de **casa, cozinha, limpeza, organização, decoração e jardim** para o público adulto e mais velho.

> **Arquitetura atual:**
> - **Descoberta e avaliação desacopladas** da **publicação**.
> - **Múltiplos canais independentes** via interface `PublishChannel`, com históricos e controle anti-duplicidade separados por canal no SQLite.
> - **Telegram** ativo e funcionando; **WhatsApp (API Oficial Meta)** preparado na estrutura e mantido desativado até futura integração oficial.
> - **Provedores de afiliados** (Shopee, Amazon e Mercado Livre) preparados e desativados até aprovação/credenciais.

---

## Estrutura do projeto

```text
.
├── assets/
│   └── produto_teste.png          # Imagem ilustrativa do produto de teste
├── main.py                        # CLI principal (--test-mode, --discover, --panel)
├── pyproject.toml
├── requirements.txt
├── .env.example                   # Modelo de variáveis de ambiente
├── .env                           # Credenciais locais (ignorado pelo Git)
├── .gitignore
├── src/
│   └── achadinhos/
│       ├── __init__.py
│       ├── categories.py          # 6 categorias oficiais e classificador
│       ├── config.py              # Leitura e validação segura do .env
│       ├── formatter.py           # Formatação legível em HTML
│       ├── models.py              # Modelos de domínio, fila e resultado por canal
│       ├── monitor.py             # Controlador de monitoramento em segundo plano
│       ├── panel.py               # Painel de controle web local (HTTP padrão)
│       ├── scoring.py             # Avaliação de ofertas e validação de descontos
│       ├── service.py             # DiscoveryService e PublishingService desacoplados
│       ├── storage.py             # SQLite (descobertos, histórico de preços e publicações por canal)
│       ├── telegram_client.py     # Cliente Telegram com tratamento de erros
│       ├── channels/
│       │   ├── __init__.py
│       │   ├── base.py            # Interface abstrata PublishChannel e ChannelStatus
│       │   ├── telegram_channel.py# Adaptador do canal Telegram
│       │   ├── whatsapp_channel.py# Estrutura futura WhatsApp (Meta Cloud API)
│       │   └── registry.py        # Registro e ativação de canais via .env
│       └── providers/
│           ├── __init__.py
│           ├── base.py            # Interfaces OfferProvider e AffiliateLinkBuilder
│           ├── shopee.py          # Shopee Affiliate Open Platform (aguardando aprovação)
│           ├── amazon.py          # Amazon Associados / PA-API 5.0 (desativado)
│           ├── mercadolivre.py    # Mercado Livre API / Afiliados (desativado)
│           ├── mock_provider.py   # Provedor fictício exclusivo para testes
│           └── registry.py        # Registro e status dos provedores
└── tests/
    └── test_achadinhos.py         # Testes automatizados
```

---

## Pré-requisitos e Instalação

- **Python 3.11** ou superior.

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
```

---

## Configuração do `.env`

Consulte [.env.example](file:///c:/Users/gabzol/Documents/grupo/.env.example) para todas as variáveis:

- **Canais de publicação:**
  - `ACTIVE_CHANNELS=telegram` (lista separada por vírgula dos canais habilitados)
  - `TELEGRAM_ENABLED=true`, `TELEGRAM_BOT_TOKEN`, `TELEGRAM_CHANNEL_ID`
  - `WHATSAPP_ENABLED=false`, `WHATSAPP_ACCESS_TOKEN`, `WHATSAPP_PHONE_NUMBER_ID`, `WHATSAPP_TARGET_ID`
- **Operação:** `TEST_MODE=true`, `AUTO_PUBLISH_REAL_OFFERS=false`, `MONITOR_INTERVAL_SECONDS=300`, `PANEL_HOST=127.0.0.1`, `PANEL_PORT=8080`.
- **Afiliados (opcionais):** Shopee, Amazon e Mercado Livre.

---

## Como usar

- **Painel de Controle Web:** `python main.py --panel` (acesse `http://127.0.0.1:8080`)
- **Descoberta via terminal:** `python main.py --discover`
- **Publicação de teste no Telegram:** `python main.py --test-mode` (ou `python main.py`)
- **Testes automatizados:** `python -m unittest discover -s tests -v`

---

## Pendências de integrações externas

1. **Shopee (Afiliados):** Aguardando aprovação no programa de afiliados e geração de `SHOPEE_APP_ID` / `SHOPEE_APP_SECRET` na Shopee Affiliate Open Platform.
2. **Amazon e Mercado Livre:** Dependem de aprovação/credenciais oficiais (`PA-API 5.0` e `OAuth Mercado Livre`).
3. **WhatsApp (Meta Cloud API):** Estrutura pronta em `WhatsAppChannel` e `.env`; depende de conta WhatsApp Business aprovada na Meta, `WHATSAPP_ACCESS_TOKEN`, `WHATSAPP_PHONE_NUMBER_ID` e implementação da chamada HTTP oficial em etapa futura.
