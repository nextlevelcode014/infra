# Proxmox — host

O Proxmox roda num notebook (Lenovo IdeaPad 3 15ALC6) ligado na tomada 24/7.
`playbooks/proxmox.yml` aplica o role `proxmox_host`, que configura a máquina
física. Os containers são do `lxc.yml`; criá-los é do `../terraform/`.

```bash
ansible-playbook playbooks/proxmox.yml --ask-vault-pass
```

## Bateria

Bateria parada em 100% e quente se desgasta rápido e pode inchar. O
`ideapad_laptop` expõe o modo de carga em
`/sys/class/power_supply/BAT0/charge_types`:

- `Fast`: carga rápida (era o padrão aqui, o pior para quem fica na tomada);
- `Standard`: carga normal até 100%;
- `Long_Life`: "conservation mode", o firmware para perto de 60%.

O role escolhe `Long_Life` (`proxmox_battery_charge_type`) na hora e grava uma
regra do udev que reaplica o modo no boot. No IdeaPad não dá para escolher a
porcentagem: o limite é o do firmware.

Confira:

```bash
ssh root@<proxmox_host> 'cat /sys/class/power_supply/BAT0/charge_types /sys/class/power_supply/BAT0/status'
```

O IP é o Tailscale do `pve`, o mesmo do `inventory/static.ini`. Deve
mostrar `[Long_Life]` entre colchetes. O status continua `Full` enquanto a
bateria estiver acima do limite: na tomada ela não descarrega até 60%, só
para de carregar, e a carga baixa com o tempo. A prova de que o modo está
ativo é o driver:

```bash
ssh root@<proxmox_host> 'cat /sys/bus/platform/drivers/ideapad_acpi/VPC2004:00/conservation_mode'
```

Tem que responder `1`. Depois de um reboot, repita:
o modo tem que continuar `[Long_Life]`.

Estado em 2026-10-03, antes da mudança: 1019 ciclos e 82% da capacidade
original (31,1 de 38 Wh).

## Rede dos LXCs

DNS dentro dos LXCs: `docs/lxc-dns.md` (TLS com provedores independentes e
MagicDNS apenas para nomes privados). O DNS do host Proxmox não muda.

Os LXCs não ficam na LAN do roteador: moram na `vmbr1`, uma bridge só do
Proxmox, sem porta física, e saem para a internet por NAT pela `vmbr0`
(ADR 0009, na raiz). Trocar o Proxmox de rede muda só o DHCP da `vmbr0`; o IP
dos LXCs, o Terraform e o inventário continuam iguais.

```
LAN qualquer (DHCP) ─► vmbr0  Proxmox  vmbr1 10.50.0.1/24 ─► LXCs 10.50.0.200-299
                                       NAT de 10.50.0.0/24 para fora pela vmbr0
```

O role `proxmox_host` grava a `vmbr1` em `/etc/network/interfaces.d/vmbr1`
(com a regra de NAT no `post-up`), liga o `net.ipv4.ip_forward` e sobe só a
`vmbr1` com `ifup`. A `vmbr0` fica no `/etc/network/interfaces`, onde o
instalador do Proxmox a pôs, e o Ansible não toca nela: um erro ali corta o
acesso ao host. A faixa está no `defaults` do role e no `../terraform/local.tf`;
mudar num é mudar no outro.

Da sua máquina não há rota até `10.50.0.0/24`. O Ansible salta pelo Proxmox
(`ansible_ssh_common_args` em `inventory/group_vars/lxc/vars.yml`), e o seu SSH
faz o mesmo pelo `~/.ssh/config`. Num Proxmox novo, a ordem é: este playbook,
depois o `terraform apply`, depois o `lxc.yml`.

1. **Reautenticar no Tailscale SSH do Proxmox.** O root dele usa `check` na
   ACL, que pede login no navegador. Sem isso, o Ansible e o salto ficam
   parados esperando, sem mensagem. Não dá para automatizar porque é o login
   da sua conta Tailscale:

   ```bash
   ssh root@<proxmox_host> true
   ```

   Confira: o comando volta sem erro depois do login. Vale por algumas horas;
   repita quando um playbook parecer travado na conexão.

