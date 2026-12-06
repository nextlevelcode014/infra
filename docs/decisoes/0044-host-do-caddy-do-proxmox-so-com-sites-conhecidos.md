# 0044. O rótulo `host` do Caddy do Proxmox guarda só os sites conhecidos

- **Status:** Aceita
- **Data:** 2026-12-06

## Contexto

O painel *Caddy do Proxmox* somava todos os sites, com as conexões longas
(ntfy, Jellyfin) junto, e não servia de linha de base (#170, ADR 0042). O
`per_host` do Caddy acrescenta o rótulo `host` às métricas HTTP, e cada par
site e status que acontece vira um histograma de ~50 séries.

O Caddy limita esse rótulo aos hosts da configuração e põe o resto em
`_other`. Mas o site do Proxmox é o curinga `*.lab`, e para o Caddy todo
nome sob ele é configurado. Três requisições a nomes inexistentes viraram
três valores de `host`, e cada nome novo, até um erro de digitação, acrescenta
séries que ficam até o próximo reload do Caddy. Só a tailnet alcança esse
Caddy, então o risco depende de um cliente nosso, mas não tem teto.

## Decisão

- **`per_host` no Caddy do Proxmox,** e o painel separa taxa, status e p95
  por site, com as conexões longas num p95 à parte.
- **O Prometheus guarda só os sites conhecidos.** Um `metric_relabel_configs`
  de `keep` no alvo `caddy-proxmox` aceita `host` vazio, `_other` e os nomes de
  `observabilidade_caddy_proxmox_hosts`. Essa lista junta os sites escritos
  no Caddyfile e as rotas de `caddy_lab_pi_routes`, a mesma variável que o
  Caddyfile lê.

## Alternativas descartadas

- **Aceitar o risco:** só cliente da tailnet cria nomes, mas um scanner ou um
  app com defeito num aparelho nosso faria o disco do Prometheus crescer sem
  aviso.
- **Trocar o host desconhecido por um valor fixo no Prometheus:** duas
  séries com os mesmos rótulos no mesmo scrape colidem, e o Prometheus
  descarta amostras com erro.
- **Sem `per_host`:** o painel continua sem dizer qual site ficou lento.

## Consequências

- Site novo feito à mão no Caddyfile do Proxmox entra também em
  `observabilidade_caddy_proxmox_hosts`; senão as métricas dele somem do
  painel sem erro. Os comentários nos dois lugares dizem isso. Rota nova
  do Pi em `caddy_lab_pi_routes` entra sozinha.
- O 404 de um nome inexistente não aparece no painel. Fica no Caddy em
  memória até o reload, sem chegar ao disco do Prometheus.
- O Caddy da VPS e o do Pi seguem sem `per_host`. Se ganharem, o alvo
  deles precisa de lista própria.
