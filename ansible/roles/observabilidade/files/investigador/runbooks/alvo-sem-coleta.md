# Alvo sem coleta

**O que significa:** o Prometheus não consegue ler as métricas de um alvo há
2 min (`up` em 0). O rótulo `servico` diz qual. Não prova que o serviço
parou: pode ser só a porta de métricas, ou o caminho até ela.

Se o aviso diz *sem valor para avaliar*, ou se chama `DatasourceNoData` ou
`DatasourceError`, nada disso foi medido: o Prometheus da observabilidade não
respondeu. Comece pelo container dele, na lista da *Ação*.

## Confirmar

1. No Explore, fonte *Prometheus*: `up{ambiente="producao"} == 0`. Quantos
   alvos caíram juntos separa as causas, na tabela abaixo.
2. No Uptime Kuma, o monitor do mesmo serviço. Verde lá e `up` em 0 aqui
   aponta para a coleta, não para o serviço.

## Causas conhecidas

| O que se vê | Causa provável |
|---|---|
| Só um alvo, com o serviço no ar | a porta de métricas, o token da coleta (`forgejo`) ou o grant na ACL |
| `caddy-vps` e `anubis-forgejo` juntos | o Caddy da VPS: a coleta do Anubis passa por ele |
| Só `anubis-forgejo` | o container do Anubis |
| Todos os alvos da VPS (`vps`, `caddy-vps`, `anubis-forgejo`) | a VPS, ou o Tailscale dela |
| Todos os alvos de fora do LXC, com `prometheus`, `loki` e `grafana` em 1 | o Tailscale do LXC da observabilidade, ou a ACL |
| Logo depois de uma atualização ou de um reboot | o serviço ainda está subindo |

Com o host do Proxmox fora, este alerta não chega: a observabilidade roda
nele. Quem avisa é o Uptime Kuma, pelo e-mail e pelo Matrix.

## Ação

1. Ver se o alvo está no ar, conforme o `servico`:

   ```bash
   ssh hetzner@hetzner 'systemctl status caddy --no-pager'                            # caddy-vps
   ssh root@proxmox 'pct exec 200 -- systemctl status caddy --no-pager'               # caddy-proxmox
   ssh hetzner@hetzner 'sudo docker ps -a --filter name=anubis-forgejo'               # anubis-forgejo
   ssh root@proxmox 'pct exec 201 -- docker ps -a --filter name=forgejo'              # forgejo
   ssh hetzner@hetzner 'systemctl status prometheus-node-exporter --no-pager'         # vps
   ssh ubuntu@nextlevelcode 'systemctl status prometheus-node-exporter --no-pager'    # pi
   ssh root@proxmox 'systemctl status prometheus-node-exporter --no-pager'            # proxmox
   ssh root@proxmox 'pct exec 207 -- systemctl status prometheus-node-exporter --no-pager'   # matrix
   ssh root@proxmox 'pct exec 205 -- docker compose -f /opt/observabilidade/compose.yml ps'  # a própria stack
   ```

2. Se está parado, ler o motivo no log dele antes de subir de novo: o
   reinício pode apagar a pista.
3. Se está no ar, conferir o caminho a partir do LXC da observabilidade:
   `ssh root@proxmox 'pct exec 205 -- tailscale status'`. Mudança recente na
   ACL (`ansible/tailscale/policy.hujson`) é a primeira suspeita.
4. Reaplicar o playbook do serviço quando a configuração no host divergir do
   repositório.

**Resolvido quando:** `up` volta a 1 e o aviso de resolvido chega.
