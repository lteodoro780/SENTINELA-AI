<p align="center">
  <img src="docs/assets/banner.svg" alt="Sentinela 2.0: IA local para a equipe de infraestrutura" width="100%">
</p>

<p align="center">
  <a href="https://github.com/lteodoro780/SENTINELA-AI/actions/workflows/ci.yml"><img alt="CI" src="https://github.com/lteodoro780/SENTINELA-AI/actions/workflows/ci.yml/badge.svg"></a>
  <img alt="Python 3.12" src="https://img.shields.io/badge/python-3.12-3776AB?logo=python&logoColor=white">
  <img alt="FastAPI" src="https://img.shields.io/badge/FastAPI-OpenAPI-009688?logo=fastapi&logoColor=white">
  <img alt="Docker Compose" src="https://img.shields.io/badge/Docker-Compose-2496ED?logo=docker&logoColor=white">
  <img alt="Zabbix" src="https://img.shields.io/badge/Zabbix-6.4%2B-D40000">
  <img alt="GLPI" src="https://img.shields.io/badge/GLPI-10%20%7C%2011-1B4F8C">
  <img alt="Testes" src="https://img.shields.io/badge/testes-34-2ea44f">
  <a href="LICENSE"><img alt="Licença MIT" src="https://img.shields.io/badge/licen%C3%A7a-MIT-informational"></a>
</p>

<p align="center">
  <b>O Open WebUI é a interface, o Ollama roda o modelo no seu servidor e a Sentinela entrega as ferramentas:</b><br>
  consultar o Zabbix, o GLPI e testar a rede, sem que nada saia da sua infraestrutura.
</p>

<p align="center">
  <a href="#-em-uma-conversa">Exemplo</a> ·
  <a href="#-como-funciona">Como funciona</a> ·
  <a href="#-ferramentas">Ferramentas</a> ·
  <a href="#-segurança">Segurança</a> ·
  <a href="#-subir-em-5-minutos">Subir</a> ·
  <a href="#-documentação">Documentação</a>
</p>

---

## 💬 Em uma conversa

> **Analista:** Bom dia. Como está tudo?
>
> **Sentinela** *(chama `panorama_operacao`)*: Dois problemas de severidade alta no Zabbix:
> **pouco espaço em `/`** no `srv-arquivos` (desde 06:12, não reconhecido) e **link do bloco B sem resposta**
> no `sw-bloco-b` (desde 07:40). Um host indisponível: `sw-bloco-b`. No GLPI há 3 chamados abertos, e o
> **#418 "Sem rede no bloco B"** parece ser o mesmo incidente. Sugiro começar pelo switch.
>
> **Analista:** Ele responde ping? E a gerência na 443?
>
> **Sentinela** *(chama `diagnostico_ping` e `diagnostico_porta_tcp`)*: Não. 100% de perda no ping e a porta 443
> recusou conexão.
>
> **Analista:** Registra isso no chamado.
>
> **Sentinela** *(chama `glpi_adicionar_acompanhamento` → recebe um código)*: Vou adicionar ao chamado #418:
> *"Switch sem resposta a ping e sem gerência HTTPS às 08:05; verificando energia no rack."* Posso registrar?
>
> **Analista:** Pode.
>
> **Sentinela** *(chama `confirmar_acao`)*: Feito. Acompanhamento registrado no #418.

*Nomes e números ilustrativos.*

## 🧭 Como funciona

```mermaid
flowchart LR
    U([Analista]) --> W[Open WebUI]
    W <--> O[(Ollama<br/>modelo local)]
    W -- "OpenAPI + Bearer<br/>rede interna" --> S[Sentinela<br/>FastAPI]
    S -- "JSON-RPC<br/>token só leitura" --> Z[Zabbix]
    S -- "REST<br/>usuário de serviço" --> G[GLPI]
    S -- "ping · DNS · porta · HTTP<br/>só alvos permitidos" --> R[Rede interna]
    S --> A[(auditoria.sqlite3)]
```

O Open WebUI lê o `openapi.json` da Sentinela e oferece cada operação ao modelo como ferramenta. A Sentinela
consulta os sistemas, devolve os dados já em português (severidades, status, datas) e registra a chamada.

<details>
<summary><b>Por que um servidor de ferramentas separado, e não "Tools" dentro do Open WebUI?</b></summary>

- Os tokens do Zabbix e do GLPI ficam só no contêiner da Sentinela, e não no banco do Open WebUI.
- É uma API comum: dá para testar sem o Open WebUI (34 testes) e reaproveitar em outro cliente.
- O contêiner tem rede, usuário e sistema de arquivos próprios, com o mínimo de permissão.

Mais em [docs/arquitetura.md](docs/arquitetura.md).
</details>

## 🧰 Ferramentas

| | Ferramenta | O que faz |
|---|---|---|
| 📊 | `panorama_operacao` | Problemas graves, hosts fora e chamados abertos, num resumo só |
| 🚨 | `zabbix_problemas_ativos` | Problemas ativos por severidade, host e reconhecimento |
| 🖥️ | `zabbix_status_host` | Disponibilidade das interfaces, grupos e problemas de um host |
| 🔌 | `zabbix_hosts_indisponiveis` | Hosts monitorados com alguma interface fora |
| 📈 | `zabbix_historico_item` | Série de um item (CPU, disco…) com mínimo, máximo e média |
| 🎫 | `glpi_buscar_chamados` · `glpi_detalhes_chamado` | Chamados abertos, busca por título e acompanhamentos |
| 💻 | `glpi_buscar_ativo` | Computadores do inventário pelo nome |
| 🩺 | `diagnostico_ping` · `_dns` · `_porta_tcp` · `_http` | Testes a partir do servidor, só em alvos autorizados |
| ✍️ | `glpi_criar_chamado` · `glpi_adicionar_acompanhamento` · `zabbix_reconhecer_problema` | **Escrita com confirmação** |
| ✅ | `confirmar_acao` · `cancelar_acao` | Executa ou descarta uma ação proposta |
| 🧾 | `auditoria_recente` | Últimas chamadas registradas |

