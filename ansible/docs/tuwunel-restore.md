# Restore do Matrix (Tuwunel)

Substitui `/opt/tuwunel/data` por um archive `tuwunel-*` da VPS, o mais recente
se você não disser outro. Voltam as contas, as salas, as mensagens e a mídia. O
`tuwunel.yml` nunca restaura.

## Antes de executar

1. **O Tuwunel instalado,** com `playbooks/tuwunel.yml`, na mesma versão do
   backup. Numa VPS nova, não crie conta: elas vêm do backup. Restaure no mesmo
   dia, porque às 03:00 os dados vazios viram o archive mais recente.
2. **O archive certo.** Veja os nomes:

   ```bash
   ssh hetzner@hetzner 'sudo borgmatic -c /etc/borgmatic/tuwunel.yaml repo-list'
   ```

3. **Fora das 03:00,** quando o backup para o Tuwunel.

## Executar

Da raiz do repo, no host:

```bash
log=~/.local/share/sbx-agente/tuwunel-restore-$(date +%H%M).log; (cd ansible && ansible-playbook playbooks/tuwunel-restore.yml -e tuwunel_restore_confirmation=RESTORE_TUWUNEL) > "$log" 2>&1; tail -5 "$log"
```

Para usar outro archive, acrescente `-e borg_restore_archive=<nome>` ao
`ansible-playbook`, com o nome exato do `repo-list`.

O playbook lê o banco extraído inteiro antes de parar o servidor, e desiste se
achar corrupção. Os dados atuais ficam em `data.antes-restore-<data>`.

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
   ssh hetzner@hetzner 'sudo sh -c "ls -d /opt/tuwunel/data.antes-restore-*"'
   ```

   ```bash
   ssh hetzner@hetzner 'sudo rm -rf /opt/tuwunel/data.antes-restore-<data>'
   ```
