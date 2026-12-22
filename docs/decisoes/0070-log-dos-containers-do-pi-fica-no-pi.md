# 0070. O log dos containers do Pi fica no Pi, com limite

- **Status:** Aceita
- **Data:** 2026-12-22

## Contexto

O Docker do Pi gravava o log dos containers em `json-file` sem limite. O
ADR 0049 definiu como um container chega ao Loki, mas não quais do Pi
deveriam ir (#173). O log desses serviços pode trazer dado de uso: domínios
consultados, nomes de arquivo, contas.

## Decisão

- **Nenhum container do Pi vai ao Loki.** Do Pi seguem indo só o kernel e o
  systemd.
- **O log fica no `json-file`, com 3 arquivos de 10 MB por container,** como
  na VPS, no `docker_daemon_config` do grupo.

## Alternativas descartadas

- **Enviar todos:** centraliza dado de uso e aumenta o volume do Loki sem
  uma pergunta que ele responda.
- **Enviar só o `gluetun`:** é o melhor candidato, porque o log diz por que a
  VPN caiu e traz pouco dado pessoal. Sem uma falha a explicar, não paga o
  driver, a entrada no Alloy e a regra *Fonte sem logs* que o ADR 0049 pede.
- **Driver `local`:** também limita, mas mudaria o formato sem ganho aqui.

## Consequências

- O histórico de um container some quando ele é recriado e, antes disso,
  passa a guardar só os últimos 30 MB.
- Um container do Pi só vai ao Loki com um motivo registrado, e pelo caminho
  do ADR 0049: ele sozinho, pelo nome.
- O limite vale para container criado depois dele. Os que já existem são
  recriados à mão (`ansible/docs/docker-daemon.md`).
