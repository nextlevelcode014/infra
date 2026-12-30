# VPS (Hetzner)

A VPS fica fora de casa e serve:

- o **Caddy público** (`*.nextlevelcode.pro`, hoje o `forge` e o `status`) e os **sites
  privados** que moram nela (`uptime.lab`, só da tailnet), pelo
  `playbooks/caddy-vps.yml`;
- o **site** (`nextlevelcode.pro` e `www`), arquivo estático no mesmo Caddy
  (`playbooks/site-publico.yml`, ver `docs/site-publico.md`);
- o **Anubis** na frente do `forge` (`playbooks/anubis.yml`, ver `docs/anubis.md`);
- o **Matrix**, com as chamadas de voz e vídeo (`playbooks/tuwunel.yml`, ver `docs/tuwunel.md`);
- o **Uptime Kuma** (`playbooks/uptime-kuma.yml`, ver `docs/uptime-kuma.md`).

## Base

Na frente da VM fica o **firewall da Hetzner Cloud** (`vps-publica`, do
`terraform/hetzner/`): só `80`/`443` TCP, `41641` UDP (Tailscale direto),
`7882` UDP e `7881` TCP (chamadas do Matrix) e ICMP chegam nela. O piloto de correio acrescenta TCP/25 em IPv4 quando
ativado no Terraform. Ele vale mesmo com o UFW desligado, e é ele que deixa a 22
fechada desde o boot.

Dentro dela, todo playbook da VPS aplica antes o role `vps_host` (e o
`playbooks/vps.yml` aplica só ele):

- **UFW:** entrada negada por padrão; abertos só `80` e `443` para a internet
  (IPv4 e IPv6) e tudo que chega pela `tailscale0`. Na tailnet, quem filtra é
  a ACL (`tailscale/policy.hujson`). A porta 22 pública fica fechada.
- **sshd endurecido** (`/etc/ssh/sshd_config.d/00-nextlevelcode.conf`): sem
  senha e sem root. É segunda camada: a administração é pelo Tailscale SSH.
- **unattended-upgrades** ligado, só atualização de segurança e sem reboot
  automático. O `reboot-watch` avisa no Uptime Kuma quando o reboot fica
  pendente há mais de 3 dias, o unattended-upgrades falha ou um repositório
  do apt para de responder (`docs/uptime-kuma.md`).
- **fail2ban** no jail do sshd, ignorando a tailnet. Com a 22 fechada ele não
  vê nada: é fallback para o dia em que o UFW cair.
- **Log do Docker com rotação** (10 MB × 3 por container,
  `docker_daemon_config` em `group_vars/vps`, [`docker-daemon.md`](docker-daemon.md)).
  Só vale para container recriado depois da mudança. Exceção: o
  `uptime-kuma` loga no journal do host (driver `journald`, ADR 0049), com a
  retenção do journal; o `docker logs` dele vem do cache do Docker.
- timezone, pelo role `common`.

## Atualizar

Atualização de **segurança** do Ubuntu entra sozinha (unattended-upgrades,
acima). O resto é sob demanda (ADR 0003), quando você puder ficar de olho:
pacotes que não são de segurança (os do `-updates` do Ubuntu e os dos
repositórios de terceiros, como o do Docker) e as imagens das stacks.

```bash
ansible-playbook playbooks/vps-atualizar.yml
```

Usa o role `atualizar_maquina`, o mesmo do Proxmox (ADR 0033). Faz, nesta
ordem: `apt dist-upgrade`, `pull` das imagens de cada stack (todo
`/opt/*/compose.yml`, então uma stack nova entra sem mudar o playbook),
`up -d` de cada uma (recria só o container cuja imagem mudou) e apaga as
imagens antigas. A stack sem container rodando quando o playbook confere
fica de fora, como o Mailserver desativado: o `up -d` a religaria. Stack em
crash loop também fica de fora; ela sobe pelo playbook do serviço. Se houver
um backup rodando, o playbook espera ele terminar antes do `up -d` e, passada
1 h, falha sem mexer nas stacks. A que o backup já tinha parado na
conferência sai no aviso das paradas: repita o playbook quando ele terminar.
Só troca imagem: config nova continua sendo o playbook do
serviço. Imagem com versão exata (Anubis, AutoKuma, Mailserver) não muda
aqui; sobe trocando a variável (`docs/anubis.md` e `docs/uptime-kuma.md`,
"Atualizar"; no Mailserver, `mailserver_image` em
`roles/mailserver/defaults/main.yml`).

