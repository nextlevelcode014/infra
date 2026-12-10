# 0049. Log de container vai ao Loki pelo driver journald, escolhido pelo nome

- **Status:** Aceita
- **Data:** 2026-12-08

## Contexto

De 04/12 a 06/12/2026 o SMTP recusou o e-mail do Uptime Kuma e ninguém
soube até um ensaio (#186). A falha de um aviso só aparece no log do
próprio Kuma, um container da VPS. O Alloy da VPS lê só o journal, escolhe
o que envia pela unidade do systemd e não tem o socket do Docker, de
propósito: o socket daria a ele o controle do host. O Docker da VPS grava o
log dos containers em `json-file`.

O Kuma saudável quase não loga. Em ~36 h de log (07 e 08/12/2026), as
linhas regulares vieram do backup das 03:00, que para e sobe o container
todo dia; o resto foram quedas de monitor e logins.

## Decisão

- **O container cujo log precisa ir ao Loki usa o driver `journald`,** no
  `logging:` do compose, com `tag` fixa. Só ele: o padrão da VPS segue
  `json-file`. O `docker logs` continua funcionando pelo cache do Docker
  (*dual logging*, padrão desde o Docker 20.10).
- **O Alloy escolhe pelo nome do container junto com a unidade**
  (`alloy_containers`): `_SYSTEMD_UNIT=docker.service` e
  `CONTAINER_NAME=<container>`. As linhas de todos os containers com
  `journald` chegam como `docker.service`, e o `CONTAINER_NAME` qualquer
  processo do host escreve; o `_SYSTEMD_UNIT` é o journald que põe. Os dois
  juntos, só o dockerd produz. Container fora da lista não vai ao Loki,
  mesmo que passe a usar o `journald`.
- **As cores ANSI saem no Alloy,** antes das remoções de segredo, para um
  código de cor no meio não esconder um valor delas.
- **Regra de alerta que já diz a causa não vai ao investigador.** Ela leva
  o rótulo `investigar: nao`, e a rota do investigador o exclui. As
  primeiras são as duas do Kuma: na *Aviso do Kuma falhou*, a linha do log
  já diz o canal e o motivo; na *Fonte sem logs (vps: uptime-kuma)*, a
  causa é o backup ou o driver, e a janela de 26 h passa das 6 h que o MCP
  do investigador consulta. Cada investigação gasta uma autorização.
- **Fonte quieta tem a janela da *Fonte sem logs* medida pelo sinal de vida
  que ela tem.** O `uptime-kuma` está no tenant `vps`, cuja regra (ADR 0043)
  já cobre o Alloy e o caminho até o Loki; a *Fonte sem logs
  (vps: uptime-kuma)* cobre o driver do container, com 26 h, pelo começo diário
  que o backup provoca. 15 min dispararia toda noite. A regra de um
  container leva o uid `infra-logs-<tenant>-<servico>` e o título
  `Fonte sem logs (<tenant>: <servico>)`: o título continua dizendo o host,
  e o uid não colide com o de um tenant.

## Alternativas descartadas

- **Socket do Docker no Alloy** (`loki.source.docker`): daria ao Alloy, e a
  quem o tomasse, o controle do host. É o que o role evita desde o começo.
- **Ler os arquivos do `json-file`** (`/var/lib/docker/containers`): pede
  montar o diretório de todos os containers no Alloy, com o log de todos
  eles legível, e a escolha passa a ser pelo ID do container, que muda a
  cada recriação.
- **`journald` como padrão do Docker da VPS:** mandaria ao journal o log de
  todos os containers, incluindo o AutoKuma, que despeja segredos quando um
  arquivo falha ao parsear. O journal é do host, e o filtro do Alloy só
  protege o Loki.
- **Log em JSON do Kuma** (`UPTIME_KUMA_LOG_FORMAT=json`): sem cor e uma
  linha por chamada, mas o `JSON.stringify` de um `Error` sai `{}`, e o
  motivo da falha do Matrix se perderia.
- **Investigador também para a falha do aviso:** gastaria uma autorização
  para descobrir o que a linha do log já diz.

## Consequências

- Container novo no Loki: `logging: driver: journald` com `tag` no compose
  dele, uma entrada em `alloy_containers` do host e a regra *Fonte sem
  logs* da fonte, com a janela medida. Aplica-se o Alloy **antes** de
  recriar o container: o Alloy antigo descartaria as primeiras linhas e
  guardaria o cursor depois delas. Os containers do Pi (#173) seguem este
  caminho.
- Trocar o driver recria o container. O log de antes fica no `json-file`
  antigo, que some com ele.
- Quem muda o horário ou a frequência do backup do Kuma confere a *Fonte
  sem logs (vps: uptime-kuma)*.
- O log do container passa a ficar também no journal do host, com a
  retenção do journal.
- Regra nova decide se leva `investigar: nao`. Sem o rótulo, vai ao
  investigador, como antes.
