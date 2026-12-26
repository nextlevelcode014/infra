# 0073. O site é arquivo estático no Caddy da VPS, sem CDN, Anubis ou log de acesso

- **Status:** Aceita
- **Data:** 2026-12-26

## Contexto

O site é HTML pronto, gerado por um build. Servi-lo na infra própria (#237)
tira um terceiro do caminho entre ele e quem lê. A VPS já tem um Caddy
público, na frente do Forgejo e da página de status. O site promete a quem lê
que não rastreia e que não carrega nada de fora.

## Decisão

- **O Caddy da VPS serve a pasta,** sem container nem servidor novo.
- **O build roda no computador, a partir de um commit.** A VPS só recebe os
  arquivos: não precisa de `bun`, do código do site nem de acesso ao Forgejo.
- **Cada versão numa pasta, e um link para a que está no ar.** Trocar o link é
  atômico, e voltar atrás é apontá-lo para a pasta anterior.
- **Sem CDN.** Quem termina o TLS de uma CDN vê todo visitante e pode pôr
  cookie próprio, o que quebraria a promessa do site.
- **Sem Anubis.** Ele protege o que custa caro para gerar. Arquivo estático é
  barato, e a prova de trabalho exigiria JavaScript e afastaria buscadores.
- **Sem log de acesso.** O IP de quem lê não é guardado. A exceção é o log de
  erro do Caddy, comum a todos os sites, que registra um 5xx.
- **A página 404 não usa `handle_errors`.** Ele vale para o servidor `:443`
  inteiro: o motivo de um 502 dos outros sites sairia do log.
- **O apex e o `www` respondem os dois,** sem redirecionar. O navegador guarda
  um redirecionamento permanente por tempo indefinido, e inverter o sentido
  de um deles poderia prender o visitante num laço. O `rel=canonical` das
  páginas diz qual é o principal.

## Alternativas descartadas

- **Build na VPS:** poria o `bun` e as dependências do site, código de
  terceiros, na máquina que atende a internet.
- **Container com servidor web:** mais uma imagem para atualizar, e o Caddy
  continuaria na frente.
- **`rsync` por cima da pasta no ar:** durante o envio, o visitante pegaria
  página nova com arquivo velho, e não haveria versão para voltar.

## Consequências

- Publicar ainda é um comando depois do merge. Fazer isso sozinho é a próxima
  etapa (#235), com ADR próprio.
- A VPS fora derruba o site junto com o `forge` público.
- As requisições do site entram na conta do SLO do Forgejo, que mede o Caddy
  da VPS inteiro ([0072](0072-slos-pelas-requisicoes-reais-dos-caddys.md)).
  Como são rápidas e sem erro, elas diluem as falhas do Forgejo e deixam
  menos sensíveis os alertas do SLO e os de limite fixo (*Taxa de erros 5xx
  alta* e *Latência alta*), que somam o mesmo Caddy. Com pouco tráfego o efeito é pequeno; se ele crescer
  perto do volume do Forgejo, a medida do 0072 precisa ser revista.
