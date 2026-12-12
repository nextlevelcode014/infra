# 0053. Os mapas do Mailserver vão num SOPS próprio, cada um como texto, e o Ansible Vault sai

- **Status:** Aceita
- **Data:** 2026-12-12
- **Fonte:** #194 (lote 5)

## Contexto

Depois dos lotes 1 a 4 da migração do ADR 0052, o `vault.yml` guardava só os
mapas de contas e aliases do Mailserver (`vault_mailserver_principal`,
`vault_mailserver_contas`, `vault_mailserver_contas_adocao`). Eles não cabiam
no `all.sops.yaml` como os outros segredos, por dois motivos:

- **O SOPS cifra valores, nunca chaves.** Nesses mapas as chaves são os
  nomes das caixas e dos aliases (`contas: {<caixa>: <hash>}`). Movidos
  como estão, os nomes ficariam legíveis no git público, e eles são
  privados.
- **A máscara do `all.sops.yaml` pega qualquer trecho igual a um valor.**
  Nomes curtos de caixa apagariam palavras comuns de toda a saída de todo
  comando, e o `--diff` ficaria ilegível (`docs/segredos.md`).

## Decisão

Os três mapas vão para o `ansible/vars/mailserver.sops.yaml`, cada um como
**um texto YAML num valor só**. O arquivo fica fora do `group_vars`: só os
playbooks do Mailserver o leem, pelo `roles/mailserver/tasks/segredos.yml`,
com `community.sops.load_vars` **sem** `register_values_as_secrets`, e
devolvem os mesmos `vault_mailserver_*` com `from_yaml`. A proteção da saída
fica com o `no_log` das tasks que usam esses valores.

Com isso o `vault.yml` fica vazio e o Ansible Vault sai do repo: os guias
perdem o `--ask-vault-pass`, o `vault.yml.example` vira o catálogo
`ansible/vars/segredos.example.yml`, e o `mover-para-sops.py`, que só lia do
vault, sai depois da última cópia.

## Alternativas descartadas

- **Nomes em texto no `vars.yml` e um hash por conta no SOPS:** simples e
  sem arquivo novo, mas publicava os nomes das caixas, que o dono quer
  privados.
- **Mapas como estão num arquivo SOPS à parte:** os nomes, que são chaves,
  ficariam legíveis no arquivo cifrado.
- **Mapas como listas (`[{nome: …, hash: …}]`):** também esconde os nomes,
  mas muda a estrutura que o role e os testes usam; o texto deixa o role
  intacto.
- **`all.sops.yaml` sem máscara:** tiraria a máscara de todos os outros
  segredos, que hoje saem `$REDACTED$` no `-v` e nos erros.
- **`unencrypted_suffix` do SOPS:** deixa valores escolhidos em claro, o
  contrário do que se quer aqui; as chaves continuariam legíveis.

## Consequências

- Todos os segredos do Ansible estão no git, cifrados, e se abrem com uma
  chave age. Nenhum comando pede senha.
- Mudar uma conta ou alias é editar um bloco de texto no `sops`, sem a
  validação de YAML do editor sobre o conteúdo do bloco: quem valida é o
  `--check` do `mailserver.yml` (nomes, destinos e formato dos hashes).
- Regra: mapa cujas **chaves** são privadas vai como texto num valor só;
  segredo que pode aparecer na saída sem esconder palavras comuns vai no
  `all.sops.yaml`, com máscara. Um arquivo SOPS sem máscara exige `no_log`
  em toda task que o usa.
