# 0058. O agente trabalha no infra num sandbox sbx, pela conta `agent`, sem modo clone

- **Status:** Aceita, substituída em parte pela 0063 (`claude-config` e regras de envio no Anubis)
- **Data:** 2026-12-12
- **Fonte:** #188 (plano de 10/12 e ajuste de 11/12), #78

## Contexto

O agente de desenvolvimento rodava no desktop de quem administra a infra,
com alcance ao socket do SSH agent (chaves de push e de assinatura), à
chave age que abre o SOPS sem senha (ADR 0052), aos tokens das CLIs e à
tailnet. A conta `agent` do Forgejo já existia, colaboradora `write` no
`infra` e no `lab` (`ansible/vars/forgejo-repositorios.yml`), mas uma
identidade separada no comando não é fronteira quando a identidade humana
continua ao alcance do mesmo processo (#78). A trava do ADR 0056 é contra
engano, não contra um agente hostil.

O Docker Sandboxes (`sbx`) roda cada agente numa microVM com proxy de rede
que filtra por hostname, e o estudo de 08–09/12/2026 mostrou que dá para
declarar e configurar a VM por código.

## Decisão

O agente trabalha no `infra` e no `lab` dentro de uma microVM do `sbx`,
como a conta `agent`: clona do Forgejo por HTTPS, cria a branch, empurra e
abre o PR com o `gt`. Quem administra revisa e faz o merge na web, depois
`git pull`, `--check --diff` e aplica no host.

```
VM (agent)                   Forgejo                    host
 ├─ clona por HTTPS           ├─ CI no PR                ├─ revisa e mergeia na web
 ├─ branch, commit            └─ main protegida          ├─ git pull
 └─ push + gt pr create                                  └─ --check --diff, aplica
```

- **Na VM não há** chave SSH, chave age, chave de assinatura, tailnet nem
  rota até os hosts. Ela roda sintaxe, lint, `verificar.py` e o que for
  offline, com as versões da imagem da CI.
- **Um token do `agent`** (`write:repository`, `write:issue`, `read:user`)
  fica cifrado com SOPS no `claude-config`. O Ansible decifra no host e o
  grava na VM: credential helper do git e `GITEA_TOKEN`.
- **A rede começa em deny-all** e cada liberação tem o motivo escrito ao
  lado. Onde o host aceita escrita (GitHub, PyPI, Galaxy), a regra prende o
  `GET` e o caminho de download; onde o download cai num bucket, só aquele
  bucket.
- **O Anubis da VPS deixa passar o envio do git por HTTPS** ao `infra` e
  ao `lab` (`forgejo-git-push-discovery` e `forgejo-git-push`, em
  `inventory/group_vars/vps/vars.yml`). Antes só clone e fetch passavam, e
  o primeiro envio do agente caiu na página de desafio. A descoberta vai
  sem credencial, porque o git só a manda depois do 401 do Forgejo; o
  `POST` exige `Authorization`, e quem decide é o Forgejo, pelo token e pela
  permissão de escrita. É uma exceção nova à lista do ADR 0027, que só
  previa o RPC do runner e o Git do piloto, e fica fora da CI.
- **O `claude-config` entra só leitura**, com o `instalar.sh` rodado sobre a
  montagem: o agente não muda as próprias instruções e hooks, e uma edição no
  host vale na próxima sessão da VM.
- **O playbook mora no `claude-config`** (`sandbox/`), não aqui: o `infra`
  não gerencia o desktop, e o ambiente do agente é configuração do agente.
  A lista de rede e o passo manual do token estão no `sandbox/README.md`
  de lá.

## Alternativas descartadas

- **Modo clone do `sbx`** (o agente commita num clone, o host busca com
  `git fetch sandbox-<nome>`): põe um merge local no caminho, e o PR passa a
  depender de quem busca. Com a conta `agent` empurrando direto, o PR nasce
  no Forgejo com a CI de sempre.
- **Chave SSH para o agente:** o SSH do Forgejo só existe na tailnet, que a
  VM não alcança, e o proxy barra SSH cru. O HTTPS público serve.
- **Chave de assinatura na VM:** desnecessária. O Forgejo assina todo merge
  com a chave dele (`FORGEJO__repository.signing__MERGES=always`, role
  `forgejo`), então o squash passa pelo `require_signed_commits` da `main`
  com os commits do agente sem assinatura.
- **Token por VM:** o Forgejo só cria token de uma conta com a senha dela;
  automatizar pediria a senha do `agent` num cofre.
- **Token no Bitwarden** (plano de 10/12): trocado pelo SOPS quando o #194
  levou os segredos de máquina para lá (ADR 0052). A VM não decifra nada: a
  chave age fica no host.
- **Sandbox na cloud do `sbx`:** o `sbx move` não leva montagens, e o
  `claude-config` só leitura é parte do desenho.
- **`--check` e aplicação na VM:** pediriam rota até os hosts e a chave root,
  e o `--diff` imprime o conteúdo dos arquivos do host, segredos inclusive
  (`docs/fluxo-de-mudanca.md`).

## Consequências

- **O que um token vazado alcança**, no `infra` e no `lab`: a `main`
  recusa envio direto, só o `nextlevelcode` faz merge, a CI é obrigatória e
  já trata código de PR como não confiável (ADR 0027). Fora da `main`, o
  `write` de colaborador permite mais que abrir branch e PR: reescrever ou
  apagar qualquer outra branch, inclusive a de um PR aberto (um force-push
  entre a revisão e o merge leva conteúdo não revisado, e o Forgejo assina
  o merge mesmo assim), criar e apagar tags, editar e fechar issues, e pôr
  numa branch um workflow `on: push`, que roda no runner isolado. Por isso
  o merge confere o último commit do PR, não o que se revisou antes. Isso
  já valia para o token pela API (`/api/*` com `Authorization` passa no
  Anubis); o que esta decisão muda é entregar o token à VM.
- **O token fica em texto dentro da VM.** O `sbx` só injeta segredo no
  proxy para serviços fixos (Anthropic, GitHub…), e o Forgejo não é um
  deles. Trocar o token é gerar outro na web como `agent`, gravar com
  `sops` e rodar o playbook.
- Na VM o Claude Code roda sem pedir permissão (padrão do `sbx`): a
  fronteira passa a ser a VM e a rede dela.
- Host novo na rede é PR no `claude-config`, com o motivo; o agente para e
  pede, em vez de contornar.
- Qualquer conta com escrita no `infra` ou no `lab` passa a empurrar por
  HTTPS, não só o `agent`: o Anubis não sabe de quem é o token. A `main`
  protegida continua valendo para todas.
- A política de rede global do `sbx` fica em deny-all para todo sandbox do
  desktop, não só para este.
- O ADR 0056 continua valendo para as sessões que ainda rodam no host.
