# Uptime Kuma na VPS

`playbooks/uptime-kuma.yml` instala o Uptime Kuma e o AutoKuma na VPS da
Hetzner (`hetzner` na tailnet). Ele roda fora de casa de propósito: se o Pi, o
Proxmox ou a internet de casa caírem, o monitor continua de pé e avisa.

| O quê | Onde |
|---|---|
| Interface | `https://uptime.lab.nextlevelcode.pro` (Caddy da VPS → `127.0.0.1:3001`), só da tailnet |
| Status page pública | `https://status.nextlevelcode.pro` (ver "Status page pública") |
| Dados | `/opt/uptime-kuma/data` (SQLite: monitores, avisos, histórico, status page) |
| Monitores e aviso | **AutoKuma**, a partir de `inventory/group_vars/vps/monitors.yml` |
| E-mail | conta `monitor@nextlevelcode.pro` no [Mailserver](mailserver.md) da própria VPS, pela rede Docker `mailserver_envio` |
| Imagens | `uptime_kuma_image` (major, `:2`) e `uptime_kuma_autokuma_image` (versão exata) |
| Docker | instalado pelo `geerlingguy.docker`, **sem** o usuário `hetzner` no grupo `docker` (use `sudo docker`) |

Ele é servido pelo Caddy **da VPS**, não pelo do Proxmox: se o Proxmox cai, o
monitor continua acessível. O nome `uptime.lab` tem um registro A próprio na
Cloudflare, apontando para o IP Tailscale da VPS; o curinga `*.lab` continua
no Caddy do Proxmox. O Caddy da VPS só aceita conexões da tailnet nesse site.

## Antes de aplicar

1. **Registro na Cloudflare** (zona `nextlevelcode.pro`): tipo `A`, nome
   `uptime.lab`, valor: o IP Tailscale da VPS (`tailscale ip -4` nela),
   **DNS only** (nuvem cinza). Manual porque o DNS público não é gerido por
   este repo.

   Confira: `dig +short @1.1.1.1 uptime.lab.nextlevelcode.pro` devolve esse
   IP, e `jellyfin.lab` continua devolvendo o IP do Caddy do Proxmox.

2. **ACL do Tailscale** (`tailscale/policy.hujson`, colada no console):

   | De | Para | Portas | Para quê |
   |---|---|---|---|
   | seus dispositivos | VPS (`hetzner`) | `tcp:443` | abrir o Uptime Kuma |
   | VPS (`hetzner`) | `tag:caddy` | `tcp:443` | monitorar os `*.lab` |
   | VPS (`hetzner`) | Pi | `udp:53`, `tcp:53` | monitorar o DNS do AdGuard |
   | VPS (`hetzner`) | Pi, Proxmox | `icmp` | os monitores de ping |
   | VPS (`hetzner`) | `forgejo-lxc` | `tcp:2222` | o SSH do Forgejo |

   Monitor novo de ping ou porta para outro host precisa da regra
   correspondente; os HTTP pelos `*.lab` já passam pela regra do `tag:caddy`.

3. **Vault** (`ansible-vault edit inventory/group_vars/all/vault.yml`):

   | Chave | O quê |
   |---|---|
   | `vault_caddy_vps_cloudflare_token` | token da Cloudflare do Caddy da VPS (separado do do Proxmox); numa VPS que já tinha Caddy: `ssh hetzner@hetzner sudo grep CLOUDFLARE_API_TOKEN /etc/caddy/cf-token.env` |
   | `vault_uptime_kuma_username` / `_password` | o admin que você cria no passo 3 da instalação |
   | `vault_uptime_kuma_mailserver_smtp_password` | a senha da conta `monitor@nextlevelcode.pro` no Mailserver, em texto |
   | `vault_mailserver_principal.contas.monitor` | o hash dessa mesma senha (`openssl passwd -6`) |
   | `vault_uptime_kuma_smtp_to` | quem recebe |

