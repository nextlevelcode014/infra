# O que fica fora da infra

Arquivos e senhas sem os quais nada se reconstrói, e que por isso não podem
morar só dentro do que eles reconstroem. A chave e a senha do Borg estão
no `all.sops.yaml`, que só abre com uma chave age: se as chaves existirem só
nas máquinas, perder as máquinas é perder todos os backups de uma vez.

A regra: **cada item tem duas cópias fora da infra, em lugares que não se
perdem juntos.** Fora da infra quer dizer fora do Proxmox, do Pi, da VPS e de
tudo que roda neles (Vaultwarden, Forgejo, Borg): uma cópia lá cai junto com
o que ela devia recuperar (ADR 0004 tem o mesmo motivo).

## Onde: o KeePass, em mais de um aparelho

Tudo fica numa entrada `infra` do KeePass (`.kdbx`): as senhas em campos, os
arquivos como anexo. O `.kdbx` é offline e cifrado, então os
`terraform.tfvars`, que são texto puro, entram como anexo sem cifrar antes.

A redundância é o próprio `.kdbx` copiado entre os seus aparelhos. Para
contar como cópia fora da infra:

- **Em pelo menos dois aparelhos que não se perdem juntos** (não os dois na
  mesma mochila).
- **Fora da infra:** um `.kdbx` sincronizado pelo Nextcloud do Pi não conta,
  só a cópia que chega nos aparelhos.

A senha mestra protege tudo junto e é o único item sem cópia: ela é longa,
única e fica só na sua cabeça.

## Os itens

| O quê | Onde fica no notebook | Na entrada `infra` |
|---|---|---|
| `terraform.tfvars` | `terraform/` | anexo `terraform.tfvars` |
| `terraform.tfvars` da Hetzner | `terraform/hetzner/` | anexo `hetzner.tfvars` |
| Passphrase do LUKS do Pi | na sua cabeça | campo extra |
| Passphrase do state do OpenTofu | `~/.config/opentofu/infra-state` | campo extra `opentofu` |
| Chave SSH dos LXCs | privada só no agente do Bitwarden, `.pub` em `~/.ssh/id_ed25519.pub` | anexo `id_ed25519` (a privada) |
| Chave age de backup do SOPS | em máquina nenhuma | anexo |

O state do OpenTofu não está na tabela: ele é local e cifrado (ADR 0050),
e os blocos de `imports.tf` o refazem por import a partir do Proxmox e da
Hetzner, sem cópia nenhuma. A passphrase está na tabela pelo mesmo motivo
que o resto: sem ela, o state que o Nextcloud devolve não abre, e a volta
vira o import inteiro.

A `id_ed25519` precisa de cópia porque é a chave de root nos LXCs. O
`terraform/local.tf` grava a `.pub` só na criação (o plano ignora a troca,
ADR 0050): uma chave nova não chega aos containers que já existem, e o
Ansible perde o SSH neles.
O cofre do Bitwarden é o Vaultwarden, que roda num LXC: ele é infra, e a
cópia que conta é a do KeePass.

O notebook também sincroniza o `~/Work` (com estes arquivos dentro do clone)
e o `~/.ssh` com o Nextcloud do Pi (ADR 0018). Pela mesma regra, essa cópia
não conta: ela serve para a máquina nova voltar rápido, não para reconstruir
a infra.

A chave age de backup abre os arquivos SOPS, onde estão todos os segredos
do Ansible (ADR 0052 e 0053). As chaves age das máquinas de
operação não precisam de cópia: perder uma máquina é tirar a pública dela do
`.sops.yaml` ([`segredos.md`](segredos.md)).

Não precisam de cópia: o clone do repo (está no Forgejo, e qualquer clone
serve), os `*.example` e os `*.sops.yaml` (estão no git). Formatar o desktop tem passo a passo
próprio: [`maquina-nova.md`](maquina-nova.md).
Os itens só do Pi (archives do Borg, backup do Nextcloud) estão em
`ansible/docs/pi-reconstrucao.md`.

## Fazer as cópias

Passo manual: o KeePass pede a senha mestra de forma interativa.

1. Crie a entrada `infra`, preencha a passphrase do LUKS e a passphrase
   do state do OpenTofu, e anexe os arquivos da tabela (aba
   *Avançado* → *Anexos* no KeePassXC). Salve o `.kdbx`.
2. Copie o `.kdbx` para os outros aparelhos, como você já faz.

Confira que o anexo da chave age de backup é um destinatário dos arquivos
SOPS: salve-o num arquivo temporário e, da raiz do repo, rode

```bash
grep -qF "$(age-keygen -y /tmp/age-backup.txt)" .sops.yaml && echo ok; rm /tmp/age-backup.txt
```

O `age-keygen -y` só deriva a chave pública: nada é decifrado.

## Quando refazer

Toda vez que um dos itens mudar (token novo no `tfvars`, passphrase nova
do OpenTofu, chave age de backup trocada): troque o anexo ou o campo e copie
o `.kdbx` de novo para os aparelhos. Segredo novo no SOPS não pede cópia:
ele vai pelo git, e a chave de backup já o abre.
Para saber se a cópia ficou para trás, salve o anexo e compare:

```bash
cmp terraform/terraform.tfvars /tmp/terraform.tfvars && echo igual
```

## Restaurar

Num computador novo, salve os anexos da entrada `infra` nos lugares da
tabela; a `id_ed25519` vai para um agente SSH, não para o `~/.ssh`. A ordem
completa (Tailscale, chaves, clone, conferências) está em
[`maquina-nova.md`](maquina-nova.md), seção *Na máquina nova*.