Quando o pacote do Tailscale atualiza, a conexão cai e volta sozinha, e o
playbook segue (`docs/pi.md`, "Se a conexão cair").

Quando o pacote do Docker atualiza, o `dockerd` reinicia e todo container da
VPS cai por alguns segundos, o Uptime Kuma junto: os monitores podem mandar
um aviso de queda e de volta.

No fim, mostra o que mudou por container e grava o log completo em
`/var/log/atualizar/<data>.log`, com o digest de antes para voltar uma
imagem (`docs/pi.md`, "Atualizar", tem o como).

Confira:

```bash
ssh hetzner@hetzner 'sudo docker ps -a --format "{{.Names}} {{.Status}}" | grep -v "Up"'
```

Sem saída, nenhum container está parado ou reiniciando. O `-a` importa: sem
ele, o `docker ps` só lista o que está rodando, e o parado não aparece. Um
container parado de propósito também sai aqui.

Não reinicia: se o SO pedir reboot, o playbook avisa no fim. A VPS não tem
LUKS, então o reboot é só esperar um minuto, sem o Uptime Kuma e os domínios
públicos nesse tempo:

```bash
ssh hetzner@hetzner sudo reboot
```

Confira: `ssh hetzner@hetzner uptime` mostra o boot novo, e o monitor
*Atualizações VPS* fica verde (`sudo systemctl start reboot-watch.service`
para não esperar a hora cheia).

Porta publicada pelo Docker passa por cima do UFW. Os serviços web publicam
em `127.0.0.1:`, e o Caddy chega por localhost. O
[Mailserver](mailserver.md) é a exceção, quando ativado: TCP/25 no IPv4 público
com firewall da Hetzner, e clientes em loopback via Tailscale Serve. A outra é
a mídia das chamadas do [Matrix](tuwunel.md): `7882/udp` e `7881/tcp` no IPv4
público.

IPv6: o firewall já aceita 80/443, mas nenhum domínio tem registro AAAA, então
ninguém chega por IPv6. Para ligar, basta o AAAA na Cloudflare.

Regra criada à mão fica no UFW (o Ansible só acrescenta): confira com
`sudo ufw status verbose` e apague o que não estiver no role.

Segredos vêm do SOPS: o token da Cloudflare **próprio da VPS**
(`vault_caddy_vps_cloudflare_token`, separado do do Proxmox) e o acesso ao Borg. O Docker roda com `sudo`: o
usuário `hetzner` não fica no grupo `docker`.

## VPS nova (ou reinstalada)

O que vem antes de o Ansible conseguir entrar, mais o DNS público:

