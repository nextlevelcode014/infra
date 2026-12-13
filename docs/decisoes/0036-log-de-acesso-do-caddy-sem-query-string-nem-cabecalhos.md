# 0036. O log de acesso do Caddy sai sem query string nem cabeçalhos

- **Status:** Aceita, complementada pela 0060
- **Data:** 2026-12-04

## Contexto

A etapa 5 do [plano de observabilidade](../planos/observabilidade.md) começa
pelo log de acesso do proxy: no ensaio do `lab`, o caminho pedido e a origem
faltaram ao agente ([lab#29](https://forge.nextlevelcode.pro/nextlevelcode/lab/pulls/29)).
Nenhum Caddyfile tinha a diretiva `log`. O primeiro alvo é o Caddy da VPS,
no caminho do Forgejo (Caddy → Anubis → Forgejo), que recebe tráfego da
internet.

O log vai depois para o Loki e pode chegar ao modelo do investigador, então
o que entra nele precisa ser decidido antes. O Caddy já troca
`Authorization`, `Cookie` e `Set-Cookie` por `REDACTED`, mas grava o `uri`
inteiro e todos os outros cabeçalhos. O Forgejo aceita token na URL
(`?token=`, `?access_token=`), e um `Referer` pode trazer a query string de
outro site.

## Decisão

O log de acesso vai ao stderr, que o systemd leva ao journal, a fonte que o
Alloy leu no ensaio. Um filtro do próprio Caddy troca tudo depois do `?` do
`uri` por `?REDACTED` e apaga os cabeçalhos da requisição e da resposta. O
`User-Agent` volta como o campo `user_agent`, pelo `log_append`. Ficam
método, host, caminho, status, duração, tamanho, `remote_ip` e `client_ip`.

O log padrão leva o mesmo filtro, no bloco global. É nele que sai o log de
erro (`http.log.error`), que grava a requisição que falhou com o `uri`
inteiro e os cabeçalhos. Isso foi conferido no journal da VPS antes desta
mudança, e já acontecia sem o log de acesso.

Caddy que recebe a conexão direto do cliente não leva `trusted_proxies`. A
zona `nextlevelcode.pro` é "DNS only", então o `remote_ip` da VPS já é o
cliente. Caddy atrás de outro proxy precisa de `trusted_proxies` para o
`client_ip` vir certo.

## Alternativas descartadas

- **Apagar só as chaves conhecidas** (`token`, `access_token`): o filtro
  `query` do Caddy trabalha por chave, sem lista do que pode passar. Uma
  chave nova (de um serviço novo atrás do mesmo Caddy, ou de uma versão nova
  do Forgejo) entraria no log sem aviso. Perde-se a paginação (`?page=`),
  que pouco ajuda num diagnóstico.
- **Filtrar só no Alloy:** o filtro de segredo do Alloy cobre só os padrões
  listados, e o journal da VPS guardaria o valor cru de qualquer jeito.
- **Arquivo de log próprio:** pediria rotação e outra fonte no Alloy. O
  journal já tem retenção e é a fonte ensaiada.

## Consequências

- Regra para os próximos Caddys que ganharem log: o mesmo filtro, e
  `trusted_proxies` só onde houver proxy na frente.
- Um diagnóstico que dependa da query string precisa ser reproduzido, não
  lido do log.
- Entradas anteriores a esta mudança continuam no journal da VPS com o `uri`
  inteiro, até a retenção do journal apagá-las. A coleta do Alloy deve
  começar depois da aplicação.
- Cada requisição vira uma linha no journal, inclusive a consulta do runner
  ao Forgejo, a cada poucos segundos, e o `/api/healthz` do Uptime Kuma. O
  journald da VPS está no padrão: o teto de disco fica em cerca de 10% do
  disco, e há um limite de 10 mil mensagens por unidade a cada 30 s. Numa
  rajada acima disso, ele descarta tudo do `caddy` até o fim da janela,
  inclusive os erros. O volume ainda vai ser medido com a coleta real, e só
  depois disso se decide entre `log_skip` para esse tráfego e mudar o
  limite.
