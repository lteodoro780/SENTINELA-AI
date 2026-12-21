# Roadmap

A Sentinela 1.x era um agente pessoal em Windows: voz com palavra de ativação, Telegram como controle remoto,
leitura de tela com OCR, navegador controlado, agentes nomeados, agendador, HUD e dezenas de utilitários de
desktop. A 2.0 recomeça pelo núcleo que serve a uma equipe de infraestrutura. O que vem a seguir, em ordem:

## Próximo
- [ ] **Base de conhecimento (RAG) com runbooks** da equipe no próprio Open WebUI (Knowledge), com exemplos.
- [ ] **Resumo diário**: rotina que chama `panorama_operacao` e manda o resultado por e-mail ou Telegram.
- [ ] **Mais do Zabbix**: mapa de problemas por grupo, top hosts por CPU/disco, janelas de manutenção (leitura).
- [ ] **Mais do GLPI**: chamados por técnico e por categoria, SLA estourando.

## Depois
- [ ] **Bot do Telegram** como segundo cliente da mesma API, com lista de usuários permitidos.
- [ ] **Voz** no Open WebUI (STT local com Whisper e TTS com Piper).
- [ ] **Inventário cruzado**: host do Zabbix ↔ computador do GLPI pelo nome/IP.
- [ ] Imagem publicada no GHCR com assinatura.

## Fora de escopo
- Executar comandos arbitrários em servidores. Ações de correção, quando vierem, serão rotinas fechadas e
  revisadas, sempre com confirmação.
