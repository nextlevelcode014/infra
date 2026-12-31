# Taxa de erros 5xx alta

**O que significa:** mais de 5 % das respostas do Caddy da VPS são 5xx, com
pelo menos 5 delas em 5 min, há 5 min. Quem usa está vendo erro.

Se o aviso diz *sem valor para avaliar*, ou se chama `DatasourceNoData` ou
`DatasourceError`, nada disso foi medido: faltou a métrica. Siga o runbook *Alvo sem
coleta*, para o `caddy-vps` e para o próprio Prometheus.

## Confirmar

1. No painel *Caddy da VPS*, a taxa por código. O código já separa as causas,
   na tabela abaixo.
2. Descobrir o site e o caminho. No Explore, fonte *Loki (vps)*:

   ```logql
   sum by (request_host, status) (count_over_time({servico="caddy-vps"} | json | logger="http.log.access.log0" | status >= 500 [5m]))
   ```

   O `uptime.lab`, o `matrix` e o `matrix-rtc` entram na métrica, mas não têm log
   de acesso: com esta consulta vazia, vá ao passo 3.

3. As linhas de erro do próprio Caddy dizem por que ele não alcançou o
   serviço:

   ```logql
   {servico="caddy-vps"} | json | logger=~"http.log.error.*"
   ```

   No forge, o cliente está no `client_ip`: o `remote_ip` é o próprio Caddy,
   que passa por um servidor interno (ADR 0079).

## Causas conhecidas

| O que se vê | Causa provável |
|---|---|
| 502 no forge, `connection refused` | o container do Anubis parado, visto do Caddy; ou o Forgejo parado, visto do Anubis |
| 502 em `status` ou no `uptime.lab` | o container `uptime-kuma` parado ou reiniciando |
| 502 em `matrix` | o container `tuwunel` parado, no LXC `matrix`; às 03:30 é o backup. Ou o caminho pela tailnet |
| 502 em `matrix-rtc` (chamadas do Matrix) | o container `livekit` parado |
| 502 ou 504 com `timeout` | o caminho pela tailnet, ou o serviço travado |
| 500 em todo o forge, com o Forgejo saudável | o Anubis sem o IP do cliente (`X-Real-Ip`), depois de mudar o Caddyfile |
| 500 só em algumas páginas do forge | o Forgejo ou o banco dele |
| Logo depois de uma atualização | a versão nova, ou o serviço ainda subindo |

## Ação

1. Ver os containers do caminho:

   ```bash
   ssh hetzner@hetzner 'sudo docker ps -a'
   ssh hetzner@hetzner 'sudo docker logs --since 15m anubis-forgejo'
   ssh root@proxmox 'pct exec 201 -- docker ps -a'
   ssh root@proxmox 'pct exec 201 -- docker logs --since 15m forgejo'
   ssh root@proxmox 'pct exec 201 -- docker logs --since 15m forgejo-db'
   ```

2. Mudança recente no Caddyfile, no Anubis ou na versão do serviço: voltar
   por PR e reaplicar o playbook do serviço.
3. Proxmox fora por muito tempo: o Pi pode assumir o Forgejo
   (`ansible/docs/pi-recuperacao.md`).

**Resolvido quando:** a taxa de 5xx volta a zero, e não só abaixo de 5 %.
