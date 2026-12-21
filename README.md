# Sentinela 2.0

**IA local para a equipe de infraestrutura.** O Open WebUI é a interface, o Ollama roda o modelo no seu
servidor e a Sentinela entrega as ferramentas: consultar o **Zabbix**, o **GLPI** e fazer diagnósticos de
rede, sem que nada saia da sua rede.

```
Você: "O que está pegando agora? Tem chamado aberto sobre isso?"
Sentinela: chama panorama_operacao → 2 problemas altos no Zabbix (disco em srv-arquivos, link do bloco B),
           1 host indisponível e 3 chamados abertos no GLPI, um deles sobre o link do bloco B (#418).
```

> Esta é uma reescrita do zero da Sentinela que eu usava antes, um agente pessoal em Windows com voz,
> Telegram e automações de desktop. A versão 2.0 foca no que tem valor numa equipe de TI: Open WebUI como
> base do Ollama, integrado ao Zabbix e ao GLPI. O que ficou de fora está no [roadmap](docs/roadmap.md).

## Como funciona

```
Navegador ──► Open WebUI ──► Ollama (modelo local)
                   │
                   │ OpenAPI + Bearer (rede interna do Compose)
                   ▼
              Sentinela (FastAPI) ──► Zabbix  (API JSON-RPC, token só de leitura)
                   │              ──► GLPI    (API REST, usuário de serviço)
                   │              ──► ping / DNS / porta / HTTP (só alvos permitidos)
                   ▼
              auditoria.sqlite3
```

O Open WebUI lê o `openapi.json` da Sentinela e oferece cada operação ao modelo como ferramenta.
Detalhes em [docs/arquitetura.md](docs/arquitetura.md).

## Ferramentas

| Ferramenta | O que faz | Tipo |
|---|---|---|
| `panorama_operacao` | Problemas graves, hosts fora e chamados abertos, num resumo só | leitura |
| `zabbix_problemas_ativos` | Problemas ativos por severidade, host e reconhecimento | leitura |
| `zabbix_status_host` | Disponibilidade das interfaces, grupos e problemas de um host | leitura |
| `zabbix_hosts_indisponiveis` | Hosts monitorados com interface fora | leitura |
| `zabbix_historico_item` | Série de um item (CPU, disco…) com mín/máx/média | leitura |
| `glpi_buscar_chamados` / `glpi_detalhes_chamado` | Chamados abertos, busca por título, acompanhamentos | leitura |
| `glpi_buscar_ativo` | Computadores do inventário pelo nome | leitura |
| `diagnostico_ping` / `_dns` / `_porta_tcp` / `_http` | Testes a partir do servidor, só em alvos autorizados | leitura |
| `glpi_criar_chamado` / `glpi_adicionar_acompanhamento` | Abre chamado / registra acompanhamento | **escrita com confirmação** |
| `zabbix_reconhecer_problema` | Reconhece um problema com mensagem | **escrita com confirmação** |
| `confirmar_acao` / `cancelar_acao` | Executa ou descarta uma ação proposta | controle |
| `auditoria_recente` | Últimas chamadas registradas | leitura |

## Segurança, em resumo

- **Leitura por padrão.** As ações de escrita ficam desligadas até `SENTINELA_PERMITIR_ESCRITA=true`.
- **Confirmação humana.** Uma ferramenta de escrita não executa nada: devolve um código de 6 dígitos, de uso
  único e com prazo. O modelo precisa mostrar a ação e só chamar `confirmar_acao` depois do "sim" do usuário.
- **Diagnóstico com lista de alvos.** Ping, DNS, porta e HTTP só funcionam em redes e domínios listados em
  `SENTINELA_ALVOS_PERMITIDOS`. A lista vazia bloqueia tudo, e endereços como `169.254.169.254` ficam de fora.
- **Sem porta publicada.** A Sentinela só existe na rede interna do Compose; o Open WebUI escuta em `127.0.0.1`.
- **Contêiner endurecido.** Usuário sem privilégios, sistema de arquivos somente leitura e nenhuma capability.
- **Auditoria.** Toda chamada vai para SQLite, com campos de token e senha mascarados.

Mais em [docs/seguranca.md](docs/seguranca.md).

## Subir

Requisitos: Linux com Docker e Docker Compose v2. Para modelos de 7–8B, 16 GB de RAM; GPU é opcional.

```bash
git clone https://github.com/lteodoro780/SENTINELA-AI && cd SENTINELA-AI
cp .env.example .env          # preencha WEBUI_SECRET_KEY, SENTINELA_API_KEY, Zabbix e GLPI
docker compose up -d
docker compose exec ollama ollama pull qwen2.5:7b   # um modelo com suporte a ferramentas
```

Depois, abra `http://127.0.0.1:3000`, crie o administrador e conecte a Sentinela:
[docs/open-webui.md](docs/open-webui.md).

Para testar sem Zabbix e GLPI de verdade, suba o laboratório com os dois:
[docs/laboratorio.md](docs/laboratorio.md).

## Desenvolvimento

```bash
cd sentinela
python -m venv .venv && . .venv/bin/activate
pip install -e ".[dev]"
pytest          # 34 testes; Zabbix e GLPI são simulados com respx
ruff check .
```

O CI roda lint, testes, build da imagem, validação do Compose e gitleaks a cada push.

## Licença

[MIT](LICENSE).
