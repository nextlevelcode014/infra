# 0063. O `agent` escreve no `claude-config` por branch e PR, e o git autenticado passa no Anubis para qualquer repo

- **Status:** Aceita
- **Data:** 2026-12-15
- **Fonte:** claude-config#66 (comentário de 14/12/2026)

## Contexto

O ADR 0058 deixou o `claude-config` só leitura para o `agent`: o repo
guarda as instruções e os hooks que limitam o próprio agente, e a ideia era
que ele não os mudasse. Na prática, toda mudança nesse repo passou a ser
escrita pelo agente na VM e levada à mão para o host (um commit num clone da
montagem, buscado com `git fetch ssh://agente.sbx/...`), e o PR saía com a
identidade humana. A restrição não impedia o agente de propor a mudança; só
tirava o PR do fluxo de sempre e punha um passo manual nele.

No Anubis da VPS, as regras de git por HTTPS citam o repositório pelo nome
(`(infra|lab)`). O fetch do `claude-config` caía no desafio, e a regra
genérica (`(data)/clients/git.yaml`) também não casou com o git da VM. Pela
leitura da regra, a causa provável: ela exige `Accept: */*`, `Cache-Control`
e `Pragma`, que o git manda no `info/refs`, mas não no `POST` do
`git-upload-pack`. Cada repo novo pediria
mais uma regra.

O git 2.47 tem o `http.proactiveAuth=basic`, que manda a credencial já no
primeiro pedido, sem esperar o 401. O Forgejo responde 401 a credencial
falsa até no `infra`, que é público (testado da VM em 14/12/2026), mas só
quando ela tem formato de credencial. Testado em 15/12/2026, contra o
`info/refs` do `infra`: `Basic`, `Bearer` ou `token` seguidos de um valor
qualquer, até `Basic !!!`, levam 401; `x`, `Bearer` e `token` sem valor
levam 200, servidos como anônimo. A regra da API (`forgejo-api-com-token`),
que só perguntava se o header existe, já deixava qualquer um passar do
desafio com `Authorization: x`.

## Decisão

- **O `agent` tem `write` no `claude-config`** (`vars/forgejo-repositorios.yml`),
  como no `infra` e no `lab`: branch, push e PR. A barreira é a mesma dos
  outros: a `main` recusa envio direto, só o `nextlevelcode` faz merge, e o
  merge confere o último commit do PR. O repo não tem CI, então a regra da
  `main` continua sem check obrigatório.
- **A montagem do `claude-config` na VM continua só leitura.** O agente
  trabalha num clone próprio; o que está em uso na sessão só muda depois do
  merge e da atualização no host.
- **Uma regra do Anubis (`forgejo-git-autenticado`) deixa passar o git por
  HTTPS de qualquer repositório, desde que venha com `Authorization` no
  formato `(basic|bearer|token) <valor>`:** `info/refs` (upload e receive),
  `git-upload-pack` e `git-receive-pack`. O Anubis não confere a
  credencial; quem decide é o Forgejo, pela permissão da conta no repo. Ela
  cobre a `forgejo-git-push` do ADR 0058, que sai.
- **A regra da API passa a exigir o mesmo formato**, fechando o furo do
  `Authorization: x`.
- **O git do `claude-config` (e de todo repo fora do `infra` e do `lab`) só
  passa com o `http.proactiveAuth`.** Sem ele, o primeiro pedido vai sem
  credencial e cai no desafio. Ligar a opção na VM é o passo 2 do
  claude-config#66, no playbook do sandbox; até lá, este ADR não muda o que
  o agente alcança pelo git, só pela API.
- **A `forgejo-git-push-discovery` (sem credencial) fica** até o playbook do
  sandbox ligar o `http.proactiveAuth`; sem ele, o push do `infra` cairia no
  desafio. As regras de fetch da CI também ficam: o runner busca sem
  credencial.

Substitui do ADR 0058 o item "O `claude-config` entra só leitura" e a regra
de envio só para o `infra` e o `lab`. Amplia a lista de exceções do Anubis
do ADR 0027, que pedia cada uma validada com os clientes reais: a validação
desta é a da aplicação, com o git da VM (o CEL não rodou num Anubis antes
do merge, porque a VM não baixa a imagem).

## Alternativas descartadas

- **Manter o `read` e o PR pelo host:** o passo manual não protegia nada que
  a revisão do PR não proteja, e tirava do Forgejo o registro de quem
  escreveu.
- **Uma VM só para o `claude-config`:** o playbook grava o mesmo token do
  `agent` em toda VM, então a separação não isolaria nada.
- **Pôr `claude-config` na lista `(infra|lab)` das regras com nome:** cada
  repo novo seria mais uma mudança na VPS, e a regra continuaria precisando
  da descoberta sem credencial.
- **Deixar passar o git sem credencial de qualquer repo:** é o que o desafio
  existe para barrar (scraper clonando tudo). Com `Authorization`, o
  anônimo segue desafiado.

## Consequências

- **O agente pode propor mudança nas próprias travas** (hooks, regras
  `deny`, `agente-no-sandbox.md`). O que segura é a revisão do PR antes do
  merge, como no `infra`. Para testar uma branch dele no host, use um
  `git worktree`; nunca `git switch` no clone vivo, que alimenta as regras
  em uso.
- O que um token do `agent` vazado alcança no `claude-config` passa a ser o
  mesmo do ADR 0058 no `infra` e no `lab`: reescrever branches que não a
  `main`, tags, issues. Sem CI, um workflow `on: push` não roda ali.
- Qualquer cliente que mande uma credencial falsa bem formada passa do
  Anubis nos caminhos do git e da API, e recebe 401 do Forgejo. O custo é
  carga no Forgejo, não acesso. Se uma versão nova do Forgejo passar a
  servir como anônimo algum formato que a regra aceita, o furo volta: o
  teste de 15/12 (os `curl` com `Authorization: x` e `Basic !!!`) vale
  repetir a cada atualização dele.
- Repo novo em que o `agent` trabalhe só precisa da permissão no
  `vars/forgejo-repositorios.yml`, não de regra no Anubis, desde que o git
  dele use o `http.proactiveAuth`.
