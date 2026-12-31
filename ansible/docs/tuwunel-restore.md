# Restore do Matrix (Tuwunel)

Substitui `/opt/tuwunel/data` por um archive `tuwunel-*` do LXC `matrix`, o mais
recente se você não disser outro. Voltam as contas, as salas, as mensagens e a
mídia. O `tuwunel.yml` nunca restaura.

## Antes de executar

1. **O Tuwunel instalado,** com `playbooks/tuwunel.yml`, na mesma versão do
   backup. Num LXC novo, siga a "Instalação" do [`tuwunel.md`](tuwunel.md) até o
   passo 6, sem o `-e` dele: o servidor fica preparado e parado, à espera daqui.
2. **O archive certo.** Veja os nomes, de uma máquina que já tem backup, porque um
   LXC novo ainda não tem a configuração dele:

   ```bash
   ssh hetzner@hetzner 'sudo borgmatic -c /etc/borgmatic/uptime-kuma.yaml repo-list --match-archives "sh:tuwunel-*"'
   ```

3. **Fora das 03:30,** quando o backup para o Tuwunel.

## Executar

Da raiz do repo, no host:

```bash
log=~/.local/share/sbx-agente/tuwunel-restore-$(date +%H%M).log; (cd ansible && ansible-playbook playbooks/tuwunel-restore.yml -e tuwunel_restore_confirmation=RESTORE_TUWUNEL) > "$log" 2>&1; tail -5 "$log"
```

Para usar outro archive, acrescente `-e borg_restore_archive=<nome>` ao
`ansible-playbook`, com o nome exato do `repo-list`.

**Archive feito na VPS,** de antes de o servidor vir para o LXC: acrescente
`-e tuwunel_restore_source_host=hetzner`, senão o playbook não o acha.

O playbook lê o banco extraído inteiro antes de parar o servidor, e desiste se
achar corrupção. Os dados atuais ficam em `data.antes-restore-<data>`.

**Num LXC novo,** termine a "Instalação" do [`tuwunel.md`](tuwunel.md) antes de
conferir:

1. Reaplique o `tuwunel.yml`, sem o `-e`: é o que liga o backup, desligado
   enquanto não havia banco.
2. Passos 7, 8, 10 e 11. O IP Tailscale mudou, e o LiveKit e o Caddy da VPS ainda
   apontam para o antigo: sem isso, o Matrix responde 502. Pule o 9, porque as
   contas vieram do backup.

## Conferir

1. O archive usado e a integridade:

   ```bash
   grep -hE 'Archive restaurado|Banco extraído' ~/.local/share/sbx-agente/tuwunel-restore-*.log
   ```

2. O aplicativo abre as conversas antigas e envia uma mensagem. O que foi
   enviado depois do backup some do servidor. Um aparelho que entrou depois
   dele precisa entrar de novo.
3. Com tudo certo, apague a cópia guardada:

   ```bash
   ssh -J root@<proxmox_host> root@10.50.0.207 'ls -d /opt/tuwunel/data.antes-restore-*'
   ```

   ```bash
   ssh -J root@<proxmox_host> root@10.50.0.207 'rm -rf /opt/tuwunel/data.antes-restore-<data>'
   ```
