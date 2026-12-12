# 0057. O Grafana confere os plugins só com a chave embutida no binário

- **Status:** Aceita
- **Data:** 2026-12-12
- **Fonte:** #162

## Contexto

Com o ADR 0039, todo plugin do Grafana vem da imagem. Sobrou uma chamada de
rotina ao grafana.com: a cada 10 dias, ele baixa as chaves públicas que
conferem a assinatura dos plugins. O 0039 deixou isso em aberto, por faltar
saber se desligar a busca afeta os plugins da imagem.

O código do Grafana 13.3.2 responde:

- **A assinatura dos plugins da imagem é conferida de verdade.** Os de
  `plugins-bundled` entram como externos, sem a isenção dos que fazem parte
  do núcleo. Sem a chave certa, um deles não carrega.
- **Com a busca desligada, vale só a chave embutida no binário.** A que
  estiver guardada no banco é ignorada.
- **Um banco novo já funciona assim.** A primeira subida grava a chave
  embutida e conta os 10 dias a partir dali. Em 04/12/2026, menos de 1 h
  depois de o LXC ser recriado, o Prometheus e o Loki da imagem carregaram
  (#163): pelo código, só com a chave embutida.

## Decisão

Desligar a busca, com `GF_PLUGINS_PUBLIC_KEY_RETRIEVAL_DISABLED=true`. A
conferência da assinatura continua ligada.

## Alternativas descartadas

- **Deixar a busca ligada:** a chave baixada só serviria a plugin assinado
  com outra chave, que o 0039 não deixa entrar. Seria uma saída para a
  internet sem uso.
- **Dispensar a assinatura** (`allow_loading_unsigned_plugins`): não serve
  nem como saída de emergência. Ela só libera plugin sem assinatura; um
  assinado com chave que o Grafana não tem continua recusado.

## Consequências

- A chave passa a acompanhar a tag da imagem, como os plugins (ADR 0005).
  Troca ou revogação de chave pela Grafana só chega com uma tag nova.
- Ao trocar a tag, a conferência dos `gpx_` (`ansible/docs/observabilidade.md`,
  "Medir") também mostra se a chave embutida serve aos plugins dela.
- Plugin de fora da imagem, que já pediria um ADR novo, precisa estar
  assinado com a chave embutida, ou esta decisão é revista.
- O Grafana ainda pode sair para a internet quando alguém usa a interface:
  o avatar do usuário vem do Gravatar (#210).
