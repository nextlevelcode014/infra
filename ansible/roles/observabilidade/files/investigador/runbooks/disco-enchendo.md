# Disco enchendo

**O que significa:** um disco de um host está há 15 min com mais de 80 %
ocupado e menos de 150 GiB livres. O aviso diz o host (`servico`) e o ponto de
montagem. Nada parou ainda: com o disco cheio, os bancos deixam de gravar, e
param todos os serviços que o dividem.

Se o aviso diz *sem valor para avaliar*, ou se chama `DatasourceNoData` ou
`DatasourceError`, nada disso foi medido: siga o runbook *Alvo sem coleta*.

## Confirmar

1. O espaço agora:

   ```bash
   ssh hetzner@hetzner 'df -h /'                       # vps
   ssh ubuntu@nextlevelcode 'df -h / /mnt/secure'      # pi
   ssh root@proxmox 'df -h /'                          # proxmox
   ssh root@proxmox 'pct exec 207 -- df -h /'          # matrix
   ```

2. No painel *Hosts*, o gráfico *Uso de disco* em 30 dias. Uma rampa é
   crescimento normal; um degrau é algo que aconteceu naquela hora.

Dos LXCs, só o `matrix` entra neste alerta. O do thin pool, que eles dividem:
`ssh root@proxmox 'lvs'`, coluna `Data%`.

## Causas conhecidas

| O que se vê | Causa provável |
|---|---|
| Degrau depois de um restore | a cópia `data.antes-restore-<data>` que ficou em `/opt/<serviço>` |
| Degrau depois de uma atualização | as imagens antigas do Docker |
| Rampa no `matrix` | o histórico e a mídia do Matrix, que não são apagados por idade: aumente o disco (`docs/tuwunel.md`, "Operação") |
| Rampa no `/mnt/secure` do `pi` | downloads, fotos ou arquivos. Com menos de 100 GiB livres, o `disk-guard` para o qBittorrent |

## Ação

1. Achar o que ocupa, do host do aviso. No `pi`, troque o `/` por
   `/mnt/secure` se o aviso for dele:

   ```bash
   ssh hetzner@hetzner 'sudo du -xh --max-depth=3 / 2>/dev/null | sort -rh | head -25'
   ssh hetzner@hetzner 'sudo docker system df'
   ```

2. Cópia de um restore já conferido: apagar pelo passo do guia dele
   (`ansible/docs/<serviço>-restore.md`).
3. Imagens antigas: `sudo docker image prune -a` apaga as que nenhum container
   usa, inclusive a que serviria para voltar uma atualização recente.
4. Dado que cresce e deve ficar: aumentar o disco ou mudar o dado de lugar.
   Não apague à mão nada de dentro da pasta de um serviço.

**Resolvido quando:** o uso volta a menos de 80 %, ou sobram 150 GiB, e o aviso
de resolvido chega.
