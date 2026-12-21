# Arquitetura

## Componentes

| Serviço | Imagem | Papel |
|---|---|---|
| `ollama` | `ollama/ollama` | Roda o modelo localmente (CPU ou GPU). |
| `open-webui` | `ghcr.io/open-webui/open-webui` | Interface de chat, usuários, histórico e conexão com as ferramentas. |
| `sentinela` | construída de `./sentinela` | Servidor FastAPI que expõe as ferramentas em OpenAPI. |

## Por que um servidor OpenAPI, e não "Tools" em Python dentro do Open WebUI

O Open WebUI aceita ferramentas escritas em Python que rodam dentro dele. Preferi um serviço separado:

- **Credenciais fora da interface.** Os tokens do Zabbix e do GLPI ficam só no contêiner da Sentinela,
  e não no banco do Open WebUI.
- **Testável.** É uma API comum, com 34 testes automatizados e CI, sem precisar do Open WebUI rodando.
- **Reutilizável.** Qualquer cliente que fale OpenAPI pode usar as mesmas ferramentas (um bot, um script, outro chat).
- **Isolamento.** O contêiner tem rede, permissões e sistema de arquivos próprios e mínimos.

## Fluxo de uma pergunta

```mermaid
sequenceDiagram
    actor A as Analista
    participant W as Open WebUI
    participant O as Ollama
    participant S as Sentinela
    participant Z as Zabbix
    A->>W: "Como está o srv-arquivos?"
    W->>O: pergunta + lista de ferramentas
    O-->>W: chamar zabbix_status_host(nome="srv-arquivos")
    W->>S: GET /zabbix/hosts/srv-arquivos (Bearer)
    S->>Z: host.get + trigger.get
    Z-->>S: JSON bruto
    S-->>W: interfaces, grupos e problemas em português
    Note right of S: chamada registrada na auditoria
    W->>O: resultado da ferramenta
    O-->>A: resposta final
```

## Fluxo de escrita (confirmação)

```mermaid
stateDiagram-v2
    [*] --> Proposta: ferramenta de escrita
    Proposta --> Executada: confirmar_acao depois do "sim"
    Proposta --> Descartada: cancelar_acao
    Proposta --> Expirada: passou do prazo
    Executada --> [*]
    Descartada --> [*]
    Expirada --> [*]
```

O código é guardado só na memória do processo, vale uma vez e expira em `SENTINELA_CONFIRMACAO_TTL_S`.
Se o contêiner reiniciar, as propostas pendentes somem: é preciso propor de novo.

## Integrações

### Zabbix (6.4 ou mais novo)
- API JSON-RPC em `/api_jsonrpc.php`, com `Authorization: Bearer <token>`.
- Problemas vêm de `trigger.get` (`only_true`, `monitored`, `skipDependent`, `selectLastEvent`).
- Disponibilidade vem das interfaces (`available`: 1 disponível, 2 indisponível).
- Histórico usa `item.get` + `history.get` no `value_type` do item.

### GLPI (10 ou 11, API REST legada `apirest.php`)
- Sessão com `App-Token` + `Authorization: user_token`, encerrada a cada requisição.
- Busca por `search/Ticket` e `search/Computer` com as opções padrão (1 nome, 2 id, 12 status…).
- Se a sessão expira (HTTP 401), abre outra e repete uma vez.

## Estrutura do código

```
sentinela/app/
  main.py         rotas = ferramentas; autenticação; tratamento de erro; auditoria
  config.py       variáveis SENTINELA_*
  zabbix.py       cliente Zabbix
  glpi.py         cliente GLPI
  diagnostico.py  lista de alvos, ping, porta, HTTP
  confirmacao.py  propostas com código de uso único
  auditoria.py    SQLite, mascarando segredos
```