4. **Mailserver** na VPS, com a conta `monitor` ([guia](mailserver.md)), para
   o e-mail sair. O Uptime Kuma sobe sem ele: os dois roles criam a rede
   Docker `mailserver_envio`. Sem o Mailserver, o Kuma monitora e não avisa.

## Instalação

1. **Caddy da VPS.** Numa VPS cujo Caddy foi instalado à mão, a primeira
   aplicação: tira o binário custom do caminho do `apt` (`dpkg-divert`; um
   `apt upgrade` o trocaria pelo oficial, sem o plugin da Cloudflare), sobe o
   Caddy para a última versão e o **reinicia** (o `forge.nextlevelcode.pro`
   pisca alguns segundos), e passa o `cf-token.env` de `644` para
   `640 root:caddy`.

   ```bash
   ansible-playbook playbooks/caddy-vps.yml --ask-vault-pass --check --diff
   ansible-playbook playbooks/caddy-vps.yml --ask-vault-pass
   ```

   Confira: `curl -s -o /dev/null -w '%{http_code}\n' https://forge.nextlevelcode.pro`
   responde como antes.

2. **Uptime Kuma.** Na primeira vez instala o Docker na VPS:

   ```bash
   ansible-playbook playbooks/uptime-kuma.yml --ask-vault-pass --check --diff
   ansible-playbook playbooks/uptime-kuma.yml --ask-vault-pass
   ```

   Os erros "No package matching 'docker-ce'" no `--check` são esperados (o
   repositório do Docker só é adicionado na execução real) e aparecem como
   `...ignoring`.

   Confira:

   ```bash
   ssh hetzner@hetzner 'sudo docker ps --filter name=uptime-kuma; id -nG'
   curl -s -o /dev/null -w '%{http_code}\n' https://uptime.lab.nextlevelcode.pro/
   ```

   O `id -nG` não deve listar `docker`.

3. **Primeiro acesso** em `https://uptime.lab.nextlevelcode.pro`: escolha
   **SQLite** e crie o usuário admin com o usuário e a senha do vault. É
   manual porque o Uptime Kuma não aceita esse usuário por variável de
   ambiente; o AutoKuma entra com ele.

4. **AutoKuma**, que cria o aviso por e-mail e os monitores a partir de
   arquivos que o Ansible gera. Agora que o admin existe:

   ```bash
   ansible-playbook playbooks/uptime-kuma.yml --ask-vault-pass
   ```

   Confira na interface: os grupos (Raspberry Pi, Proxmox, VPS), os
   monitores da lista e o aviso **E-mail** ligado nos grupos de host e nos
   monitores de *Backups* e *Atualizações* (ver "Aviso por e-mail"). Em
   *Settings → Notifications*, clique em *Test* no **E-mail**: tem que chegar
   (no formato **● AVISO**, porque o teste não traz o estado). Se você criou
   um aviso à mão antes, apague-o: ficaria duplicado.

5. **Primeiro backup:**

   ```bash
   ssh -t hetzner@hetzner 'cd ~ && sudo borgmatic -c /etc/borgmatic/uptime-kuma.yaml --verbosity 1 --stats'
   ```

   Confira: o monitor *Backup Uptime Kuma* fica verde.

## Trocar o e-mail do Proton pelo Mailserver

Para uma instalação que ainda envia pelo Proton, uma vez só. Rode de
`ansible/`.

1. Gere uma senha para `monitor@nextlevelcode.pro` **sem `{`** (o AutoKuma lê
   cada valor como template; o role a protege, mas não custa evitar), guarde-a
   no gerenciador e gere o hash. É manual porque passa pelo gerenciador e
   pela senha do vault.

   ```bash
   openssl passwd -6
   ansible-vault edit inventory/group_vars/all/vault.yml
   ```

   No editor: o hash em `vault_mailserver_principal.contas.monitor` (com
   prefixo `$6$`) e a senha em `vault_uptime_kuma_mailserver_smtp_password`.
   As variáveis do Proton ficam até o passo 4.

