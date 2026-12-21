# Segurança

A Sentinela dá a um modelo de linguagem acesso a sistemas de operação. Por isso, ela parte do princípio de
que **o modelo pode errar ou ser manipulado** (por exemplo, por um texto malicioso dentro de um chamado) e
limita o estrago no servidor, não no prompt.

## Controles

| Risco | Controle |
|---|---|
| Alguém na rede chama a API direto | Sem porta publicada; Bearer obrigatório e comparado em tempo constante; sem chave configurada, tudo responde 503. |
| O modelo altera algo sem querer | Escrita desligada por padrão; quando ligada, cada ação exige código de uso único, com prazo, confirmado pelo usuário. |
| Injeção de prompt num chamado ("abra 50 chamados…") | Mesmo assim cada ação precisa do "sim" humano; os textos vindos do GLPI são dados, não comandos. |
| Uso do diagnóstico como scanner ou SSRF | Lista de alvos (CIDR e domínios); nome que resolve para fora é negado; IP de metadados fica fora; HTTP não segue redirecionamento. |
| Vazamento de credenciais | Tokens só em variáveis do contêiner; nunca vão para o Open WebUI; auditoria mascara chaves com token/senha/secret. |
| Contêiner comprometido | Usuário sem privilégios (UID 10001), raiz somente leitura, `cap_drop: ALL`, `no-new-privileges`. |
| Respostas grandes demais | Limite `SENTINELA_MAX_ITENS` e textos longos cortados na auditoria. |

## Contas de serviço recomendadas

- **Zabbix:** um usuário com papel só de leitura nos grupos de hosts necessários e um token de API com
  validade. Para usar `zabbix_reconhecer_problema`, dê permissão de reconhecer problemas, e nada além disso.
- **GLPI:** um usuário de serviço com perfil que só vê as entidades e os itens necessários. Crie um cliente
  de API (Configurar › Geral › API) restrito ao IP do servidor da Sentinela.

## O que não é coberto

- A Sentinela não autentica o usuário final: isso é feito pelo Open WebUI. Quem tem acesso ao chat usa as
  ferramentas com as permissões da conta de serviço. Restrinja o modelo com as ferramentas aos grupos certos
  (Workspace › Models › Access).
- O código de confirmação protege contra ação automática do modelo, não contra um usuário que confirma algo
  errado.
- TLS entre Open WebUI e Sentinela não é usado porque o tráfego fica na rede interna do Compose. Se você
  separar os serviços em máquinas diferentes, coloque um proxy com TLS na frente.

## Relatar um problema

Abra uma issue sem dados sensíveis ou fale comigo pelo LinkedIn indicado no perfil.
