# Aviso do Kuma falhou

**O que significa:** o Uptime Kuma tentou mandar um aviso e não conseguiu. O
rótulo `aviso` diz por qual canal (`E-mail`, `Matrix`). Há dois problemas: o
canal, e o que o Kuma estava tentando avisar.

## Confirmar

1. O motivo está na linha seguinte do log:

   ```bash
   ssh hetzner@hetzner 'sudo docker logs --since 1h uptime-kuma 2>&1 | grep -A3 "Cannot send"'
   ```

2. Abrir o Uptime Kuma e ver qual monitor caiu ou voltou: aquele aviso pode
   não ter chegado por canal nenhum.

## Causas conhecidas

| O que se vê | Causa provável |
|---|---|
| Só `Matrix` | o `matrix.org` fora, ou o token do bot recusado |
| Só `E-mail`, sem conexão (recusada, timeout ou nome não resolvido) | o Mailserver parado ou reiniciando |
| Só `E-mail`, autenticação recusada | a senha da conta de envio trocada num lado só |
| Os dois canais | a rede ou o DNS do container do Kuma, ou duas falhas independentes: o e-mail vai ao Mailserver por dentro do Docker, e o Matrix sai para a internet |

## Ação

1. Tratar primeiro o monitor que caiu, se houver um.
2. E-mail: `ansible/docs/uptime-kuma.md`, "Aviso por e-mail". Matrix: o mesmo
   doc, "Aviso pelo Matrix".
3. Depois de corrigir, usar o **Testar** da notificação na interface do Kuma.

**Resolvido quando:** o **Testar** chega pelo canal. O aviso de resolvido do
Grafana não serve de prova: ele sai 5 min depois da última falha, com o canal
consertado ou não.
