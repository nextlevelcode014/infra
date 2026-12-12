# 0055. A passphrase do state vai num SOPS próprio do terraform/, lida pelo key provider external

- **Status:** Aceita
- **Data:** 2026-12-12
- **Fonte:** #194 (passo 5)

## Contexto

O ADR 0050 pôs a passphrase do state das duas stacks em
`~/.config/opentofu/infra-state`, um arquivo por máquina, copiado à mão do
KeePass. O ADR 0052 previu levá-la para o SOPS por um
`key_provider "external"`, sem dizer em qual arquivo. A regra dele para
separar arquivos é outro grupo de chaves, e a passphrase tem o mesmo grupo
dos outros segredos.

## Decisão

A passphrase mora no `terraform/state.sops.yaml`, com o mesmo `.sops.yaml`
e as mesmas chaves. O `terraform/chave-do-state.sh` a decifra e entrega no
protocolo do `external`, e o `pbkdf2` a recebe pelo `chain`. A chave
derivada é a mesma do `passphrase = file(...)`, então o state de antes abre
sem ser cifrado de novo. Isso substitui o trecho do ADR 0050 sobre o
arquivo da passphrase; o resto dele continua valendo.

O arquivo é próprio, e não uma variável no `all.sops.yaml`, por dois
motivos que não são de chave:

- **O `all.sops.yaml` é do vars plugin do Ansible.** Lá, a passphrase seria
  decifrada e mascarada em todo comando Ansible, em todo host, sem nenhum
  deles usá-la.
- **O `terraform/` não lê o `ansible/`.** As duas partes se cruzam só pelo
  state (o inventário do Ansible); a passphrase do state ficaria morando
  no lado que depende dele.

## Alternativas descartadas

- **`vault_opentofu_state_passphrase` no `all.sops.yaml`:** pelos dois
  motivos acima.
- **`sops exec-env` em volta de cada `tofu`:** pediria o prefixo em todo
  comando, e no plugin `cloud.terraform` do Ansible, que roda `tofu show`
  sozinho.
- **Recifrar o state com uma chave nova:** o `chain` torna desnecessário, e
  a troca fica reversível.

## Consequências

- Nenhuma máquina guarda a passphrase em arquivo próprio: a chave age, que
  já era passo, basta. Uma máquina nova não copia mais o campo do KeePass.
- O `tofu validate` não chama o script, e a CI continua sem chave.
- Trocar a passphrase não é um `sops` comum: o state não se recifra, ele se
  apaga e refaz por import (`terraform/AGENTS.md`, "Trocar a passphrase").
- Regra: segredo do `terraform/` mora em SOPS dentro do `terraform/`, não no
  `group_vars` do Ansible.
