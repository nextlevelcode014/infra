# Restore do Hermes

Substitui `/opt/hermes/data` por um archive `hermes-*` do LXC `hermes`, o mais
recente se você não disser outro. Voltam a configuração, a chave do modelo, a senha da interface, a
memória, as skills e as conversas. O `hermes.yml` nunca restaura.

## Antes de executar

1. **O Hermes instalado,** com `playbooks/hermes.yml`. Num LXC novo, siga o
   [`hermes.md`](hermes.md) até o passo 4 e pule o 5 e o 6: vêm do backup.
   Restaure no mesmo dia. Às 03:15 o LXC novo arquiva os dados vazios dele, e
   esse passa a ser o mais recente.
2. **O archive certo.** Veja os nomes, no LXC:

   ```bash
   borgmatic -c /etc/borgmatic/hermes.yaml repo-list
   ```

3. **Fora das 03:15,** quando o backup para o Hermes.

## Executar

Da raiz do repo, no host. O log vai para a caixa de troca do agente:

```bash
log=~/.local/share/sbx-agente/hermes-restore-$(date +%H%M).log; (cd ansible && ansible-playbook playbooks/hermes-restore.yml -e hermes_restore_confirmation=RESTORE_HERMES) > "$log" 2>&1; tail -5 "$log"
```

Para usar outro archive, acrescente `-e borg_restore_archive=<nome>` ao
`ansible-playbook`, com o nome
exato do `repo-list`.

O playbook confere o `state.db` extraído antes de parar o Hermes e guarda os
dados atuais em `data.antes-restore-<data>`.

## Conferir

1. `grep -E 'Archive restaurado|state.db \(' ~/.local/share/sbx-agente/hermes-restore-*.log`
   mostra o archive usado e `ok`. `sem state.db` é um backup sem conversa nenhuma.
2. `https://hermes.lab.nextlevelcode.pro` aceita a senha, e as conversas
   antigas aparecem.
3. Reaplique `playbooks/hermes.yml`: ele confere de novo a saída e o endereço
   do Webapp.
4. Com tudo certo, apague a cópia guardada, no LXC:

   ```bash
   ls -d /opt/hermes/data.antes-restore-*
   ```

   ```bash
   rm -rf /opt/hermes/data.antes-restore-<data>
   ```