2. **Mailserver:** cria a conta e a rede `mailserver_envio`. O container é
   recriado (a rede nova), e o SMTP e o IMAP piscam alguns segundos.

   ```bash
   ansible-playbook playbooks/mailserver.yml --limit hetzner --ask-vault-pass -e mailserver_ativar=true --check --diff
   ansible-playbook playbooks/mailserver.yml --limit hetzner --ask-vault-pass -e mailserver_ativar=true
   ssh hetzner@hetzner 'sudo docker compose -f /opt/mailserver/compose.yml exec -T mailserver doveadm user monitor@nextlevelcode.pro; sudo docker network inspect mailserver_envio --format "{{range .Containers}}{{.Name}} {{end}}"'
   ```

   Confira: o `doveadm` devolve a conta, e a rede lista o `mailserver-mailserver-1`.

3. **Uptime Kuma:** o container entra na rede e é recriado; o AutoKuma troca
   o SMTP e move o aviso para os grupos de host.

   ```bash
   ansible-playbook playbooks/uptime-kuma.yml --ask-vault-pass --check --diff
   ansible-playbook playbooks/uptime-kuma.yml --ask-vault-pass
   ```

   Confira os avisos ligados (o banco, só leitura):

   ```bash
   ssh hetzner@hetzner "sudo python3 -c \"import sqlite3; c=sqlite3.connect('file:/opt/uptime-kuma/data/kuma.db?mode=ro', uri=True); [print(*r) for r in c.execute('select m.name, m.type from monitor m join monitor_notification mn on mn.monitor_id = m.id order by m.parent, m.name')]\""
   ```

   Saem os três grupos de host (`group`) e os `push` de backup e
   atualizações, nenhum `http`, `ping`, `dns` ou `port`. Depois de 2 min,
   confira que o AutoKuma não ficou regravando os mesmos monitores:

   ```bash
   ssh hetzner@hetzner 'sudo docker logs --since 1m autokuma 2>&1 | grep -ci updat'
   ```

   Tem que dar `0`.

4. **Teste:** em *Settings → Notifications → E-mail → Test*. Tem que chegar,
   no formato **● AVISO**. É manual porque o botão só existe na interface.
   Com o e-mail chegando, apague do vault `vault_uptime_kuma_smtp_username` e
   `vault_uptime_kuma_smtp_password`.

Não há volta ao Proton: o token dele já era recusado (`535`). Problema
depois daqui se corrige para a frente. Um `git revert` sozinho deixaria o
aviso nos grupos **e** nos filhos (o template antigo omite a lista do grupo,
e o AutoKuma mantém o que o arquivo não diz).

## Backup

Prefixo `uptime-kuma-*` no borgmatic da VPS, às 03:00 (`docs/backup.md`):
`/opt/uptime-kuma/data` inteiro. O Uptime Kuma e o AutoKuma **param** por
alguns segundos enquanto o Borg copia o SQLite e voltam com
`up -d --wait` (o AutoKuma só depois do healthcheck do Uptime Kuma; sozinho
ele ficava sem conexão). Monitor *Backup Uptime Kuma*, que o próprio Uptime
Kuma recebe. Restore: "Restore", no fim.

## Operação

### O que monitorar

A lista fica em `inventory/group_vars/vps/monitors.yml`. Cada item vira um
arquivo `.json` em `/opt/uptime-kuma/autokuma/monitors`, e o AutoKuma cria ou
atualiza o monitor. Para acrescentar um serviço:

```yaml
- {id: meu-servico, group: pi, type: http, name: Meu serviço, url: "https://meu-servico.lab.nextlevelcode.pro"}
```