2. **Conferir que o `interfaces` lê o `interfaces.d`** (o Proxmox já vem
   assim; o role recusa seguir sem a linha):

   ```bash
   ssh root@<proxmox_host> grep -n 'interfaces.d' /etc/network/interfaces
   ```

   Confira: mostra `source /etc/network/interfaces.d/*`.

3. **Aplicar:**

   ```bash
   ansible-playbook playbooks/proxmox.yml --ask-vault-pass
   ```

   Confira:

   ```bash
   ssh root@<proxmox_host> 'ip -br addr show vmbr1; sysctl net.ipv4.ip_forward; iptables -t nat -S POSTROUTING | grep 10.50.0.0'
   ```

   Mostra a `vmbr1` com `10.50.0.1/24`, `net.ipv4.ip_forward = 1` e a regra
   `MASQUERADE` saindo pela `vmbr0`.

   Depois, com o host já na tailnet, o `node_exporter` que a observabilidade
   coleta (ADR 0042); sem ele, a *Alvo sem coleta* dispara para `proxmox`:

   ```bash
   ansible-playbook playbooks/node-exporter.yml --ask-vault-pass --limit proxmox
   ```

4. **SSH da sua máquina para os LXCs.** O `~/.ssh/config` é da sua máquina,
   fora do repo. Acrescente:

   ```
   Host 10.50.0.*
       User root
       ProxyJump root@<proxmox_host>
       IdentityFile ~/.ssh/id_ed25519.pub
       IdentitiesOnly yes
   ```

   A chave é a que o Terraform põe nos LXCs (`terraform/local.tf`). A
   privada fica no agente do Bitwarden, não em disco: com a `.pub` no
   `IdentityFile`, o ssh pede ao agente a privada que forma par com ela. Sem o
   `IdentitiesOnly`, o agente oferece todas as chaves dele antes, e o sshd
   do LXC corta com `Too many authentication failures`.

   Confira, com os LXCs já criados: `ssh root@10.50.0.203 hostname` responde
   `pi-lab`, e `ssh root@10.50.0.203 'wget -S -O /dev/null https://deb.debian.org 2>&1 | grep HTTP/'`
   mostra `HTTP/1.1 200 OK` (a saída pelo NAT funciona).

Porta de um LXC no navegador: túnel pelo mesmo salto (`docs/pi.md`, "pi-lab").

## ACL do lab

O repo `lab` cria VMs com o usuário `lab@pve`, que só tem permissão nos VMIDs
900–999, por uma ACL em cada `/vms/<id>` (o `docs/proxmox.md` do lab). O
Proxmox apaga as ACLs de `/vms/<id>` **sempre** que a VM é destruída, com ou
sem purge: sem o timer, cada `terraform destroy` no lab deixa aquele VMID
recusando o próximo create com `403 Permission check failed (/vms/<id>,
VM.Config.Options)`, até alguém repor a ACL como root (ADR 0017).

O role `proxmox_host` instala o `lab-acl.timer`, que a cada minuto repõe o
`PVEVMAdmin` do `lab@pve` no VMID da faixa que estiver sem ele. A faixa e o
papel estão no `defaults` do role e no `docs/proxmox.md` do lab; mudar num é
mudar no outro.

1. **Aplicar** (é o mesmo playbook do host):

   ```bash
   ansible-playbook playbooks/proxmox.yml --ask-vault-pass
   ```

2. **Conferir que o timer roda e que nada falta:**

   ```bash
   ssh root@<proxmox_host> 'systemctl list-timers lab-acl.timer; journalctl -u lab-acl.service -n 20 --no-pager'
   ssh root@<proxmox_host> "pveum acl list | grep -c 'lab@pve'"
   ```

   O timer aparece com a próxima execução em menos de um minuto; o journal
   mostra `ACL reposta: /vms/<id>` só na primeira execução para os VMIDs que
   estavam sem ACL, e nada nas seguintes (se toda execução repuser a faixa
   inteira, o script não está lendo a saída do `pveum acl list`). A contagem
   é `104` (100 VMIDs + pool + 2 storages + bridge).

Um destroy seguido de create **no mesmo VMID** em menos de um minuto (um
`-/+` que não troca o VMID) ainda pode levar o 403: espere o timer e rode o
`apply` de novo.

