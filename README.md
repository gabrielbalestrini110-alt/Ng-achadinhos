# Achadinhos para Casa

Bot e sistema de descoberta de ofertas em Python para publicação em múltiplos canais, focado em produtos úteis de **casa, cozinha, limpeza, organização, decoração e jardim** para o público adulto e mais velho.

---

## Estrutura do projeto

```text
.
├── assets/
│   └── produto_teste.png          # Imagem ilustrativa do produto de teste
├── main.py                        # CLI principal (--test-mode, --discover, --panel, --oauth-server)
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
│       ├── oauth_server.py        # Servidor HTTP isolado exclusivo para OAuth (Render)
│       ├── oauth_store.py         # Persistência segura de tokens OAuth em SQLite
│       ├── panel.py               # Painel de controle web local (HTTP padrão)
│       ├── scoring.py             # Avaliação de ofertas e validação de descontos
│       ├── service.py             # DiscoveryService e PublishingService desacoplados
│       ├── storage.py             # SQLite (descobertos, histórico de preços e publicações por canal)
│       ├── telegram_client.py     # Cliente Telegram com tratamento de erros
│       ├── channels/
│       │   ├── base.py            # Interface abstrata PublishChannel e ChannelStatus
│       │   ├── telegram_channel.py# Adaptador do canal Telegram
│       │   ├── whatsapp_channel.py# Estrutura futura WhatsApp (Meta Cloud API)
│       │   └── registry.py        # Registro e ativação de canais via .env
│       └── providers/
│           ├── base.py            # Interfaces OfferProvider e AffiliateLinkBuilder
│           ├── shopee.py          # Shopee Affiliate Open Platform (aguardando aprovação)
│           ├── amazon.py          # Amazon Associados / PA-API 5.0 (desativado)
│           ├── mercadolivre.py    # Mercado Livre API / Afiliados (desativado)
│           ├── mercadolivre_oauth.py # Fluxo OAuth oficial do Mercado Livre (state + PKCE)
│           ├── mock_provider.py   # Provedor fictício exclusivo para testes
│           └── registry.py        # Registro e status dos provedores
└── tests/
    ├── test_achadinhos.py         # Testes do bot, descoberta, canais e painel
    └── test_mercadolivre_oauth.py # Testes do servidor OAuth, state, PKCE e persistência
```

---

## Pré-requisitos e Instalação Local

- **Python 3.11** ou superior.

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
```

---

## Execução Local

- **Painel de Controle Web (apenas local em `127.0.0.1:8080`):**
  ```powershell
  python main.py --panel
  ```
- **Descoberta via terminal:**
  ```powershell
  python main.py --discover
  ```
- **Publicação de teste no Telegram:**
  ```powershell
  python main.py --test-mode
  ```
- **Testar servidor OAuth localmente (`http://127.0.0.1:8080`):**
  ```powershell
  python main.py --oauth-server
  ```
- **Executar todos os testes automatizados:**
  ```powershell
  python -m unittest discover -s tests -v
  ```

---

## Hospedagem do Callback OAuth no Render (HTTPS)

O modo `--oauth-server` sobe **apenas** as rotas `/health`, `/oauth/mercadolivre/start` e `/oauth/mercadolivre/callback`. O painel administrativo (`--panel`) e suas rotas de controle **não** são expostos nesse servidor.

### 1. Configuração do serviço no Render

- **Environment:** Python 3
- **Build Command:** `pip install -r requirements.txt`
- **Start Command:** `python main.py --oauth-server`
- **Health Check Path:** `/health`

### 2. Variáveis de ambiente no Render

Cadastre em *Environment Variables* (nunca envie o `.env` para o Git):

- `PYTHON_VERSION=3.11.9`
- `MELI_CLIENT_ID` — App ID do aplicativo no Mercado Livre Developers
- `MELI_CLIENT_SECRET` — Secret Key do aplicativo
- `MELI_REDIRECT_URI` — `https://<seu-servico>.onrender.com/oauth/mercadolivre/callback`
- `MELI_USE_PKCE` — `true` se o PKCE estiver habilitado no aplicativo do Mercado Livre, ou `false` caso contrário
- `DATABASE_PATH=/var/data/achadinhos.db` *(recomendado com Persistent Disk montado em `/var/data` para preservar `access_token` e `refresh_token` entre reinícios)*

> **Observação:** No Render, as variáveis `PORT` e `RENDER` são fornecidas automaticamente; o servidor OAuth escuta em `0.0.0.0:$PORT` sem alterar a configuração local (`127.0.0.1:8080`).

### 3. Fluxo de autorização no Mercado Livre

1. No painel do Mercado Livre Developers, cadastre a URI de redirecionamento exatamente igual a `MELI_REDIRECT_URI`.
2. Acesse `https://<seu-servico>.onrender.com/oauth/mercadolivre/start`.
3. Autorize o aplicativo no Mercado Livre.
4. O callback validará o `state` (uso único + expiração), trocará o `code` via `POST https://api.mercadolibre.com/oauth/token` (`application/x-www-form-urlencoded`, com `code_verifier` se PKCE estiver ativo) e salvará `access_token` e `refresh_token` no SQLite sem expor dados sensíveis na tela ou nos logs.