e reaplicar `playbooks/uptime-kuma.yml`. Item que sai da lista tem o monitor
**apagado**. Os tipos usados são `http`, `dns`, `ping` e `port` (campos em
<https://autokuma.bigboot.dev/dev/entity-types/>).

- O container resolve por **DNS público** (Quad9 e Cloudflare), não pelo
  MagicDNS: assim o monitor do Funnel vê o que a internet vê. Por isso ping e
  porta usam o IP Tailscale; os `*.lab` são públicos e resolvem normalmente.
- Sonarr, Radarr e Prowlarr usam `/ping`: a raiz redireciona para
  `http://…/login` (eles não sabem que estão atrás de HTTPS), na porta 80,
  que a VPS não alcança.
- Todo monitor tem `max_retries: 2` (`uptime_kuma_monitor_defaults`): um
  container parado alguns segundos pelo backup não vira e-mail.
- **Não edite pela interface os monitores do AutoKuma:** a próxima
  sincronização desfaz a mudança. Monitor criado à mão fica, e o AutoKuma não
  mexe nele.

### Aviso por e-mail

O e-mail sai pelo Mailserver da própria VPS, como `monitor@nextlevelcode.pro`.
A 587 do host só existe para a tailnet (`tailscale serve`), e um container da
VPS não a alcança. Por isso o Mailserver entra na rede Docker
`mailserver_envio` com o apelido `cliente-piloto.nextlevelcode.pro`, e o
Uptime Kuma entra nela também: usa o mesmo nome dos clientes, e o
certificado vale.

Onde o aviso fica depende do grupo (`aviso_por_grupo` em
`group_vars/vps/monitors.yml`, [ADR 0045](../../docs/decisoes/0045-kuma-avisa-uma-vez-por-grupo-de-host.md)):

| Grupo | Aviso | Uma queda manda |
|---|---|---|
| Raspberry Pi, Proxmox, VPS | no grupo | um e-mail **FORA DO AR** com os filhos fora no *Detalhe* (`Child monitors down: Jellyfin, Sonarr`) e um **NO AR** quando todos voltam |
| Backups, Atualizações | em cada monitor | um e-mail por monitor que cai, e outro quando volta |

Com o grupo de host já fora, um segundo serviço que cai nele **não** manda
e-mail: o grupo continua fora. Olhe o painel antes de dar a queda por
entendida. O grupo leva até 1 min (o intervalo dele) depois das retentativas
do filho.

Mailserver fora, e-mail fora: o Uptime Kuma tenta, falha e registra
`Cannot send notification` no log, sem outro canal. O segundo caminho é o
#120.

O Kuma registra sucesso quando o Mailserver **aceita** o e-mail. Se a
entrega ao destinatário falhar depois, o aviso de falha (bounce) fica na
caixa `monitor@`, que ninguém lê. Sentiu falta de um aviso, olhe lá:

```bash
ssh hetzner@hetzner 'sudo docker compose -f /opt/mailserver/compose.yml exec -T mailserver doveadm mailbox status -u monitor@nextlevelcode.pro messages INBOX'
```

### Atualizações dos hosts: reboot pendente e apt

O role `reboot_watch` (dependência do `vps_host`, do `pi_host` e do
`proxmox_host`; nos LXCs de produção, pelo `lxc.yml`) põe em cada host um
timer de hora em hora que empurra um monitor push do grupo
*Atualizações*:

| Situação no host | Monitor |
|---|---|
| tudo certo | up |
| `/var/run/reboot-required` com mais de 3 dias (`reboot_watch_grace_days`) | down, com os pacotes que pediram o reboot |
| Debian (host do Proxmox): kernel em `/boot` mais novo que o que roda, instalado há mais de 3 dias | down, com os dois kernels |
| `apt-daily-upgrade.service` (quem roda o unattended-upgrades) em `failed` | down, com o motivo |
| um repositório do apt falhando no `apt-get update` | down, com a URL que falhou |
| host fora ou timer parado | down quando passa 2 h sem push |

Os 3 dias evitam e-mail a cada kernel novo: o aviso só sai quando o reboot já
ficou esquecido. O reboot apaga o `/var/run/reboot-required` (tmpfs), e o
próximo push já volta a up.

Repositório quebrado não derruba o `apt-daily`: ele termina com sucesso, os
outros repositórios seguem atualizando e o pacote daquele fica sem correção,
calado. Por isso o script roda o seu próprio `apt-get update --error-on=any`,
que sai com erro se qualquer repositório falhar. Enquanto tudo responde, roda
no máximo a cada 20 h (`reboot_watch_apt_interval_hours`; o resultado fica em
`/var/lib/reboot-watch`). Depois de uma falha, roda de hora em hora, e o
monitor volta a up na primeira hora depois do conserto. Uma falha só vale
depois de repetir 2 min depois (DNS ou espelho fora de sincronia passam
nesse tempo); com o apt ocupado por outro processo, fica o resultado
anterior.

O token sai da senha do Borg + `reboot-<host>`, como o do backup
(`reboot_watch_push_token` em `group_vars/all`). Host novo: uma linha em
`uptime_kuma_reboot_watch` (`group_vars/vps/monitors.yml`), com o
`inventory_hostname` dele. Nos LXCs o monitor só olha o apt: o kernel é o do
Proxmox, e o script não confere reboot dentro do container. O Debian não cria
o `/var/run/reboot-required`; lá a idade do kernel novo conta do ctime do
`vmlinuz` (a hora da instalação). A VM do runner não tem monitor: a rede
isolada não alcança o Uptime Kuma (ADR 0027).

Confira depois de aplicar, no host (o `start` também serve para não esperar a
hora cheia):

```bash
systemctl list-timers reboot-watch.timer   # próxima execução marcada
sudo systemctl start reboot-watch.service && systemctl status reboot-watch.service --no-pager
```

O status tem que terminar em `Deactivated successfully` (o `curl` falha a
unit se o Uptime Kuma recusar o push), e o monitor fica verde.

### Status page pública

`https://status.nextlevelcode.pro` mostra a status page de slug `infra` para
a internet. O Caddy da VPS só deixa passar os caminhos da página (lista em
`Caddyfile.vps.j2`); login, painel e `/socket.io` dão 404, e o painel
completo continua só em `uptime.lab`, pela tailnet. O DNS já está coberto
pelo curinga `*.nextlevelcode.pro`, que aponta para o IP público da VPS.

1. **Criar a página** em `https://uptime.lab.nextlevelcode.pro` (*Status
   Pages → New Status Page*), slug `infra`, e adicionar os monitores. É
   manual porque o AutoKuma 2.0.0 só cria status page, não atualiza, e
   referencia os monitores pelo id numérico. A página fica no `kuma.db`, que
   vai para o Borg. Monitor novo no `monitors.yml` **não** entra na página
   sozinho: adicione-o aqui também. Trocar o slug pede trocar
   `caddy_vps_status_page_slug` em `inventory/group_vars/vps/vars.yml`.

2. **Aplicar o Caddy da VPS:**

   ```bash
   ansible-playbook playbooks/caddy-vps.yml --ask-vault-pass --check --diff
   ansible-playbook playbooks/caddy-vps.yml --ask-vault-pass
   ```

   Confira (de qualquer lugar; o nome resolve para o IP público):

   ```bash
   for p in / /status/infra /api/status-page/infra /api/status-page/heartbeat/infra /dashboard /socket.io/ /metrics /api/badge/1/status; do
     printf '%-36s %s\n' "$p" "$(curl -s -o /dev/null -w '%{http_code}' https://status.nextlevelcode.pro$p)"
   done
   ```

   `/` dá `302`; os três da página, `200`; os quatro últimos, `404`.

### Atualizar

O Uptime Kuma usa a tag de major (`:2`): o `vps-atualizar.yml` traz a versão
nova dentro da 2.x e registra o digest de antes e de depois
(`docs/vps.md`, "Atualizar"). O AutoKuma tem versão exata: sobe trocando
`uptime_kuma_autokuma_image` e reaplicando o `uptime-kuma.yml`, depois de ler
as notas da versão (ele lê o banco do Uptime Kuma).

## Restore

Não há role de restore. À mão, com a stack parada: `borg extract` do archive
`uptime-kuma-*` mais recente para `/opt/uptime-kuma/data` e subir de novo
(`sudo docker compose -f /opt/uptime-kuma/compose.yml up -d --wait`).
