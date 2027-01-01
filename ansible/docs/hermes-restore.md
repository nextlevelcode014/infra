# Restore do Hermes

Substitui `/opt/hermes/data` por um archive `hermes-*` do LXC `hermes`, o mais
recente se você não disser outro. Voltam a configuração, a chave do modelo, a
senha da interface, a memória, as skills dele, as conversas, os tokens do Matrix
e do Forgejo e as chaves da cifra. O `hermes.yml` nunca restaura.

## Antes de executar

1. **O Hermes instalado,** com `playbooks/hermes.yml`. Num LXC novo, siga o
   [`hermes.md`](hermes.md) até o passo 4 e pule o 5 e o 6: vêm do backup.
   Pule também "Conversar pelo Matrix", a entrega do token das tarefas e o
   Skynet.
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
4. No Matrix, uma mensagem recebe resposta, e "liste as tarefas" funciona. Um
   archive anterior à troca de um token traz o antigo, já revogado: refaça a
   troca ([`hermes.md`](hermes.md), "Operação"). Um anterior ao Matrix pede a
   mesma troca, os usuários permitidos (passo 4) e o token das tarefas.
   O Skynet também responde na sala dele. Um archive anterior a ele pede os passos 2,
   3, 4 e 6 da seção dele, com a chave de recuperação entregue antes ("Operação"). Um
   anterior à leitura de fotos pede os passos 2 e 4. Mande também uma foto e pergunte
   um detalhe pequeno dela.
5. Com tudo certo, apague a cópia guardada, no LXC:

   ```bash
   ls -d /opt/hermes/data.antes-restore-*
   ```

   ```bash
   rm -rf /opt/hermes/data.antes-restore-<data>
   ```