## Rede do lab

As VMs do repo `lab` moram na `vmbr2`, outra bridge só do Proxmox, e só saem
para a internet (ADR 0021):

```
vmbr2 10.60.0.1/24 ─► VMs do lab 10.60.0.100-199 (VMID 900-999)
  NAT para fora pela vmbr0; nada para a vmbr1, a LAN, a tailnet ou o host
```

O role `proxmox_host` grava a `vmbr2` em `/etc/network/interfaces.d/vmbr2` e
o `/usr/local/sbin/lab-isolamento`, que sobe e desce com ela: NAT e as
chains `LAB-FORWARD` e `LAB-INPUT` no topo do `FORWARD` e do `INPUT`. A
faixa está no `defaults` do role e no `modules/proxmox-vm` do lab; mudar num
é mudar no outro.

1. **Aplicar** (é o mesmo playbook do host):

   ```bash
   ansible-playbook playbooks/proxmox.yml --ask-vault-pass
   ```

   Confira:

   ```bash
   ssh root@<proxmox_host> 'ip -br addr show vmbr2; iptables -S LAB-FORWARD; iptables -S LAB-INPUT; iptables -S FORWARD | head -2; iptables -t nat -S POSTROUTING | grep 10.60.0.0'
   ```

   Mostra a `vmbr2` com `10.60.0.1/24`, as duas chains com as regras de
   `DROP`, o `-j LAB-FORWARD` como primeira regra do `FORWARD` e o
   `MASQUERADE` saindo pela `vmbr0`.

2. **Trocar a permissão de rede do `lab@pve`** da `vmbr0` para a `vmbr2`. É
   ACL do Proxmox, como root, e mora no `docs/proxmox.md` do lab (seção 2):
   lá estão os dois comandos e como conferir.

3. **Conferir o isolamento** de dentro de uma VM do lab já criada na `vmbr2`
   (o `README` do experimento diz o IP):

   ```bash
   ssh -J root@<proxmox_host> lab@10.60.0.101 \
     'curl -sS -o /dev/null -w "%{http_code}\n" https://deb.debian.org;
      for alvo in 10.50.0.200:443 10.60.0.1:8006 10.60.0.1:22; do
        timeout 3 bash -c "</dev/tcp/${alvo%:*}/${alvo#*:}" 2>/dev/null && echo "ABERTO $alvo" || echo "fechado $alvo";
      done'
   ```

   Tem que mostrar `200` (a internet funciona) e `fechado` nos três: o Caddy
   na `vmbr1`, a API e o SSH do host.

## Atualizar

Atualização de **segurança** entra sozinha no host, nos LXCs e na VM do
runner (`unattended-upgrades`, role `atualizacao_seguranca`; no host, só a
origem Debian-Security, sem o repositório do Proxmox). O resto é sob demanda
(ADR 0003, 0033), quando você puder ficar de olho: pacotes que não são de
segurança (inclusive o Docker e o `pve-*`) e as imagens das stacks.

### Primeira vez

Feito uma vez, na ordem, depois do merge da #19. Na pasta `ansible/`.

1. **ACL do Tailscale.** O host (`tag:proxmox`) e o LXC do Caddy
   (`tag:caddy`) passam a avisar o Uptime Kuma. Cole o
   `tailscale/policy.hujson` no console (`tailscale/README.md`). Passo
   manual: a política só se aplica pela interface. O save roda os `tests`
   do arquivo; se falhar, ele diz qual.
2. **Monitores.** Cria os cinco monitores *Atualizações* novos (Proxmox e
   os quatro LXCs):

   ```bash
   ansible-playbook playbooks/uptime-kuma.yml --ask-vault-pass --limit vps
   ```

   Confira em `uptime.lab`: os cinco aparecem, ainda sem push.
3. **Host:**

   ```bash
   ansible-playbook playbooks/proxmox.yml --ask-vault-pass --check --diff
   ansible-playbook playbooks/proxmox.yml --ask-vault-pass
   ```

   O `--check` deve mostrar só o `unattended-upgrades`, o
   `20auto-upgrades` (o pacote do Debian cria o seu, com outro conteúdo), o
   `52nextlevelcode-unattended` e o `reboot-watch`. Confira:

   ```bash
   ssh root@<proxmox_host> 'apt-config dump | grep -A3 Origins-Pattern; systemctl start reboot-watch.service; systemctl status --no-pager reboot-watch.service | tail -3'
   ```

   A lista de origens tem só a `Debian-Security`, e o monitor *Atualizações
   Proxmox* fica verde.
