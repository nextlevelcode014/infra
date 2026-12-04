# 0037. A observabilidade leva ao infra o que o ensaio fixou

- **Status:** Aceita
- **Data:** 2026-12-04

## Contexto

As etapas 1 a 3 do [plano de observabilidade](../planos/observabilidade.md)
foram ensaiadas no `lab` (lab#25 a lab#31). O plano manda registrar em ADR,
junto da implementação, as decisões duradouras confirmadas pelo ensaio. A
etapa 5 começa com um LXC de Prometheus, Loki e Grafana no Proxmox e um alvo
só: o Caddy da VPS.

## Decisão

- **Logs pelo journal, não pelo socket do Docker.** O Alloy lê o journal
  somente leitura, sem root, só com o grupo `systemd-journal`. O socket,
  mesmo montado `:ro`, dá controle do Docker e portanto do host.
- **Rótulos só `servico` e `ambiente`, postos pelo coletor.** Status,
  caminho, nível e IDs ficam no conteúdo e se filtram na consulta. O rótulo
  `job` do Alloy e o `service_name` do Loki 3 são desligados na
  configuração. Duas instâncias do mesmo software se distinguem pelo
  `servico` (`caddy-vps`), não por um terceiro rótulo.
- **Métricas buscadas pelo Prometheus, não enviadas pelo alvo.** Quando o
  alvo cai, o `up` dele vai a `0`. Com envio, as séries só somem, e no
  ensaio isso tirou a instância da regra sem aviso. Toda regra sobre a série
  de um serviço vem com uma regra sobre o `up` dele.
- **Sem backup do histórico.** A configuração volta do Git e do vault. As
  métricas e os logs se perdem com o LXC, até haver uma janela de
  investigação que justifique guardar.
- **Portas na tailnet, abertas por grant.** O Loki não tem autenticação:
  a porta dele fica no IP Tailscale do LXC, e a ACL diz quem chega
  (`tag:observabilidade`). O LXC usa `ip_nonlocal_bind` para o Docker
  publicar no IP Tailscale mesmo antes de ele existir no boot.

## Alternativas descartadas

- **Alloy coletando as métricas na VPS e enviando ao Prometheus:**
  dispensaria a porta de métricas na VPS, mas o `up` deixaria de existir
  do lado do Prometheus. Se o Alloy caísse, o Caddy sumiria dos painéis sem
  alerta.
- **Um rótulo `host` ou `instancia`:** mais um rótulo multiplica os streams
  do Loki, e o `servico` já separa as instâncias que existem hoje.
- **Backup Borg dos volumes:** o histórico ainda não tem uso que justifique
  o espaço e o restore ensaiado. A decisão volta quando houver uma janela
  de investigação definida.
- **Bind no IP Tailscale sem `ip_nonlocal_bind`:** o container falharia no
  boot com `cannot assign requested address` e não tentaria de novo, como já
  aconteceu com o Caddy do Pi.

## Consequências

- Alvo novo entra em `observabilidade_alvos` (métricas) ou `alloy_unidades`
  (logs), sempre com um grant na ACL.
- O Alloy não tem `up`: se ele parar, os logs só param de chegar. Por isso
  vale um alerta sobre a ausência de logs de um serviço que responde.
- Perder o LXC é perder o histórico. Recriar segue `ansible/docs/observabilidade.md`.
- O Loki sem autenticação aceita de quem chega à porta não só o envio, mas
  a consulta e a exclusão de logs. Com uma fonte só (a VPS) o efeito é
  pequeno. Antes da segunda fonte, a porta de fora passa a aceitar só o
  envio, por um proxy na frente do Loki.
