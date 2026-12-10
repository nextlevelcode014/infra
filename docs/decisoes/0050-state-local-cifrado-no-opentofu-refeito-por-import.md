# 0050. O state é local e cifrado pelo OpenTofu, e se refaz por import

- **Status:** Aceita
- **Data:** 2026-12-10

## Contexto

O ADR 0019 pôs o state das duas stacks no HCP Terraform, com execução
local. Em 2026-12-09 a HashiCorp suspendeu o HCP Terraform depois de um
acesso indevido dentro dele (boletim HCSEC-2026-64), sem previsão de volta
e sem dizer se os dados dos clientes foram lidos ou alterados.

Os tokens do Proxmox e da Hetzner nunca foram ao HCP (a execução é local), e
o state não guarda segredo. O risco é de **integridade**: o grupo `lxc` do
Ansible sai do state (recursos `ansible_host`), e um `ansible_host` adulterado
mandaria a config renderizada com o vault para a máquina errada. Puxar o
state do HCP, quando ele voltar, é confiar num arquivo que pode ter sido
mexido. E não havia cópia local: o `.terraform/` só guarda o ponteiro para o
backend.

O ADR 0019 já descrevia o OpenTofu com state cifrado como a saída "se o mapa
da infra deixar de poder ficar com a HashiCorp", com três custos: um bucket
S3 de terceiro, a passphrase em todo comando do Ansible e perder o state com
a passphrase.

O que muda a conta: todo objeto real das duas stacks pode ser importado (os
6 LXCs e a VM do runner pelo `<nó>/<VMID>`, e a VPS, o firewall, o
attachment e o PTR pelos IDs da Hetzner). O único recurso sem objeto real é
o `ansible_host`, que o apply recria a partir do código. Ou seja, o state
inteiro pode ser refeito da infra real a qualquer momento.

## Decisão

As duas stacks passam para o **OpenTofu**, com **state local cifrado**
(`terraform.tfstate` em cada pasta, fora do git) e o state refeito por
**import** da infra real, nunca puxado do HCP.

- O bloco `encryption` do `versions.tf` cifra state e plano com AES-GCM,
  numa chave PBKDF2 de uma passphrase aleatória em
  `~/.config/opentofu/infra-state` (fora do `~/Work`, fora do git), com
  cópia num campo da entrada `infra` do KeePass. `enforced = true` recusa
  gravar em texto puro.
- Os blocos `import {}` de cada objeto real (`imports.tf` das duas stacks)
  **ficam no código**: com o state perdido, numa máquina nova ou com a
  passphrase perdida, um `tofu apply` refaz tudo. Por isso o state não tem
  backup, nem backend remoto, nem lock além do local.
- O plugin `cloud.terraform` do inventário passa a rodar `/usr/bin/tofu`
  (`binary_path`), e decifra pelo mesmo arquivo da passphrase, sem passo a
  mais no comando do Ansible.
- O `verificar.py` da CI troca o `terraform` pelo `tofu`, porque o
  Terraform recusa o bloco `encryption`. A imagem `infra-ci` ganha o `tofu`
  ao lado do `terraform`, que a CI do `lab`, na mesma imagem, ainda usa.

Regra para o que vier: **objeto real novo ganha o seu bloco de import** logo
depois do apply que o cria. E continua valendo do ADR 0019 que **nenhum
recurso que gera segredo entra aqui**, agora por outro motivo: um segredo
que só existe no state não volta pelo import.

## Alternativas descartadas

- **Puxar o state do HCP quando ele voltar:** é o arquivo que pode ter sido
  adulterado. O import lê a infra real, e o `plan` mostra se o código
  diverge dela.
- **Bucket S3 de terceiro (Backblaze B2, Cloudflare R2, Hetzner Object
  Storage), cifrado:** histórico e lock remotos, ao custo de conta, chaves
  e (na Hetzner) mensalidade. Com o state refeito por import, o histórico
  não protege nada que o import não refaça, e com um operador só o lock
  remoto não tem a quem barrar.
- **State cifrado no git:** histórico de graça, mas cada apply vira commit
  pelo fluxo de branch e PR, e o texto cifrado fica público num repo
  público, à espera de força bruta.
- **Garage ou outro S3 na própria infra:** cai junto com o que ele devia
  ajudar a reconstruir (mesmo motivo do ADR 0019).
- **Passphrase só em variável de ambiente, exportada do KeePass a cada
  sessão:** nada em disco, mas esquecer o `export` deixa o grupo `lxc`
  vazio, e o plugin do inventário não teria como pedir. O ganho é pequeno:
  o `terraform.tfvars` com o token do Proxmox já está em texto puro no
  mesmo disco.
- **Key provider `external` chamando o `keepassxc-cli`:** a senha mestra a
  cada `tofu` e a cada `ansible-inventory`, que roda sem TTY.

## Consequências

- O mapa da infra sai da HashiCorp. A cópia que o Nextcloud leva com o
  `~/Work` (ADR 0018) é texto cifrado, e a passphrase não vai junto.
- Perder o state ou a passphrase custa um `tofu apply` de import, não a
  infra. O que se perde de verdade é o histórico de versões do state.
- Toda máquina de operação precisa do OpenTofu e da passphrase
  (`terraform/AGENTS.md`, "Configurar uma máquina"). O `terraform login`
  sai do passo a passo.
- O Proxmox não devolve a chave SSH e o template de um container, nem a
  imagem do disco da VM, e o import os deixava vazios: o primeiro plano
  recriava os 6 containers. O módulo `lxc` e o `runner.tf` passam a
  ignorar esses campos. Trocar a chave ou o template não mexe mais no que
  existe, só no próximo container criado. Levar uma chave nova aos
  containers antigos ainda não tem caminho escrito; antes, a troca os
  recriava.
- O apply da migração aplicou nos LXCs 200 a 203 o DNS de bootstrap do ADR
  0023 (`86.54.11.100` e `1.1.1.1` no Proxmox), que estava no código desde
  o PR #69 sem apply (#155). O provider **reiniciou** os quatro para
  aplicar o `nameserver`, o que não estava previsto: voltaram em segundos,
  com os serviços no ar. O DNS em uso não mudou: o `.pve-ignore.resolv.conf`
  do role `lxc_dns` impede o Proxmox de reescrever o `resolv.conf`.
- O lock é só local: duas máquinas aplicando ao mesmo tempo não se veem. O
  `plan` sempre relê a infra, e o import traz o que a outra criou.
- Até a imagem nova da `infra-ci` ser publicada e o runner reaplicado, a CI
  do infra falha no passo do `tofu`. Com as duas ferramentas na imagem, a
  troca não quebra a CI do `lab` nem a de PR ainda baseado no `main` antigo.
- A conta do HCP Terraform se apaga quando o serviço voltar, com o token de
  usuário revogado (`terraform/AGENTS.md`, "Deixar o HCP Terraform"). O ADR
  0019 fica como **Substituída por 0050**.