4. **LXCs:**

   ```bash
   ansible 'proxmox,lxc,!pi_hosts' --list-hosts
   ansible-playbook playbooks/lxc.yml --ask-vault-pass --limit 'proxmox,lxc,!pi_hosts'
   ```

   O `--list-hosts` deve listar o `pve` e os quatro LXCs. O padrão leva só
   vírgulas: com vírgula, o Ansible não separa mais por `:`, e
   `lxc:!pi_hosts` vira um nome de grupo que não existe (aviso `Could not
   match supplied host pattern`, e só o `pve` roda).

   Aqui não há `--check`: o `artis3n.tailscale.machine` 1.2.1 falha nele em
   `Install | Parse status JSON`, porque o `tailscale status --json` é
   pulado no check e o parse recebe texto vazio. O play para antes dos roles
   novos. Nos LXCs já configurados, a aplicação acrescenta o
   `unattended-upgrades`, o `20auto-upgrades` e o `reboot-watch` (script,
   service e timer). Com o `state: latest` do role, ela também atualiza o
   pacote `tailscale` quando há versão nova, e o tailscaled daquele LXC
   reinicia: o `*.lab` do Caddy cai por alguns segundos.

   Confira que os monitores *Atualizações LXC ...* ficam verdes
   (`sudo systemctl start reboot-watch.service` dentro de cada um, para não
   esperar a hora cheia).
5. **VM do runner:** reaplique o `forgejo-runner.yml`. O registro e a
   imagem vêm do `group_vars/forgejo_runners` (ADR 0034), então não há `-e`:

   ```bash
   ansible-playbook playbooks/forgejo-runner.yml --ask-vault-pass --limit forgejo-runner --check --diff
   ansible-playbook playbooks/forgejo-runner.yml --ask-vault-pass --limit forgejo-runner
   ```

   O `--check` deve mostrar o `qemu-guest-agent` e o que faltar da
   segurança automática (a imagem cloud do Ubuntu pode já trazer o
   `unattended-upgrades`), e nenhuma mudança no `runner.yml`, a não ser que a
   label tenha a tag da imagem (`infra-ci:<tag>@sha256:...`), que sai: nesse
   caso o runner reinicia, então aplique com ele ocioso. Se o diff mostrar
   `uuid` (do `infra` ou do `lab`) ou digest diferentes, **pare**: o
   `group_vars` não bate com o registro em uso e reiniciaria o runner com o
   par errado (ou trocaria a imagem do CI sem o PR de troca). Corrija o
   `group_vars` antes.

   Se o `--check` parar logo na primeira task (`Conferir o alvo e os
   parâmetros de ativação`, com a saída escondida pelo `no_log`), confira
   primeiro os dois tokens no vault: `vault_forgejo_runner_token` e
   `vault_forgejo_runner_lab_token`, preenchidos e diferentes. Se o lab não
   estava conectado, o errado é o `group_vars`: ponha
   `forgejo_runner_lab_ativar: false` num PR.

   Depois, apague do vault a variável que saiu (o UUID do lab passou para o
   `group_vars`, ADR 0034). Passo manual porque o vault é editado à mão:

   ```bash
   ansible-vault edit inventory/group_vars/all/vault.yml
   ```

   Tire a linha `vault_forgejo_runner_lab_uuid`. Confira:

   ```bash
   ansible-vault view inventory/group_vars/all/vault.yml | grep -c vault_forgejo_runner_lab_uuid
   ```

   Deve imprimir `0`. Depois, o agent: `docs/forgejo-runner.md`, "QEMU
   guest agent".
6. **A primeira atualização**, como na rotina abaixo. Forgejo e Vaultwarden
   trazem dois meses de pacotes.

### Rotina

```bash
ansible-playbook playbooks/proxmox-atualizar.yml --ask-vault-pass
```

