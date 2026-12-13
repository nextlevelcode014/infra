# 0060. O log do Caddy do Proxmox guarda só o começo do caminho e vai num tenant próprio

- **Status:** Aceita
- **Data:** 2026-12-13

## Contexto

O #176 pede no Loki o journal do host do Proxmox e o log de acesso do Caddy
dele, os dois no tenant `proxmox`. Duas coisas não cabem nesse desenho:

- **São duas máquinas.** O Caddy roda num LXC, com IP Tailscale próprio, e a
  `loki-entrada` escolhe o tenant pelo IP de origem (ADR 0041).
- **O filtro do ADR 0036 tira só a query string.** Ele foi feito para o
  Forgejo, que aceita token nela. O `*.lab` atende serviços que põem o
  segredo no próprio caminho: o link de compartilhamento do Immich
  (`/share/<chave>`) e o do Nextcloud (`/s/<token>`). O caminho também traz
  nome de arquivo. Esse log vai ao Loki e pode chegar à Anthropic pelo
  investigador.

## Decisão

- **Do `uri` fica só o primeiro trecho do caminho** (`/share`, `/api`), no
  log de acesso e no log padrão, onde sai o de erro. O filtro aceita só
  letras, números, `.`, `_` e `-` nesse trecho e descarta o resto; o que não
  começa com `/` sai vazio. Cabeçalhos e `user_agent` seguem o ADR 0036.
- **O LXC do Caddy escreve no tenant `caddy-proxmox`,** com o Alloy do role
  `alloy` no Docker que ele já tem. O host fica com o tenant `proxmox`, que
  entra em outra mudança.
- **A *Fonte sem logs (caddy-proxmox)* é `aviso`.** O sinal de vida são os
  monitores do Uptime Kuma, que passam por esse Caddy a cada minuto. Se o
  Kuma ou a VPS para, ela dispara com o Caddy saudável.

## Alternativas descartadas

- **Um tenant `proxmox` para os dois:** quem tomasse o Caddy, que recebe
  requisições de fora da máquina, escreveria linhas falsas em nome do kernel
  do host.
- **Tirar só os caminhos conhecidos** (`/share/`, `/s/`): serviço novo, ou
  rota nova numa atualização, vazaria sem aviso. É o motivo do ADR 0036 para
  não listar chaves da query string.
- **Filtrar no Alloy:** o journal do LXC guardaria o valor cru.
- **Sem o `uri`:** o primeiro trecho separa a API da interface e não leva
  segredo nos serviços de hoje.

## Consequências

- O log diz site, método, status, duração e a área do serviço, não o
  endpoint. Diagnóstico que dependa do caminho inteiro usa o log do próprio
  serviço.
- Serviço novo no `*.lab` que ponha segredo já no primeiro trecho
  (`/<token>`) pede rever o filtro.
- As linhas de erro de antes do filtro, com o caminho inteiro e os
  cabeçalhos, continuam no journal do LXC. A primeira leitura do Alloy volta
  12 h e as levaria: sem o volume do Alloy, o `alloy-caddy.yml` encurta o
  `alloy_max_age` para 1 min, e a execução seguinte repõe o padrão.
- O Caddy reserva do Pi continua sem log de acesso. Se ganhar, leva este
  filtro, porque atende os mesmos serviços.
