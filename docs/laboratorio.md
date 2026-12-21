# Laboratório: Zabbix e GLPI de teste

Sobe um Zabbix 7.0 (PostgreSQL + agente monitorando o próprio servidor) e um GLPI com MariaDB, na mesma
rede da Sentinela. Use só em máquina de teste: as senhas do banco são fixas.

```bash
docker compose -f compose.yaml -f lab/compose.lab.yaml up -d
```

| Serviço | Endereço | Login inicial |
|---|---|---|
| Zabbix | http://127.0.0.1:8081 | `Admin` / `zabbix` (troque no primeiro acesso) |
| GLPI | http://127.0.0.1:8082 | `glpi` / `glpi` (troque no primeiro acesso) |

O GLPI leva um ou dois minutos para instalar o banco na primeira subida (`docker compose logs -f glpi`).

## Tokens

**Zabbix:** Users › API tokens › Create API token (para o usuário Admin, no lab). Copie para
`SENTINELA_ZABBIX_TOKEN`.

**GLPI:**
1. Setup › General › API: ligue "Enable Rest API" e "Enable login with external token".
2. Na mesma tela, adicione um cliente de API (pode deixar o filtro de IP vazio no lab) e copie o
   **Application token** para `SENTINELA_GLPI_APP_TOKEN`.
3. Em Administration › Users › glpi › Remote access keys, gere o **API token** e copie para
   `SENTINELA_GLPI_USER_TOKEN`.

Junte ao `.env` as linhas de [../lab/env.lab.example](../lab/env.lab.example) e recrie a Sentinela:

```bash
docker compose -f compose.yaml -f lab/compose.lab.yaml up -d --force-recreate sentinela
```

## Gerar alguns dados

- Abra dois ou três chamados no GLPI pela interface.
- No Zabbix, o host "Zabbix server" já gera itens; para provocar um problema, pare o agente:
  `docker compose -f compose.yaml -f lab/compose.lab.yaml stop zabbix-agent`.

Depois pergunte à Sentinela: "faça o panorama da operação".

## Desligar e apagar

```bash
docker compose -f compose.yaml -f lab/compose.lab.yaml down -v
```
