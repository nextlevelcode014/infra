# SLO queimando rápido e SLO queimando devagar

**O que significa:** o serviço está gastando o orçamento de erro mais rápido
do que a meta de 30 dias permite. O `sli` do aviso diz o quê: na
`disponibilidade`, respostas 5xx; na `latencia`, respostas acima do limite
(1 s no Forgejo, 0,5 s no Vaultwarden).

- *Rápido:* acima de 14,4x na última hora. Sem nenhuma resposta boa, chega em
  cerca de 5 min.
- *Devagar:* acima de 6x em 6 h. Uma queda que durou mais de uns 10 min
  também passa por aqui.

No *devagar*, a falha pode ter começado até 6 h antes do aviso. Ache o começo
em `slo:erros:razao{janela="5m"}` antes de comparar com o período anterior.

A regra se resolve sozinha depois do conserto: em até 5 min a rápida, em até
30 min a lenta. O aviso de resolvido leva até uns 7 min a mais. O orçamento gasto só volta conforme a janela de 30 dias anda.

Se o aviso diz *sem valor para avaliar*, ou se chama `DatasourceNoData` ou
`DatasourceError`, nada disso foi medido: faltou a métrica. Siga o runbook *Alvo sem
coleta*, para o `caddy-vps`, o `caddy-proxmox` e o próprio Prometheus.

## Confirmar

1. No painel *SLOs*, qual serviço, qual `sli`, desde quando e quanto sobrou.
   As séries são `slo:erros:razao`, `slo:queima:razao` e
   `slo:orcamento_restante:razao`. O `servico="vaultwarden"` só existe nelas:
   as requisições dele estão em `caddy-proxmox`.
2. O que está falhando, no Explore, fonte *Prometheus*. Para o `forgejo`:

   ```promql
   sum by (code) (rate(caddy_http_request_duration_seconds_count{servico="caddy-vps", server="forge"}[5m]))
   ```

   Para o `vaultwarden`:

   ```promql
   sum by (code) (rate(caddy_http_request_duration_seconds_count{servico="caddy-proxmox", host=~"vault[.].*"}[5m]))
   ```

## Causas conhecidas

| O que se vê | Causa provável |
|---|---|
| Perto das 02:00 (`forgejo`) ou das 02:15 (`vaultwarden`) | o backup, que para o serviço enquanto o Borg copia. Se passou a avisar, ele está demorando mais |
| Atualização ou reboot em andamento | gasto planejado: confira que o serviço voltou |
| `forgejo`, `disponibilidade` | as do forge no runbook *Taxa de erros 5xx alta*. Esse alerta soma todos os sites da VPS e pode não disparar junto |
| `forgejo`, `latencia` | as do runbook *Latência alta* |
| `vaultwarden`, 502 | o container do Vaultwarden parado, ou o caminho do Caddy até o LXC dele |
| `vaultwarden`, `latencia` | o LXC dele sem CPU ou disco, ou a rede entre os LXCs |
| `vaultwarden`, poucas falhas | o tráfego é baixo, quase só o monitor do Kuma, 1 por minuto: 5 falhas em uma hora já avisam |

## Ação

1. `forgejo`: seguir o runbook indicado na tabela.
2. `vaultwarden`:

   ```bash
   ssh root@proxmox 'pct exec 202 -- docker ps -a'
   ssh root@proxmox 'pct exec 202 -- docker logs --since 15m vaultwarden'
   ssh root@proxmox 'pct exec 200 -- curl -sS -m 5 -o /dev/null -w "%{http_code} %{time_total}s\n" http://vaultwarden-lxc:8080/alive'
   ```

3. Com menos de 25 % de orçamento, adiar mudanças arriscadas nesse serviço e
   consertar primeiro o que mais gastou.

**Resolvido quando:** a queima volta para perto de 0 no painel *SLOs*.
