# 0071. Todo alerta tem um runbook, que o investigador também recebe, e o postmortem fica no `ops`

- **Status:** Aceita
- **Data:** 2026-12-23

## Contexto

O aviso de um alerta dizia o que disparou, mas não o que fazer. O
conhecimento de cada um estava espalhado em comentários da regra e nos guias,
e o investigador (ADR 0048) partia do zero a cada incidente. Depois de uma
queda, nada pedia registrar a causa nem o que mudar (#234).

## Decisão

- **Toda regra de alerta tem `runbook_url`,** para um arquivo que existe.
  Regras com a mesma resposta dividem um runbook, como as *Fonte sem logs*.
  O `test_investigador.py` recusa regra sem runbook e runbook sem regra.
- **Os runbooks moram com o investigador,** em
  `ansible/roles/observabilidade/files/investigador/runbooks/`, e entram na
  imagem dele. Uma fonte só para a pessoa, pelo link do aviso, e para o
  modelo, no prompt.
- **Da `runbook_url` do webhook, o investigador usa só o nome do arquivo,** e
  só se a imagem tiver um com esse nome. Ele não busca a URL (não tem saída
  para isso) nem passa a anotação ao modelo: as demais continuam de fora.
- **O postmortem é uma issue no `ops`,** com o modelo e os critérios em
  `docs/postmortem.md`. O relato de um incidente não é público (ADR 0065).

## Alternativas descartadas

- **Runbooks em `ansible/docs/`:** é onde a pessoa procuraria, mas o texto é
  instrução para o modelo. Em `files/`, uma mudança nele já conta como código:
  aciona os testes e a revisão, e troca a tag da imagem.
- **Wiki do Forgejo:** fora do PR, a regra e o runbook divergem sem aviso, e
  o investigador precisaria de rede para ler.
- **Postmortem em `docs/incidentes/`:** o repo é público.

## Consequências

- Mudar um runbook reconstrói a imagem do investigador na próxima aplicação.
- O link abre no Forgejo. Com ele fora do ar, o runbook se lê no clone local.
- Alerta novo pede runbook no mesmo PR.
