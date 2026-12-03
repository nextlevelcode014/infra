# 0035. O cloud-init da VM do runner só roda no primeiro boot

- **Status:** Aceita
- **Data:** 2026-12-03

## Contexto

A VM do runner (ADR 0027) recebia do cloud-init do Proxmox o usuário, a
chave, o endereço e o DNS. O DNS era trocado editando o `rede-runner.yml`,
aplicando o Terraform e esperando o cloud-init reaplicar a rede no boot.

Em 2026-12-03, depois do desliga-e-liga que ligou o guest agent (ADR 0033),
o SSH recusou a VM com `REMOTE HOST IDENTIFICATION HAS CHANGED`. Pelo guest
agent, a chave nova era a que estava no disco, gerada 7 s depois do boot:
o Proxmox deriva o `instance-id` da configuração do cloud-init. Quando ela
muda, o cloud-init trata o boot como máquina nova, reaplica a rede e
**recria as chaves de host**. A VM já tinha três `instance-id`. É o mesmo
mecanismo que fazia a troca de DNS funcionar.

O netplan gerado também trazia um `search` com o nome da tailnet, herdado do
host. A VM não alcança a tailnet, e o `search` mandava nomes curtos dos jobs
para o DNS público com o nome da tailnet junto.

## Decisão

O cloud-init fica só com a criação da VM. O primeiro `forgejo-runner.yml`
depois do primeiro boot assume a rede da VM: grava
`/etc/netplan/60-forgejo-runner.yaml` a partir do `rede-runner.yml` (o mesmo
arquivo do filtro do Proxmox), sem `search`, apaga o `50-cloud-init.yaml` e
cria `/etc/cloud/cloud-init.disabled`. Trocar o DNS da VM passa a ser
Ansible, como o resto da configuração (ADR 0002).

## Alternativas descartadas

- **Só `ssh_deletekeys: false`:** as chaves ficariam, mas o cloud-init
  continuaria reaplicando a rede a cada mudança de configuração no Proxmox,
  inclusive o `search` da tailnet.
- **Manter o DNS no Terraform e desligar o cloud-init:** a troca de DNS pelo
  Terraform deixaria de ter efeito na VM sem erro nenhum.

## Consequências

- A chave de host do SSH não muda mais num desliga-e-liga. Se mudar, é
  sinal de VM recriada ou de algo errado: confira pelo guest agent antes de
  aceitar (`ansible/docs/forgejo-runner.md`, "Rede e cloud-init").
- O bloco `initialization` do `terraform/runner.tf` continua servindo à
  criação. Mudar o DNS lá só mexe no drive do cloud-init, que a VM ignora.
  O `terraform apply` depois da troca é para o state bater com o YAML.
- Se a rede da VM quebrar, a volta é pelo guest agent (`qm guest exec`),
  que não depende dela.
- Só o DNS muda pelo Ansible. Trocar o endereço, o gateway ou a faixa da VM
  no `rede-runner.yml` falha no `assert` do role (ele confere o IP atual
  antes de configurar a rede), e um MAC novo no `network_device` deixaria o
  `match` do netplan sem casar no boot seguinte. Essas trocas são passo
  manual pelo guest agent ou recriação da VM.