1. **Criar a VPS** (Ubuntu 26.04) com o usuário `hetzner` e sudo sem senha.
   Reinstalar (*Rebuild* no console, depois de desligar a `rebuild_protection`)
   mantém o mesmo servidor, então o firewall da Hetzner continua na frente.
   VPS nova é outro servidor: o `terraform/hetzner/` ainda não sabe criá-la
   (infra#132), e até ela entrar no Terraform não tem firewall da Hetzner. O
   `local.vps_id` de `terraform/hetzner/imports.tf` aponta para a VPS antiga:
   troque pelo ID da nova antes do próximo `tofu plan`, ou ele falha.

   O sudo sem senha:

   ```bash
   echo 'hetzner ALL=(ALL) NOPASSWD:ALL' | sudo tee /etc/sudoers.d/hetzner
   sudo chmod 440 /etc/sudoers.d/hetzner
   ```

2. **Tailscale no host.** Remova antes o nó `hetzner` antigo no console, para
   o nome ficar livre. É por aqui que o Ansible entra (Tailscale SSH):

   ```bash
   curl -fsSL https://tailscale.com/install.sh | sh
   sudo tailscale up --ssh --hostname=hetzner
   tailscale ip -4
   ```

   Confira, do seu computador: `ssh hetzner@hetzner.<tailnet>.ts.net true`.
   A tag da VPS e a policy do Tailscale SSH precisam permitir o usuário
   `hetzner`.

   O nó novo costuma vir com outro IP Tailscale. A entrada do Loki reconhece
   a VPS por ele (ADR 0041): grave-o em `vault_vps_tailscale_ip`, no SOPS, e reaplique
   a observabilidade. Sem isso, todo envio de logs da VPS leva `403` e se
   perde, e o `alloy-vps.yml` recusa aplicar.

   ```bash
   sops inventory/group_vars/all.sops.yaml   # vault_vps_tailscale_ip
   ansible-playbook playbooks/observabilidade.yml
   ```

   Confira que bate com o da VPS (o valor sai mascarado, por isso a
   comparação em vez de um `debug`):

   ```bash
   ansible localhost -m assert -e "ip=$(ssh hetzner@hetzner 'tailscale ip -4')" -a "that='vps_tailscale_ip == ip'"
   ```

3. **Cloudflare** (zona `nextlevelcode.pro`, DNS only):

   | Nome | Tipo | Valor |
   |---|---|---|
   | `*` | A | IP público novo da VPS |
   | `@` (apex) | A | IP público novo da VPS |
   | `uptime.lab` | A | IP Tailscale novo (o do passo 2) |

   O curinga `*.lab` fica como está (Caddy do Proxmox; na contingência,
   Caddy reserva do Pi, `docs/pi-recuperacao.md`). A VPS não atende o `*.lab`.

4. **Base, antes de tudo:** o primeiro playbook liga o UFW, o sshd endurecido
   e o resto da base:

   ```bash
   ansible-playbook playbooks/vps.yml
   ```

   Confira na VPS: `sudo ufw status verbose` mostra `deny (incoming)`, 80,
   443 e a `tailscale0`. De fora da tailnet,
   `nc -zv -w 5 <IP público> 22` tem que falhar (timeout).

5. **Aplicar os serviços:**

   ```bash
   ansible-playbook playbooks/anubis.yml
   ansible-playbook playbooks/site-publico.yml
   ansible-playbook playbooks/tuwunel.yml
   ansible-playbook playbooks/caddy-vps.yml
   ansible-playbook playbooks/uptime-kuma.yml
   ansible-playbook playbooks/node-exporter.yml --limit vps
   ```

   O `site-publico.yml` precisa do `bun` e do clone do site no computador
   (`docs/site-publico.md`, "Antes de aplicar").

   O Uptime Kuma sobe sem o Mailserver, mas só avisa por e-mail depois dele
   (`docs/mailserver.md`, ADR 0045). O `node_exporter` é o que a
   observabilidade coleta da VPS (ADR 0042); sem ele, a *Alvo sem coleta* dispara para `vps`. O Anubis vem antes: o Caddy aponta o `forge` para ele, e sem ele o `forge`
   dá 502.

   Confira: `forge.nextlevelcode.pro`, `nextlevelcode.pro`,
   `matrix.nextlevelcode.pro/_matrix/client/versions` e `uptime.lab.nextlevelcode.pro`
   respondem.

6. **Dados do Matrix:** siga o [`tuwunel-restore.md`](tuwunel-restore.md) antes
   das 03:00 e sem criar conta nenhuma. Depois do backup da noite, o servidor
   vazio vira o archive mais recente.

7. **Dados do Uptime Kuma** (monitores, avisos, histórico), se quiser recuperar
   em vez de configurar de novo: com o container parado, `borg extract` do
   archive `uptime-kuma-*` mais recente para `/opt/uptime-kuma/data`, e subir.
