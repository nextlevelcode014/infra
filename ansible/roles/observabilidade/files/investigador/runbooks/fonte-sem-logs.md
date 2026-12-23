# Fonte sem logs

Vale para todas as regras `Fonte sem logs (<fonte>)`.

**O que significa:** nenhuma linha do serviço que serve de sinal de vida
chegou ao Loki na janela da regra: 15 min, ou 26 h na do Uptime Kuma. O
serviço pode estar bem: o que parou pode ser o Alloy ou o caminho até o Loki.

Se o aviso diz *sem valor para avaliar*, ou se chama `DatasourceNoData` ou
`DatasourceError`, nada disso foi medido: o Loki não respondeu à consulta. Veja os
containers do LXC da observabilidade antes dos hosts:

```bash
ssh root@proxmox 'pct exec 205 -- docker compose -f /opt/observabilidade/compose.yml ps'
```

## Confirmar

1. No Explore, na fonte de dados *Loki (<fonte>)*, procurar a última linha:

   | Regra | Consulta |
   |---|---|
   | `vps` | `{servico="caddy-vps"}` |
   | `vps: uptime-kuma` | `{servico="uptime-kuma"}` |
   | `pi` | `{servico="systemd-pi"}` |
   | `caddy-proxmox` | `{servico="caddy-proxmox"}` |
   | `proxmox` | `{servico="systemd-proxmox"}` |

2. Uma fonte só ou várias? Várias juntas apontam para o LXC da
   observabilidade (a entrada do Loki), e não para os hosts.
3. O alerta *Alvo sem coleta* do mesmo host disparou junto? Então o host ou a
   rede dele caiu, e o runbook a seguir é o de lá.

## Causas conhecidas

| O que se vê | Causa provável |
|---|---|
| `pi`, depois de um reboot | o volume cifrado ainda está fechado, e o Alloy roda no Docker, que espera por ele |
| `caddy-proxmox`, com o Uptime Kuma ou a VPS fora | falta de pedidos: o sinal de vida são os monitores do Kuma. O Caddy pode estar saudável |
| `vps: uptime-kuma` | o backup diário não parou e subiu o container, ou o driver `journald` dele quebrou |
| `status=403` com `dropping data` no log do Alloy | a entrada do Loki não reconhece o IP de origem |
| Alloy parado ou reiniciando | configuração ou versão nova do Alloy |

## Ação

1. No `pi`, depois de um reboot, abrir o volume. O alerta se resolve sozinho
   minutos depois:

   ```bash
   ssh -t ubuntu@nextlevelcode secure-unlock
   ```

2. Ver o Alloy do host:

   ```bash
   ssh hetzner@hetzner 'sudo docker compose -f /opt/alloy/compose.yml logs --since 30m'              # vps
   ssh ubuntu@nextlevelcode 'sudo docker compose -f /opt/alloy/compose.yml logs --since 30m'         # pi
   ssh root@proxmox 'pct exec 200 -- docker compose -f /opt/alloy/compose.yml logs --since 30m'      # caddy-proxmox
   ssh root@proxmox 'journalctl -u alloy --since "-30 min" --no-pager'                               # proxmox
   ```

3. Com `403`, seguir "Se o Alloy levar 403" em
   `ansible/docs/observabilidade.md`.
4. Com o Alloy saudável, ver se a origem ainda escreve no journal do host:

   ```bash
   ssh hetzner@hetzner 'sudo journalctl -u caddy --since "-30 min" --no-pager | tail'               # vps
   ssh ubuntu@nextlevelcode 'sudo journalctl _SYSTEMD_UNIT=init.scope --since "-30 min" --no-pager | tail'  # pi
   ssh root@proxmox 'pct exec 200 -- journalctl -u caddy --since "-30 min" --no-pager' | tail       # caddy-proxmox
   ssh root@proxmox 'journalctl _SYSTEMD_UNIT=init.scope --since "-30 min" --no-pager | tail'       # proxmox
   ```

5. Na `vps: uptime-kuma`, conferir se o último backup do Kuma rodou
   (`ansible/docs/uptime-kuma.md`, "Backup").

**O buraco nos logs:** se o Alloy ficou parado, ao voltar ele lê do journal o
que ficou para trás, até o limite de idade dele. Se estava no ar e o Loki
recusou ou não respondeu, ele descarta o lote depois das tentativas, e
aquelas linhas não chegam mais ao Loki. Nos dois casos, elas seguem no journal
do host. Buraco no Loki não quer dizer que nada aconteceu.

**Resolvido quando:** as linhas voltam a aparecer no Explore.
