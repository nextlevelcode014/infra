# 0079. O Forgejo é medido num servidor interno do Caddy da VPS

- **Status:** Aceita
- **Data:** 2026-12-29
- **Aceite:** no merge do PR que a traz.

## Contexto

O [0072](0072-slos-pelas-requisicoes-reais-dos-caddys.md) mede o Forgejo pelo
Caddy da VPS inteiro, porque quase todo o tráfego era dele. O Matrix
([0078](0078-servidor-matrix-proprio-com-tuwunel.md)) muda isso: cada
aplicativo aberto segura uma requisição por dezenas de segundos, à espera de
novidade, e ela conta como lenta na *Latência alta* e no SLO do Forgejo.

## Decisão

- **O `forge` passa por um segundo servidor do mesmo Caddy,** em `127.0.0.1`,
  entre o `:443` e o Anubis. As métricas ganham `server="forge"`, um valor que
  vem da configuração e que nenhum cliente cria.
- **O SLO do Forgejo e a *Latência alta* leem só esse servidor.**
- **A *Taxa de erros 5xx alta* continua com todos os sites,** pelo `:443`. Um
  Matrix ou uma página de status com erro ainda avisa.

O resto do 0072 continua valendo.

## Alternativas descartadas

- **`per_host` com os nomes exatos no lugar do curinga:** barra o nome
  inventado, mas o rótulo guarda o `Host` como veio, com a porta. No ensaio,
  cada `forge…:<texto>` virou uma série nova, e a memória do Caddy cresceu
  junto. Também emitiria certificados novos no caminho público.
- **Passar o Matrix pelo servidor interno, e não o forge:** o `:443` continuaria
  contando a espera dele, e a conta do Forgejo viraria uma subtração.
- **Medir pelo log:** o SLO pede 30 dias de contagem, e o Loki não é o lugar
  dela.

## Consequências

- O forge tem um salto local a mais, dentro do mesmo processo.
- Os outros sites continuam somados entre si, e a lentidão deles não avisa.
  Quem precisar de medida própria ganha um servidor interno igual.
- O `servers` do Caddyfile tem que repetir o endereço do `bind`. Se não casar,
  o Caddy não reclama e o SLO fica sem dado; um teste confere os dois.
- No log de erro do forge, o `remote_ip` é `127.0.0.1`. O cliente está no
  `client_ip`.
- O SLO do Forgejo recomeça a janela de 30 dias. Nos primeiros dias, cada
  parada pesa mais no orçamento.
- O site ([0073](0073-site-estatico-no-caddy-da-vps.md)) e o Matrix (0078)
  deixam de contar no SLO do Forgejo, como os dois registravam.
