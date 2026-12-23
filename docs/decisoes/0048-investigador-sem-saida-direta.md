# 0048. O investigador roda sem saída direta: só o MCP por dentro e a API da Anthropic por um proxy com lista

- **Status:** Aceita, complementada pela 0049 e pela 0071
- **Data:** 2026-12-08

## Contexto

A etapa 3 do plano de observabilidade (ensaiada no lab, lab#30 e lab#31)
leva à produção um investigador: recebe o webhook dos alertas do Grafana e
roda um `claude -p` que consulta o Grafana pelo MCP e entrega o relatório
pela `entrega-matrix` (ADR 0047). O que o ensaio fixou vale aqui: o aviso
não depende do investigador, as fontes são checadas antes de gastar, e o
que limita fica fora do modelo (uma por vez, tempo com SIGINT, teto de
custo, autorização).

No lab, a rede `investigacao` do compose não era interna, e o investigador
saía por ela para qualquer destino: a LAN, a tailnet pelo LXC, a internet.
Na produção, a `investigacao` é interna (ADR 0047), mas o investigador
precisa alcançar a API da Anthropic e receber o webhook do Grafana. O modelo
não tem shell nem web (`--tools ""`); quem fala com a rede é o binário do
CLI, que no ensaio baixou configuração remota mesmo com o tráfego não
essencial desligado.

## Decisão

- **Nenhuma rede do investigador tem saída.** Ele está em três redes
  internas: `grafana-api` (o webhook do Grafana e o MCP), `investigacao` (o
  MCP e a entrega) e `saida-interna` (só o proxy). Prometheus e Loki, que
  respondem sem autenticação, ficam fora de todas.
- **A API da Anthropic só por um proxy com lista: o Smokescreen**, um
  container `saida` na `saida-interna` e numa rede com saída, só dele. Ele
  deixa passar o `CONNECT` só para `observabilidade_saida_dominios`
  (`api.anthropic.com`) e recusa IP privado, de loopback, link-local e a
  faixa da tailnet, mesmo que um domínio da lista resolva para eles. O
  `HTTPS_PROXY` vai só no ambiente do `claude -p`. Proxy fora é
  investigação que falha, não saída aberta; o aviso chega igual.
- **O MCP também não sai.** Fica na `grafana-api` e na `investigacao`: o
  token do Grafana não tem por onde deixar o LXC.
- **O Grafana não entra na `investigacao`:** chega ao investigador pela
  `grafana-api` e não alcança a porta da entrega, então não posta na sala.
- **O role confere o isolamento a cada aplicação**, de dentro do
  investigador: a API pelo proxy responde, outro domínio leva `407`, e sem
  proxy não há conexão (`conferir-saida`). E as fontes pelo MCP, sem modelo
  (`conferir-fontes`).
- **Smokescreen v1.0.1, binário do release, conferido pelo SHA-256 do
  `SHA256SUMS`,** numa imagem `scratch` construída no LXC, como a da
  entrega. Proxy CONNECT feito para isso (controle de saída na Stripe),
  mantido, com a recusa de IP interno embutida.
- **O que o ensaio fixou entra como no lab:** usuário, `HOME` e
  configuração vazios; só as ferramentas do MCP; CLI fixo por versão e
  SHA-256 do manifesto assinado; uma investigação por vez; 10 min com SIGINT;
  `--max-budget-usd 1.50`; zero autorizações ao nascer; junção de 30 min,
  com o reenvio da rota do investigador em 2 min, abaixo dela; rota irmã
  sem aviso de resolvido; nada do relatório nem das anotações no log.
- **O token do Grafana para o MCP nasce no LXC, pela API, não no vault.** O
  Grafana não aceita um token escolhido: no vault, ele seria um passo
  manual a cada recriação. O role cria a conta `mcp-leitura` como Viewer,
  confere o papel a cada aplicação, testa o token do arquivo e só cria
  outro se ele não valer. O HMAC do webhook e o token de quem chama o MCP
  também nascem no LXC. Do vault vem só o token do `claude setup-token`,
  que só o navegador do responsável gera.

## Alternativas descartadas

- **Rede com saída comum, como no lab:** o CLI alcançaria a LAN, o Proxmox e
  qualquer host da internet. Depende só de o modelo não ter ferramenta de
  rede, e não protege de um CLI que mude de comportamento numa versão nova.
- **Regras de nftables no LXC, como o filtro do runner (ADR 0027):** sem
  imagem nova, mas por IP e porta. Deixaria passar qualquer HTTPS público,
  e as regras teriam de conviver com as cadeias do próprio Docker.
- **tinyproxy:** filtra por nome, mas não recusa um nome que resolva para IP
  interno, e fixar a versão dependeria do pacote do Alpine, que some do
  espelho quando sai a revisão seguinte.
- **Smokescreen v2 (a `main` deles):** ainda sem tag, e muda o formato do
  ACL.
- **Token do Grafana no vault:** passo manual sem ganho; o token só vale
  dentro do LXC.

## Consequências

- Domínio novo que o CLI passe a exigir aparece como recusa no log do
  `saida` e como `claude_sem_resultado` no investigador: entra em
  `observabilidade_saida_dominios`, conferido antes.
- O release do Smokescreen não é assinado. O hash prova que o binário é o
  mesmo que estava no GitHub quando foi fixado, não quem o publicou.
- O build do investigador e da saída precisa de `downloads.claude.ai` e do
  GitHub, só ao construir.
- O conteúdo dos logs na janela vai à Anthropic, como no lab (plano, etapa
  2). A cota gasta é a da assinatura do responsável, e o teto de custo é
  conferido entre turnos.
- Testar os casos de saída com a junção de 30 min juntaria tudo num
  incidente; os testes rodam com `-e observabilidade_investigador_juncao_s=60`
  e a aplicação normal a devolve (`ansible/docs/observabilidade.md`).
