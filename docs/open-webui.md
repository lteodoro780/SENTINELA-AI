# Conectar ao Open WebUI

## 1. Modelo

Use um modelo com suporte a chamada de ferramentas. Bons pontos de partida no Ollama:
`qwen2.5:7b`, `qwen3:8b` ou `llama3.1:8b`.

```bash
docker compose exec ollama ollama pull qwen2.5:7b
```

## 2. Registrar a Sentinela como servidor de ferramentas

Como administrador, no Open WebUI:

1. **Settings › Integrations › Tools** (em versões antigas: *Admin Settings › Tools*).
2. Adicionar conexão do tipo **OpenAPI**.
3. URL: `http://sentinela:8000` (nome do serviço na rede do Compose; não use `localhost`).
4. Caminho da especificação: `openapi.json`.
5. Autenticação: **Bearer**, com o valor de `SENTINELA_API_KEY`.
6. Salvar. As ferramentas aparecem com os nomes `zabbix_…`, `glpi_…`, `diagnostico_…`.

## 3. Criar o assistente "Sentinela"

Em **Workspace › Models › New**:

- Modelo base: o que você baixou.
- Ferramentas: marque a Sentinela.
- Prompt de sistema: copie o de [../open-webui/prompt-sistema.md](../open-webui/prompt-sistema.md).
- Em parâmetros avançados, deixe **Function Calling = Native** se o modelo suportar.
- Acesso: limite aos grupos da equipe de infraestrutura.

## 4. Testar

- "Faça o panorama da operação."
- "Como está o host srv-arquivos?"
- "Mostre o uso de CPU do Zabbix server nas últimas 6 horas."
- "Tem chamado aberto sobre impressora?"
- "O 10.0.0.1 responde ping? E a porta 443?"

Se nada for chamado, confira se o modelo tem suporte a ferramentas e se a Sentinela aparece marcada no
assistente. Em **Admin › Settings › Integrations**, use o botão de verificar conexão.
