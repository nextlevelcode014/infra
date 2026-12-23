# Raspberry Pi — base do host

`playbooks/pi.yml` aplica o role `pi_host`, a base do Pi.
Todo playbook de serviço do Pi já puxa esse role como dependência, então
rodar só `playbooks/arr-stack.yml` também prepara o host.

O que ele faz:

- instala `git`, `rsync`, `cryptsetup` e o Docker (`geerlingguy.docker`);
- registra o LUKS em `/etc/crypttab` e `/etc/fstab` com `noauto`;
- instala `/usr/local/bin/secure-unlock`, que abre o LUKS e sobe o Docker;
- põe o data-root do Docker no LUKS e impede o Docker de subir sem ele;
- deixa o Docker **desabilitado no boot**: quem o sobe é o `secure-unlock`;
- cria o usuário admin (`ubuntu`, uid 1000) se não existir;
- cria as redes `medianet` e `vpn_net`;
- instala o `disk-guard` (script, service e timer);
- faz o `borgmatic.service` pular o backup com o LUKS fechado
  (`docs/backup.md`, "Como funciona");
- instala o `reboot-watch` (ver "Atualizar");
- grava `PSU_MAX_CURRENT` na EEPROM (só no Pi físico; ver "Fonte e boot
  sozinho");
- liga o watchdog de hardware no systemd (só fora de container; ver
  "Watchdog: reinício sozinho quando trava").

## Passos manuais

Ficam fora do Ansible porque precisam da passphrase do LUKS, de login
interativo ou da mão no disco, e nenhum dos três cabe no repo.

### Instalar o Ubuntu

O SSD é gravado no seu computador, pelo Raspberry Pi Imager, e a `p3` do
LUKS é criada **antes do primeiro boot**. Não dá para deixar para depois: a
imagem do Ubuntu sai só com `p1` (boot) e `p2` (raiz), e no primeiro boot o
cloud-init roda o `growpart`, que estica a `p2` até o fim do disco. Raiz em
ext4 montada não encolhe, então quem esquece este passo regrava o SSD.

1. **Gravar no Imager:** Raspberry Pi 5 → Other general-purpose OS → Ubuntu →
   Ubuntu Server 26.04 (64-bit) → o SSD. Em "Edit settings": hostname
   **`ubuntu`**, usuário **`ubuntu`** (vira o uid 1000, que o `pi_host`
   espera), SSH ligado só com chave pública (a sua `.pub`). Wi-Fi não: o Pi
   fica no cabo.

   O hostname não é o nome da tailnet (esse é o `nextlevelcode`, dado pelo
   `tailscale up`). O Borg grava o hostname em cada archive, e os restores do
   Pi só aceitam archives de `ubuntu` (`*_restore_source_host`). Com outro
   nome, o restore seguinte ignora os backups novos e traz, sem erro, o último
   feito antes da reinstalação.

2. **Reservar a `p3`**, com o SSD ainda no seu computador. Ache o disco pelo
   tamanho (o SSD do Pi tem ~931G) e confira que as partições estão
   desmontadas (o desktop costuma montar a `p1` sozinho):

   ```bash
   lsblk -o NAME,SIZE,FSTYPE,MOUNTPOINTS
   sudo umount /dev/sdX1 /dev/sdX2 2>/dev/null
   sudo parted /dev/sdX resizepart 2 20GiB
   sudo parted /dev/sdX mkpart primary 20GiB 100%
   ```

   A `p3` fica sem filesystem: ela vira LUKS no passo 2 da próxima seção.
   O ext4 da raiz não precisa de `resize2fs`, porque o cloud-init o estica até
   os 20GiB no primeiro boot. O `growpart` não acha espaço livre colado na `p2`
   e não faz nada.

   Confira: `lsblk /dev/sdX` mostra `sdX2` com ~19G e `sdX3` com o resto,
   sem `FSTYPE`.

3. **Primeiro boot:** SSD no Pi, cabo de rede, fonte. Espere uns minutos (o
   cloud-init cria o usuário) e entre pela LAN, pelo IP que o roteador deu:

   ```bash
   ssh ubuntu@<ip-da-lan> lsblk
   ```

   Deve mostrar `sda2` em `/` com ~19G e `sda3` ainda sem filesystem.

### Uma vez, num Pi zerado

1. **Tailscale no host.** O Ansible chega ao Pi pela tailnet
   (`ansible_host: nextlevelcode`), então este passo vem antes de tudo.

   ```bash
   curl -fsSL https://tailscale.com/install.sh | sh
   sudo tailscale up --ssh --hostname=nextlevelcode
   ```

   Confira do seu computador: `ssh ubuntu@nextlevelcode true`.

2. **Partição LUKS** na `p3` reservada na instalação (no Pi, `/dev/sda3`).
   Guarde a passphrase **fora do Pi**: no Bitwarden acessado de outro
   dispositivo e em papel.
   Sem ela, os dados somem — e não pode ficar só no Vaultwarden que roda aqui.

   ```bash
   sudo cryptsetup luksFormat /dev/<p3>
   sudo cryptsetup open /dev/<p3> secure
   sudo mkfs.ext4 -L secure /dev/mapper/secure
   sudo mkdir -p /mnt/secure && sudo mount /dev/mapper/secure /mnt/secure
   sudo blkid -s UUID -o value /dev/<p3>
   ```

   Ponha o UUID impresso em `pi_luks_uuid` no `inventory/pi.yml`.

3. **Aplicar a base:**

   ```bash
   ansible-playbook playbooks/pi.yml
   ```

   Confira: `ssh ubuntu@nextlevelcode 'docker info -f {{.DockerRootDir}}'`
   deve responder `/mnt/secure/docker`.

### A cada boot

A raiz sobe sozinha; o LUKS não, e o Docker fica parado até ele abrir.

```bash
ssh -t ubuntu@nextlevelcode secure-unlock
```

Pede a passphrase, monta `/mnt/secure` e sobe o Docker. Os containers
voltam sozinhos (`restart: unless-stopped`). Confira com
`ssh ubuntu@nextlevelcode mountpoint /mnt/secure`.

Até o volume abrir, o aviso crítico *Fonte sem logs (pi)* chega no celular:
o Alloy do Pi roda no Docker. Ele se resolve sozinho alguns minutos depois
do `secure-unlock`, e não é sinal de travamento.

Enquanto o volume estiver fechado, qualquer playbook do Pi para no começo com
`/mnt/secure não está montado` — é a guarda, não um erro do playbook.

### Atualizar

Atualização de **segurança** do Ubuntu já entra sozinha: o
unattended-upgrades vem ligado na imagem e roda todo dia pelo
`apt-daily-upgrade.timer`, sem reiniciar. O resto (pacotes que não são de
segurança e as imagens das stacks) é sob demanda, quando você quiser:

```bash
ansible-playbook playbooks/pi-atualizar.yml --limit rpi
```

Faz, nesta ordem: `apt dist-upgrade`, `pull` das imagens de cada stack,
`up -d` de cada stack (recria só o container cuja imagem mudou), recria os
dependentes do gluetun e apaga as imagens antigas do LUKS. Só troca imagem:
config nova continua sendo o playbook do serviço (ou o `pi-completo.yml`).
Não reinicia: se o SO pedir reboot, o playbook avisa no fim, e o reboot fica
com você porque derruba tudo até o `secure-unlock`. Se houver um backup do
borgmatic rodando, espera ele terminar antes do `up -d` e, passada 1 h, falha
sem mexer nas stacks.

No fim, mostra o que mudou, por container (`jellyfin: 10.10.3 → 10.10.5
(9c2e… → b71d…)`), e grava o log completo em `/var/log/atualizar/<data>.log`:
nome, imagem, digest e versão de cada container antes e depois (role
`registro_versoes`). A versão vem do label da imagem, ou da tag quando a
imagem não tem label; o digest é o que identifica de verdade.

**Se a conexão cair.** O Ansible entra pelo Tailscale SSH, e atualizar o
pacote do Tailscale reinicia o `tailscaled`. O apt continua no Pi, e o
playbook reconecta e espera o resultado: não interrompa. Se ele parar mesmo
assim (o notebook dormiu, a rede caiu), o apt pode ainda estar rodando. Veja
antes de repetir:

```bash
ssh ubuntu@nextlevelcode 'pgrep -a "apt|dpkg"; sudo tail -5 /var/log/apt/history.log; sudo dpkg --audit'
```

- **Aparece um `apt-get` ou `dpkg`:** ainda está rodando. Pode repetir o
  playbook: ele espera o lock por até 10 min e, se passar disso, falha
  dizendo qual processo o segura. Não apague o lock nem mate o apt.
- **Não aparece, e o histórico termina em `End-Date`:** terminou. Repita o
  playbook para fazer o que faltou (as stacks).
- **Não aparece, e o `dpkg --audit` lista algum pacote:** a instalação ficou pela metade.
  Rode `sudo dpkg --configure -a` no Pi e repita o playbook.

Para voltar uma imagem: pegue o digest de antes no log, troque a tag por ele
(`image: <repo>@sha256:<digest>`) na variável do role, ou no `compose.yml.j2`
enquanto a imagem estiver escrita nele, e reaplique o playbook do serviço. O
registry continua servindo o digest depois que o prune apaga a imagem local.
Não desfaz migração de banco: é por isso que essas imagens têm versão exata.

Ficam de fora:

- **Nextcloud AIO**: o mastercontainer e os containers dele se atualizam pela
  interface do próprio AIO.
- **Forgejo e Vaultwarden**: versão exata, que só sobe trocando a variável
  (`docs/forgejo.md` e `docs/vaultwarden.md`, "Operação"). Em standby, o
  `pi-recuperacao.yml` baixa a imagem da variável (`docs/decisoes/0004`, na
  raiz).

Algumas imagens ficam em `latest` de propósito (SearXNG, Tailscale, gluetun
e a maior parte da stack Arr, ADRs 0010 a 0012), então um pull pode trazer
versão nova com mudança que quebra. Antes, confira que os monitores de
backup estão verdes; depois:

```bash
ssh ubuntu@nextlevelcode 'docker ps -a --format "{{.Names}} {{.Status}}" | grep -v "Up"'
```

Sem saída, nenhum container está parado ou reiniciando. O `-a` importa: sem
ele, o `docker ps` só lista o que está rodando, e o parado não aparece. Um
container parado de propósito também sai aqui.

Se o SO pediu reboot, reinicie e destrave como em "A cada boot".

Se o reboot ficar para depois, o `reboot-watch` lembra: passados **3 dias**
do pedido, o monitor *Atualizações Raspberry Pi* cai no Uptime Kuma e manda
e-mail com os pacotes que pediram o reboot (`docs/uptime-kuma.md`).

### Fonte e boot sozinho

A fonte oficial de 27W chega ao Pi sem negociação USB-PD, então o firmware
assume uma fonte fraca: limita a USB e, como o sistema boota pela USB, para
no boot pedindo o botão de power. Isso impede o reboot remoto e a volta
depois de uma queda de luz. O role grava `PSU_MAX_CURRENT=5000` na EEPROM
(`pi_psu_max_current` no `inventory/pi.yml`), mas a EEPROM só é gravada no
boot seguinte e o role não reinicia sozinho: **reiniciar é o passo manual**,
porque derruba todas as stacks até o `secure-unlock`.

1. Aplicar e reiniciar:

   ```bash
   ansible-playbook playbooks/pi.yml
   ssh ubuntu@nextlevelcode sudo reboot
   ```

   O reboot pode demorar um pouco mais que o normal, porque o Pi grava a
   EEPROM antes de subir.

2. Destravar o LUKS (seção acima) e conferir:

   ```bash
   ssh ubuntu@nextlevelcode 'sudo rpi-eeprom-config | grep PSU_MAX_CURRENT'
   ssh ubuntu@nextlevelcode 'od -An -tx1 /proc/device-tree/chosen/power/max_current'
   ```

   O primeiro deve mostrar `PSU_MAX_CURRENT=5000`, e o segundo
   `00 00 13 88` (5000 em hexadecimal). Antes, mostrava `00 00 03 84` (900).

3. A prova de verdade: um `sudo reboot` com você fora de casa. Se o Pi
   volta à tailnet sem ninguém apertar nada, está resolvido.

### Watchdog: reinício sozinho quando trava

Um travamento do kernel pode não deixar linha no journal, com memória, carga
e I/O normais até o último minuto, e sem watchdog a placa não volta sozinha.
O role liga o watchdog
de hardware do chip (`RuntimeWatchdogSec=15s` em
`/etc/systemd/system.conf.d/watchdog.conf`): o systemd chuta o timer a cada
poucos segundos e, se o kernel trava, o chip reinicia a placa. Isso não
corrige a causa da trava, só encurta a queda.

Depois de um reinício pelo watchdog, o LUKS fica fechado como em qualquer
boot: o Pi volta à tailnet sozinho, mas os serviços esperam o
`secure-unlock` ("A cada boot"), que dá para rodar de fora de casa.

Conferir que está ligado:

```bash
ssh ubuntu@nextlevelcode 'systemctl show -p RuntimeWatchdogUSec; cat /sys/class/watchdog/watchdog0/state'
```

Deve mostrar `RuntimeWatchdogUSec=15s` e `active`. O teste de verdade
(`echo c > /proc/sysrq-trigger`, que derruba o kernel) não fica como passo:
reinicia o Pi e fecha o LUKS.

Para saber se um boot veio do watchdog: o journal do boot anterior termina
no meio, sem a sequência de desligamento.

```bash
ssh ubuntu@nextlevelcode 'journalctl -b -1 -n 5 --no-pager'
```

## pi-lab — staging do Pi

O `pi-lab` (LXC x86, vmid 203, `10.50.0.203`) recebe os mesmos playbooks do
Pi para testar antes. O Terraform o põe no grupo `pi_staging`, que o
`inventory/pi.yml` coloca sob `pi_hosts`. O que muda está em
`group_vars/pi_staging/vars.yml`:

- **sem LUKS:** `/mnt/secure` é um volume do Proxmox. Sem `pi_luks_uuid`, o
  `pi_host` pula crypttab, fstab e `secure-unlock`, e o Docker sobe no boot;
- **sem Tailscale:** `ts_ip` e `lan_ip` são o IP dele na bridge dos LXCs, e o
  `lxc.yml` aplica no pi-lab só as flags do LXC (`keyctl`, `/dev/net/tun`),
  não a base dos outros LXCs;
- **sem backup:** `borg_backup_enabled: false` (timer do borgmatic parado e
  nenhum config). Um backup do pi-lab cairia no repositório de produção e
  viraria o archive mais recente para o restore. O acesso ao Borg continua
  instalado, para ensaiar restore aqui;
- **WireGuard próprio** e API keys de mentira para o decluttarr.

Cobre "o playbook roda e o compose sobe". Não cobre ARM64, LUKS de verdade nem
o disco do Pi.

Da sua máquina não há rota até o pi-lab: ele mora na bridge dos LXCs, atrás do
Proxmox (`docs/proxmox.md`, "Rede dos LXCs"). O SSH salta pelo Proxmox, e uma
porta dele chega ao navegador por túnel:

```bash
ssh -N -L 3000:10.50.0.203:3000 root@10.50.0.203
```

Enquanto o comando estiver aberto, `http://localhost:3000` é a porta 3000 do
pi-lab. Para outra porta, troque os dois `3000`; `Ctrl+C` fecha o túnel.

### Preparar o pi-lab

1. Em `../terraform/`, aplicar o volume `/mnt/secure` e o grupo `pi_staging`
   (recria o pi-lab):

   ```bash
   cd ../terraform && tofu plan && tofu apply
   ```

   Confira: `ansible-inventory --graph pi_staging` deve listar `pi-lab`.

2. Gerar uma config WireGuard **nova** na ProtonVPN (account.protonvpn.com →
   Downloads → WireGuard configuration) e pôr `PrivateKey` e `Address` em
   `vault_gluetun_staging_*`, no SOPS. Não dá para reaproveitar a do Pi: a mesma chave
   em duas máquinas derruba o túnel do Pi. É manual porque a ProtonVPN não tem
   API para isso.

   ```bash
   sops inventory/group_vars/all.sops.yaml
   ```

3. Aplicar as flags do LXC (para e sobe o container) e depois a stack:

   ```bash
   ansible-playbook playbooks/lxc.yml --limit proxmox,pi_staging
   ansible-playbook playbooks/arr-stack.yml --limit pi_staging
   ```

   Confira: `ssh root@10.50.0.203 docker compose ls` lista `gluetun` e
   `arr`, e `ssh root@10.50.0.203 docker exec gluetun wget -qO- https://ipinfo.io/ip`
   mostra um IP da ProtonVPN, não o da sua casa.

**Sempre com `--limit pi_staging`.** Sem ele, os playbooks do Pi rodam também
no Raspberry de verdade.

## Adicionar um serviço no Pi

O role segue `docs/padrao-de-role.md`. O que é próprio do Pi:

1. `meta/main.yml` com as dependências:

   ```yaml
   dependencies:
     - role: pi_host
     - role: gluetun              # se sair pela VPN
     - role: borg_client          # se tiver backup ou restore
     - role: secure_links         # se usar caminho fora de appdata_dir
       secure_links_paths:
         - /caminho/que/o/compose/usa
   ```

   Serviço novo não precisa de link: pode gravar direto em
   `{{ appdata_dir }}/<serviço>`. O `secure_links` serve para compose que usa
   caminho fixo fora do LUKS (a stack Arr usa `/mnt/media-stack`): o caminho
   vira symlink para o LUKS sem mexer no compose.
2. Compose em `/opt/<serviço>` e `docker_compose_v2`, portas publicadas só em
   `{{ ts_ip }}`.
3. Backup com `include_role: borg_client, tasks_from: backup` e o monitor em
   `uptime_kuma_backups`. A receita está em `docs/backup.md`, "Serviço novo".
4. Um role `<serviço>_restore` com `-e <serviço>_restore_confirmation=...`.
5. Playbook em `playbooks/` com `hosts: pi_hosts` e entrada no `site.yml`.
   Teste primeiro com `--limit pi_staging`.
6. Rota em `caddy_lab_pi_routes` (`group_vars/all/vars.yml`), que vale para o
   Caddy do Proxmox e para o reserva do Pi, e a porta no grant de `tag:caddy`
   → `tag:pi` no `tailscale/policy.hujson`. O Caddy reserva fala com o
   próprio IP Tailscale, sem passar pela ACL. Reaplique os dois:
   `playbooks/caddy.yml` e `playbooks/caddy-pi.yml`.