## 🔒 Segurança

A Sentinela parte do princípio de que **o modelo pode errar ou ser manipulado**, por exemplo por um texto
malicioso dentro de um chamado. Por isso, os limites ficam no servidor, e não no prompt.

```mermaid
sequenceDiagram
    autonumber
    actor A as Analista
    participant M as Modelo (Open WebUI)
    participant S as Sentinela
    participant G as GLPI
    M->>S: glpi_criar_chamado(título, descrição)
    S-->>M: aguardando_confirmacao · código 482913 · expira em 5 min
    Note over S,G: nada foi enviado ao GLPI
    M->>A: "Posso abrir o chamado X?"
    A->>M: "Sim"
    M->>S: confirmar_acao(482913)
    S->>G: POST /Ticket
    G-->>S: id 419
    S-->>M: executado
```

| Controle | Como |
|---|---|
| Só leitura por padrão | Escrita desligada até `SENTINELA_PERMITIR_ESCRITA=true` |
| Confirmação humana | Código de 6 dígitos, de uso único e com prazo, para cada ação de escrita |
| Diagnóstico controlado | Só redes e domínios de `SENTINELA_ALVOS_PERMITIDOS`; lista vazia bloqueia tudo |
| Sem exposição | A Sentinela não publica porta; o Open WebUI escuta em `127.0.0.1` |
| Contêiner endurecido | Usuário sem privilégios, raiz somente leitura, `cap_drop: ALL`, `no-new-privileges` |
| Rastreável | Toda chamada vai para a auditoria, com token e senha mascarados |

Detalhes e contas de serviço recomendadas: [docs/seguranca.md](docs/seguranca.md).

## 🚀 Subir em 5 minutos

**Requisitos:** Linux com Docker e Compose v2. Para modelos de 7–8B, uns 16 GB de RAM; GPU é opcional.

```bash
git clone https://github.com/lteodoro780/SENTINELA-AI && cd SENTINELA-AI
cp .env.example .env                 # WEBUI_SECRET_KEY, SENTINELA_API_KEY, Zabbix e GLPI
docker compose up -d
docker compose exec ollama ollama pull qwen2.5:7b    # modelo com suporte a ferramentas
```

1. Abra `http://127.0.0.1:3000` e crie o administrador.
2. **Settings › Integrations › Tools › OpenAPI**: URL `http://sentinela:8000`, autenticação **Bearer** com a
   `SENTINELA_API_KEY`.
3. Crie o assistente com o [prompt de sistema](open-webui/prompt-sistema.md) e marque a Sentinela.

Passo a passo completo: [docs/open-webui.md](docs/open-webui.md).

> [!TIP]
> Sem Zabbix e GLPI à mão? O [laboratório](docs/laboratorio.md) sobe os dois em contêineres, na mesma rede:
> `docker compose -f compose.yaml -f lab/compose.lab.yaml up -d`

## 📚 Documentação

| Documento | Conteúdo |
|---|---|
| [Arquitetura](docs/arquitetura.md) | Componentes, fluxos, integrações e estrutura do código |
| [Segurança](docs/seguranca.md) | Ameaças consideradas, controles e contas de serviço |
| [Open WebUI](docs/open-webui.md) | Conectar a Sentinela e criar o assistente |
| [Laboratório](docs/laboratorio.md) | Zabbix 7.0 e GLPI de teste, tokens e dados de exemplo |
| [Roadmap](docs/roadmap.md) | O que vem a seguir e o que ficou da versão 1.x |
| [Prompt de sistema](open-webui/prompt-sistema.md) | Instruções do assistente "Sentinela" |

## 🛠️ Desenvolvimento

```bash
cd sentinela
python -m venv .venv && . .venv/bin/activate
pip install -e ".[dev]"
pytest -q        # Zabbix e GLPI simulados com respx
ruff check .
```

```
sentinela/app/
├── main.py          rotas = ferramentas · autenticação · erros · auditoria
├── zabbix.py        cliente JSON-RPC do Zabbix
├── glpi.py          cliente REST do GLPI
├── diagnostico.py   lista de alvos · ping · porta · HTTP
├── confirmacao.py   propostas com código de uso único
├── auditoria.py     SQLite com segredos mascarados
└── config.py        variáveis SENTINELA_*
```

O [CI](.github/workflows/ci.yml) roda lint, testes, build da imagem, valida o Compose, sobe o contêiner
endurecido e faz um ping real dentro dele, além de varrer o histórico com gitleaks.

## 🕰️ De onde veio

A Sentinela 1.x era meu agente pessoal em Windows: voz com palavra de ativação, Telegram como controle remoto,
leitura de tela, navegador controlado, agendador e uma HUD. A 2.0 recomeça do zero pelo que serve a uma equipe
de infraestrutura. O resto está no [roadmap](docs/roadmap.md).

---

<p align="center">
  Feito por <a href="https://lteodoro780.github.io/">Luis O. Florencio</a> · <a href="LICENSE">MIT</a>
</p>
