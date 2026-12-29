# Latência alta

**O que significa:** 5 % das requisições que passam pelo Caddy da VPS levam
mais de 1 s, há 10 min. O serviço está no ar, mas lento: o Uptime Kuma pode
seguir verde.

Se o aviso diz *sem valor para avaliar*, ou se chama `DatasourceNoData` ou
`DatasourceError`, nada disso foi medido: faltou a métrica. Siga o runbook *Alvo sem
coleta*, para o `caddy-vps` e para o próprio Prometheus.

## Confirmar

1. No painel *Caddy da VPS*, o p95 e a taxa de requisições. Comparar com o
   mesmo horário da véspera.
2. Descobrir qual site puxa o número. As métricas deste Caddy não separam por
   host; o log separa. No Explore, fonte *Loki (vps)*:

   ```logql
   quantile_over_time(0.95, {servico="caddy-vps"} | json | logger="http.log.access.log0" | unwrap duration | __error__="" [5m]) by (request_host)
   ```

   O `uptime.lab` entra na métrica, mas não tem log de acesso: não aparece
   aqui. O `matrix` também não, e o normal dele é lento: o aplicativo aberto
   segura uma requisição à espera de novidade.

3. Se for o forge, abrir o painel *Caminho do forge* e começar pelo *Como
   ler*: ele separa Caddy da VPS → Anubis → Forgejo por comparação.

## Causas conhecidas

| O que se vê | Causa provável |
|---|---|
| `/api/healthz` lento e a coleta direta do Forgejo rápida | o trecho entre a VPS e o Forgejo: rede ou Anubis |
| Os dois lentos | o Forgejo, o banco dele ou a rede do LXC |
| Os dois lentos, com o mesmo atraso fixo em todo caminho, e CPU e pressão normais | a rede do LXC do Forgejo, e não o serviço |
| Os dois lentos, com CPU ou pressão alta no painel *Hosts* | falta de recurso no Proxmox: backup, atualização ou outro LXC |
| `/api/healthz` rápido e o p95 alto | requisições pesadas (clone, download de arquivo), não o caminho |
| Nenhum site lento no log | o Matrix com aplicativos conectados: é espera, não lentidão |
| Taxa de requisições muito acima do normal | robô ou varredura |

## Ação

1. Requisição pesada legítima: esperar terminar. Se voltar sempre, a meta é
   que precisa de ajuste, e não o serviço.
2. Falta de recurso: achar quem consome, no painel *Hosts* e com
   `ssh root@proxmox 'pct exec 201 -- docker stats --no-stream'`.
3. Forgejo ou banco lento: ler
   `ssh root@proxmox 'pct exec 201 -- docker logs --since 30m forgejo'` antes
   de reiniciar.
4. Rede do LXC: ver se há um atraso configurado na interface (`netem` na
   saída), que pode ter sobrado de um ensaio:

   ```bash
   ssh root@proxmox 'pct exec 201 -- tc qdisc show dev tailscale0'
   ```

   Com `netem` na saída, e sem um ensaio em andamento, remover. Depois, a
   consulta de cima não mostra mais `netem`:

   ```bash
   ssh root@proxmox 'pct exec 201 -- tc qdisc del dev tailscale0 root'
   ```

   Sem `netem`, conferir o caminho com
   `ssh root@proxmox 'pct exec 201 -- tailscale ping hetzner'`. As primeiras
   respostas podem vir por `DERP`; se nenhuma vier direta, o tráfego está
   passando pelo relay.
5. Robô: conferir as decisões do Anubis no *Caminho do forge*
   (`ansible/docs/anubis.md`).

**Resolvido quando:** o p95 fica abaixo de 1 s e o aviso de resolvido chega.