Sem `--limit`, atualiza os LXCs e a VM do runner e depois o host. Para
escolher: `--limit lxc` (todos os LXCs), `--limit forgejo_runners`,
`--limit proxmox` (só o host) ou um host só (`--limit forgejo`). O pi-lab
fica fora (é do `pi-atualizar.yml`), e o lab não está no inventário.

Em cada máquina: `apt dist-upgrade`; com Docker, `pull` e `up -d` das stacks
de `/opt/*/compose.yml` (recria só o container cuja imagem mudou), registro
das versões e `prune`. Imagem com versão exata (Forgejo, Vaultwarden) não muda
aqui; sobe trocando a variável (`docs/forgejo.md`, `docs/vaultwarden.md`). O
Caddy também não: `playbooks/caddy.yml -e caddy_upgrade=true`
(`docs/caddy.md`).

Quando o pacote do Docker atualiza, o `dockerd` reinicia e os containers do
LXC caem por alguns segundos: Forgejo, Vaultwarden e Bread of Life podem
mandar aviso de queda e de volta.

Na VM do runner, o gancho espera o job em andamento (até 17 min), para o
runner, e depois do apt confere o isolamento (bridge e filtro no Proxmox,
filtro local da VM, sondas que devem falhar até o Proxmox, os LXCs e a
tailnet, HTTPS até o Forgejo) antes de religá-lo. A conferência é a mesma do
`forgejo-runner-conferir.yml` (`docs/forgejo-runner.md`, "Conferir rede e
HTTPS"), com Pi, lab, IPv6, a sonda de dentro de um container e os drops do
filtro. Religa se o serviço está ativado (`enabled`), então uma segunda
rodada depois de uma falha também o religa. Se uma sonda passar, o playbook
falha e o runner fica parado: siga "Se o isolamento falhar" no
`docs/forgejo-runner.md`.

Os LXCs e a VM rodam em paralelo: enquanto o gancho espera o job, o
`dockerd` do LXC do Forgejo pode reiniciar e o job falhar mesmo assim. Para
não perder o job, atualize o runner primeiro (`--limit forgejo_runners`) e o
resto depois.

Confira:

```bash
ssh root@<proxmox_host> 'for id in 200 201 202 204; do pct exec $id -- docker ps --format "$id {{.Names}} {{.Status}}" | grep -v " Up"; done'
```

Sem saída, nenhum container está parado ou reiniciando. O log de cada
máquina com Docker fica em `/var/log/atualizar/<data>.log`, com o digest de
antes para voltar uma imagem (`docs/pi.md`, "Atualizar").

Não reinicia. Se falta reboot, o playbook avisa no fim:

- **LXC:** `pct reboot <vmid>` no Proxmox; cai só aquele serviço.
- **VM do runner:** o runner fica `enabled` e sobe sozinho no boot. Para
  conferir o isolamento antes de ele aceitar job, desative antes e ative
  depois:

  ```bash
  ssh -J root@<proxmox_host> ubuntu@10.70.0.2 sudo systemctl disable --now forgejo-runner
  ssh root@<proxmox_host> qm reboot 300
  ```

  Confira a rede e religue:

  ```bash
  ansible-playbook playbooks/forgejo-runner-conferir.yml --ask-vault-pass
  ssh -J root@<proxmox_host> ubuntu@10.70.0.2 sudo systemctl enable --now forgejo-runner
  ```
- **Host:** kernel novo. O reboot derruba **todos** os LXCs e a VM. Escolha
  uma hora quieta:

  ```bash
  ssh root@<proxmox_host> reboot
  ```

  Confira: `ssh root@<proxmox_host> 'uname -r; pct list'` mostra o kernel
  novo e os LXCs `running`, e o monitor *Atualizações Proxmox* fica verde.
  A VM do runner não sobe sozinha (`on_boot = false`). Antes do reboot do
  host, desative o runner como no item acima; depois, `qm start 300`,
  rode o `forgejo-runner-conferir.yml` e religue com `enable --now`.

O monitor *Atualizações* de cada máquina avisa se o reboot (host) fica
pendente há mais de 3 dias, se o `unattended-upgrades` falha ou se um
repositório do apt para de responder. A VM do runner não tem monitor: a
rede isolada não alcança o Uptime Kuma (ADR 0027).
