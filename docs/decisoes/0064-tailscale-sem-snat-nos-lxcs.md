# 0064. Tailscale sem SNAT nos LXCs

- **Status:** Aceita
- **Data:** 2026-12-16

## Contexto

De 13/12/2026, 13:58 UTC, a 16/12, o Loki não recebeu log de nenhuma fonte
(#176). A `loki-entrada` escolhe o tenant pelo IP Tailscale de origem
(ADR 0041) e passou a ver todas as conexões vindo de `172.18.0.1`, o
gateway da rede do compose. Nenhuma bateu com a lista, e todo envio levou
`403`.

A causa é o SNAT que o Tailscale faz no tráfego que ele encaminha
(`--snat-subnet-routes`, ligado por padrão): ele marca o que entra pelo
`tailscale0` na `FORWARD` e faz `MASQUERADE` na `ts-postrouting`. A porta
publicada pelo Docker é encaminhada para o kernel (DNAT do `tailscale0`
para a bridge do compose), então cai nessa regra. O LXC 205 e o Pi
mostraram `"NoSNAT": false` e a `MASQUERADE` com contador.

Por que só no dia 13: o Tailscale do LXC subiu de 1.106.4 para 1.106.5 às
08:28 e refez as regras, mas o conntrack guarda o NAT decidido quando cada
conexão abriu, e os Alloys mantêm a conexão viva. As novas só nasceram com
o SNAT quando o `observabilidade.yml` do #224 reiniciou a `loki-entrada`.
Não se sabe se a 1.106.5 mudou essas regras ou se elas já existiam antes.

## Decisão

- **`--snat-subnet-routes=false` nos LXCs da tailnet.** Nenhum anuncia rota
  de sub-rede, e todos têm Docker publicando no IP Tailscale.
- **Pelo `tailscale set`, num role próprio (`tailscale_sem_snat`),** que lê
  `tailscale debug prefs` e só grava se for preciso. O `up` exigiria
  repetir todas as outras preferências.
- **No `tailscale_args` do grupo `lxc` também,** para LXC novo nascer certo e
  para o `up` do `artis3n` não recusar: ele exige mencionar toda preferência
  que não é a padrão.
- **Playbook próprio (`tailscale-sem-snat.yml`),** além do `lxc.yml`, para a
  correção não arrastar o resto da base (o `docker_daemon` do ADR 0062, pelo
  `lxc_dns`).
- **O Pi fica para o #229.** Ele tem o mesmo SNAT, mas o SearXNG e o
  qBittorrent publicam pela netns do gluetun, onde a regra de prioridade 101
  manda a tailnet para o túnel. Sem o SNAT, a resposta a `100.x` iria para a
  ProtonVPN.

Regra para o que vier: serviço em container que decide pelo IP de origem
(lista de clientes, tenant, limite por IP) só funciona sem esse SNAT. LXC
novo já nasce assim; outro host com Docker na tailnet entra no role depois
de conferir o caminho de volta dos containers dele.

## Alternativas descartadas

- **`network_mode: host` na `loki-entrada`:** sem NAT no caminho, mas ela
  deixa de achar o `loki` pelo nome do compose, e o Loki teria de ser
  publicado em `127.0.0.1`. Conserta um container e deixa os outros vendo
  `172.x`.
- **Desligar o SNAT só no LXC 205:** menor, mas os outros LXCs continuariam
  com a origem errada no log e no limite por IP (o ntfy junta todo cliente
  direto num visitante só), e o próximo serviço que filtrar por IP repetiria
  o diagnóstico.
- **Incluir o Pi já:** o risco do gluetun não foi medido, e o que quebraria
  (o `searxng.lab`) falharia por timeout, sem erro.
- **`userland-proxy: false` no Docker:** não muda nada aqui. O DNAT já pega
  o tráfego; a troca de origem é do Tailscale, depois dele.
- **Alerta novo para "Loki sem receber de fonte nenhuma":** as regras
  *Fonte sem logs* da `vps` e do `pi` (críticas) já cobrem o caso, e o
  investigador achou a causa em 11 minutos no dia 13 (incidente 7). O que
  faltou foi agir sobre o aviso, não o aviso.

## Consequências

- Quem chega direto a um container dos LXCs passa a ser visto pelo IP
  Tailscale real (o app do ntfy, os Alloys na `loki-entrada`, o SSH do
  Forgejo). Atrás do Caddy do Proxmox, o container vê o IP Tailscale do LXC
  do Caddy no lugar de `172.x`. O do usuário segue no `X-Forwarded-For`, e
  nenhum app dos LXCs confia nele só por faixa privada: o Forgejo confia em
  `127.0.0.1`, e o Vaultwarden e o ntfy aceitam o cabeçalho de qualquer
  origem.
- Nenhuma regra dos LXCs estava amarrada a `172.x` (levantado em 16/12).
- Depois de aplicar, conexão já aberta segue com o NAT antigo até fechar:
  o container que decide pela origem precisa reiniciar.
- Reverter pede a ordem certa: o código primeiro, depois o `set` de volta
  em cada LXC, antes de qualquer `lxc.yml` (`docs/tailscale-sem-snat.md`,
  "Voltar atrás").
