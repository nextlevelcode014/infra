# 0043. Cada fonte de logs tem a sua regra *Fonte sem logs*

- **Status:** Aceita, complementada pela 0049
- **Data:** 2026-12-05

## Contexto

O ADR 0038 previu que uma fonte nova de logs ganharia uma consulta na regra
*Fonte sem logs*, ao lado da do Caddy da VPS. Depois, o ADR 0041 pôs cada
fonte num tenant, lido por uma fonte de dados própria (`loki-<tenant>`).

A segunda fonte, o Pi (#172), mostrou duas diferenças. A consulta de cada
fonte vai a uma fonte de dados diferente. Numa regra só, a condição teria
de juntar as consultas por expressões. E o sinal de vida muda de fonte
para fonte. No Caddy da VPS, o tráfego dá ~1 linha/s. No Pi, o sinal é o
systemd, cujas linhas regulares vêm quase todas do timer do `disk-guard`,
de 5 em 5 min: sem elas, o maior intervalo medido em 72 h foi de ~10 min.

## Decisão

- **Uma regra por fonte:** uid `infra-logs-<tenant>` e título
  `Fonte sem logs (<tenant>)`. O título é o que o aviso do ntfy mostra
  primeiro, e diz de qual host é. A regra da VPS mantém o uid `infra-logs`
  e passa ao título `Fonte sem logs (vps)`.
- **Cada regra lê só a fonte de dados do tenant dela,** com um `servico`
  que escreva bem mais de uma vez por janela de 15 min. A escolha vem de
  uma medição no host, e o comentário da regra diz de onde vem o sinal.

## Alternativas descartadas

- **Uma consulta a mais na regra que já existe (ADR 0038):** junta fontes
  de dados diferentes numa condição só, e o aviso deixa de dizer o host no
  título.
- **Uma regra que olha todos os tenants de uma vez:** exigiria a consulta
  multi-tenant que o ADR 0041 descartou.

## Consequências

- Fonte nova de logs ganha uma regra própria, copiada da regra de uma
  fonte que já existe, com outro tenant e outro `servico`. Complementa o
  ADR 0038 no lugar da consequência que previa uma consulta a mais.
- Quem muda o que escreve o sinal de vida de uma fonte confere a regra
  dela. No Pi, espaçar o `disk-guard` para mais de 15 min faz a
  *Fonte sem logs (pi)* disparar com o Pi saudável.
- Há uma regra a mais por fonte na pasta *Infra*.
