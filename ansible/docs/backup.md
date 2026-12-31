# Backup (borgmatic)

Todo serviço com dado faz backup no mesmo repositório Borg (BorgBase), cada um
com o seu prefixo: `forgejo-*`, `vaultwarden-*`, `arr-*`, `adguard-*`, `fmd-*`, `audiobookshelf-*`,
`bread-of-life-*`, `hermes-*`, `tuwunel-*` e `uptime-kuma-*`. As fotos ficam fora dele, na mesma conta: o Immich
(`immich-*`) num repositório só dele, com a mesma chave e senha (ADR 0016,
`docs/immich.md`), e o Nextcloud AIO com o Borg dele, num repositório
próprio (`docs/nextcloud.md`). Serviço com repositório próprio passa
`borg_backup_repo` ao `tasks_from: backup`, e o host dele entra em
`borg_known_hosts`. Quem roda é o
[borgmatic](https://torsion.org/borgmatic/); os restores continuam chamando o
`borg` direto (`roles/borg_restore`, `docs/*-restore.md`).

## Como funciona

- O role `borg_client` instala a chave, a senha, o `known_hosts`, o borgmatic
  (pacote do Ubuntu) e **um timer por host**: o `borgmatic.timer`, que roda
  `borgmatic -c /etc/borgmatic`. Ele lê todos os `.yaml` do diretório e faz
  um serviço depois do outro.
- Cada role de serviço põe o seu `/etc/borgmatic/<serviço>.yaml` com
  `include_role: borg_client, tasks_from: backup`. Esse config diz o que
  guardar, o que excluir, como parar e subir a stack em volta do
  `borg create`, a retenção (7 diários, 4 semanais, 3 mensais, só dentro do
  prefixo dele) e para onde avisar.
- Ao fim de cada serviço, o borgmatic avisa um **monitor push** no Uptime
  Kuma (grupo *Backups*). O monitor cai com o aviso de falha, na hora, ou
  quando passa 26 h sem aviso nenhum. As duas coisas viram e-mail.
- Não há `check` do repositório: no compartilhado, cada serviço leria
  tudo de novo. Os scripts antigos também não faziam.

| Host | Horário | Serviços, em ordem |
|---|---|---|
| `forgejo` (LXC) | 02:00 | forgejo |
| `vaultwarden` (LXC) | 02:15 | vaultwarden |
| `pi` | 02:30 | adguard, arr, audiobookshelf, fmd, immich |
| `bread-of-life` (LXC) | 02:45 | bread-of-life |
| `hetzner` (VPS) | 03:00 | mailserver (quando ativado), uptime-kuma |
| `hermes` (LXC) | 03:15 | hermes |
| `matrix` (LXC) | 03:30 | tuwunel |

Os horários ficam em `borg_backup_times` (`group_vars/all/vars.yml`). Entre
hosts a trava do Borg ainda é disputada (`borg_lock_wait`: 10 min). O
Immich não entra nessa conta: o repositório dele é outro.

O timer é `Persistent`: um host desligado na hora roda o backup assim que
ligar. No Pi, isso acontece antes do `secure-unlock`: sem o LUKS não há
Docker nem appdata, e todo config falharia, inclusive os hooks que sobem as
stacks. Por isso o `pi_host` põe um drop-in no `borgmatic.service` com
`ConditionPathIsMountPoint=/mnt/secure`, e a execução é pulada sem erro. O
aviso de falha também não sairia: antes do unlock o Uptime Kuma não
responde ao Pi. Quem avisa é o monitor, depois de 26 h sem push. Rode o
backup à mão depois do unlock (abaixo).

Confira, no Pi:

```bash
systemctl cat borgmatic.service | grep ConditionPathIsMountPoint
```

Deve mostrar `ConditionPathIsMountPoint=/mnt/secure`. Uma execução pulada
aparece no `journalctl -u borgmatic` como `unmet condition check`.

O `borgmatic.service` vem do role da borgbase com `ConditionACPower=true`:
com o notebook do Proxmox na bateria (queda de luz), os LXCs pulam o backup
da noite sem erro. Quem avisa é o monitor, depois de 26 h sem aviso.

## Rodar, ver e conferir

```bash
# Rodar agora (todos os serviços do host, ou só um):
sudo systemctl start borgmatic.service
sudo borgmatic -c /etc/borgmatic/fmd.yaml --verbosity 1 --stats

# Log da última execução do timer:
sudo journalctl -u borgmatic --since today

# Próxima execução:
systemctl list-timers borgmatic.timer

# Archives de um serviço:
sudo borgmatic -c /etc/borgmatic/fmd.yaml repo-list
```

`journalctl` deve terminar sem `ERROR` e o monitor *Backup <serviço>* deve
ficar verde no Uptime Kuma.

## Serviço novo

1. No role do serviço, depois do compose:

   ```yaml
   - name: Configurar o backup do <serviço>
     ansible.builtin.include_role:
       name: borg_client
       tasks_from: backup
     vars:
       borg_backup_name: <serviço>          # prefixo dos archives e do monitor
       borg_backup_sources: [/caminho/absoluto]
       borg_backup_commands:                 # opcional: parar e subir
         - before: action
           when: [create]
           run: [docker compose -f /opt/<serviço>/compose.yml stop <container>]
         - after: action
           when: [create]
           run: &up [docker compose -f /opt/<serviço>/compose.yml start <container>]
         - after: error
           run: *up
   ```

   O `after: error` é o que sobe a stack de volta se o backup falhar no meio.
   O cabeçalho de `roles/borg_client/tasks/backup.yml` lista as outras
   variáveis.
2. `<serviço>: <Rótulo>` em `uptime_kuma_backups`
   (`group_vars/vps/monitors.yml`) e reaplicar `playbooks/uptime-kuma.yml`.
3. Host novo com backup: uma entrada em `borg_backup_times` e o grant de
   `tcp:443` para `tag:caddy-vps` na ACL (`tailscale/policy.hujson`). Sem o
   grant o backup roda, mas o aviso não chega, e o monitor cai em 26 h.
   Para conferir a rede de dentro do host (pelo IP Tailscale: no desktop,
   `forgejo-lxc` é o SSH do Git):

   ```bash
   ssh root@forgejo-lxc curl -s -o /dev/null -w '%{http_code}\n' https://uptime.lab.nextlevelcode.pro/api/push/x
   ```

   Qualquer código HTTP (404 inclusive) prova que a rede passa; `000` é a
   ACL bloqueando.

## Histórico

Até outubro de 2026 cada serviço tinha um `backup-*.sh` e um cron próprios
(#58). A troca apagou os dois em todos os hosts. Se algum dia aparecer um
cron `Backup Borg do ...` no `crontab -l` do root, ele é dessa época e roda
em dobro com o borgmatic: apague.
