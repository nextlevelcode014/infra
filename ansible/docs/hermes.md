# Hermes no LXC do Proxmox

`playbooks/hermes.yml` sobe o [Hermes Agent](https://github.com/NousResearch/hermes-agent)
no LXC `hermes` (VMID 206, `10.50.0.206`).

| O quê | Onde |
|---|---|
| Interface | `https://hermes.lab.nextlevelcode.pro` (Caddy → `hermes-lxc:8080`), com a senha do Hermes |
| Dados | `/opt/hermes/data`: configuração, chave do modelo, memória, skills e conversas |

```text
navegador → Caddy do Proxmox → entrada → hermes → saida → internet
                                                    ✗ LAN e tailnet
```

O Hermes não tem rede com saída (ADR 0075). O Ansible cuida do container, da
rede, do endereço do Webapp e do backup. O modelo, a chave e a senha são
escolhidos à mão e ficam nos dados.

## Instalação

Os comandos rodam da raiz do repo, no host. Os logs vão para a caixa de troca
do agente (`~/.local/share/sbx-agente`), com a hora no nome.

1. **Criar o LXC.** Se ele já existiu e sumiu do Proxmox e do state, tire antes o
   bloco do 206 do `terraform/imports.tf` (importar o que não existe falha o
   plano) e devolva-o no passo 9:

   ```bash
   log=~/.local/share/sbx-agente/hermes-plan-$(date +%H%M).log; (cd terraform && tofu plan -no-color -out=/tmp/hermes.plan) > "$log" 2>&1; grep -E '^Plan:|will be|must be' "$log"
   ```

   Confira: `2 to add, 0 to change, 0 to destroy`, só o `module.hermes` e o
   `ansible_host.hermes`. Depois:

   ```bash
   (cd terraform && tofu apply /tmp/hermes.plan && rm /tmp/hermes.plan)
   ```

   O `hermes.plan` fica no `/tmp` de propósito: ele guarda dados do ambiente e
   não vai para a caixa de troca.

2. **Configurar a base.** Confira antes, em
   [Settings → Keys](https://login.tailscale.com/admin/settings/keys), que a auth
   key `vault_tailscale_authkey` ainda vale. Vencida, o playbook para com
   `invalid key`: gere outra (`vars/segredos.example.yml` diz as opções), troque-a
   no SOPS e repita. É manual porque a chave nasce no console. Se o Tailscale SSH pedir, reautentique antes com
   `ssh root@<proxmox_host> true`:

   ```bash
   log=~/.local/share/sbx-agente/hermes-lxc-$(date +%H%M).log; (cd ansible && ansible-playbook playbooks/lxc.yml --limit proxmox,hermes -e '{"lxc_flags_alvos":["hermes"]}') > "$log" 2>&1; tail -5 "$log"
   ```

   Confira: `failed=0`, e **Machines** mostra `hermes-lxc`.
3. **Conferir a tag.** Em **Machines**, o `hermes-lxc` mostra só
   `tag:proxmox-lxc`, que vem da auth key. Se faltar, ponha em **Edit ACL
   tags**. É manual porque usa a sua sessão de administrador. A ACL já libera
   a 8080 do Caddy para essa tag.
4. **Subir o Hermes, a rota e o painel do Caddy:**

   ```bash
   log=~/.local/share/sbx-agente/hermes-$(date +%H%M).log; (cd ansible && ansible-playbook playbooks/hermes.yml) > "$log" 2>&1; tail -5 "$log"
   ```

   ```bash
   log=~/.local/share/sbx-agente/hermes-caddy-$(date +%H%M).log; (cd ansible && ansible-playbook playbooks/caddy.yml --limit caddy) > "$log" 2>&1; tail -5 "$log"
   ```

   ```bash
   log=~/.local/share/sbx-agente/hermes-obs-$(date +%H%M).log; (cd ansible && ansible-playbook playbooks/observabilidade.yml) > "$log" 2>&1; tail -5 "$log"
   ```

   Confira: `failed=0` nos três. O primeiro só termina se a conferência da
   saída passar.
5. **Escolher o modelo.** É manual porque o assistente é interativo e recebe a
   chave do provedor:

   ```bash
   ssh -t -J root@<proxmox_host> root@10.50.0.206 'docker compose -f /opt/hermes/compose.yml exec hermes hermes setup'
   ```

   O modelo precisa de pelo menos 64 mil tokens de contexto.
6. **Definir a senha da interface.** É manual para a senha não passar pelo
   Ansible; o Hermes guarda só o hash. Sem senha, ele não abre a interface:

   ```bash
   ssh -t -J root@<proxmox_host> root@10.50.0.206 'cd /opt/hermes && docker compose exec hermes hermes webapp password --username admin && docker compose restart hermes'
   ```

   Confira: `https://hermes.lab.nextlevelcode.pro` pede a senha, aceita-a, e
   uma mensagem recebe resposta.
7. **Criar os monitores.** Só agora, porque antes da senha a interface não
   responde e o monitor nasceria em falha:

   ```bash
   log=~/.local/share/sbx-agente/hermes-kuma-$(date +%H%M).log; (cd ansible && ansible-playbook playbooks/uptime-kuma.yml --limit vps) > "$log" 2>&1; tail -5 "$log"
   ```

   Confira: `failed=0`, e o monitor *Hermes* verde.
8. **Fazer o primeiro backup:**

   ```bash
   log=~/.local/share/sbx-agente/hermes-borg-$(date +%H%M).log; ssh -J root@<proxmox_host> root@10.50.0.206 'borgmatic -c /etc/borgmatic/hermes.yaml --verbosity 1 --stats' 2>&1 | sed 's#/api/push/[^? ]*#/api/push/***#' > "$log"; tail -5 "$log"
   ```

   O `sed` tira do log o token do monitor. Confira: sem `ERROR`, e o monitor
   *Backup Hermes* verde.
9. **Trazer o LXC para o `imports.tf`,** num PR (`../../terraform/AGENTS.md`,
   "Como adicionar um container").

## Tarefas no Forgejo

O Hermes anota e atualiza issues no repo privado `tarefas`. O token dele não
escreve código nem alcança outro repo privado, mas ainda comenta nos públicos
(ADR 0080).
Entregar o token ao Hermes ainda não está neste guia: até lá, ele fica no
Bitwarden.

1. **Criar a conta,** se ainda não existir. É manual porque envolve a senha
   inicial:

   ```bash
   ssh -t root@10.50.0.201 docker exec -it forgejo forgejo admin user create --username hermes --email <email> --random-password
   ```

   Confira: o login funciona e a conta não é administradora. Guarde a senha no
   Bitwarden, não no Hermes.
2. **Criar o repo `tarefas`,** como `nextlevelcode`, privado e com
   **Initialize repository** marcado. O role não cria repo (ADR 0025).
3. **Aplicar as permissões,** com a `main` atualizada. Sem a conta do passo 1,
   já a simulação falha ao consultar o colaborador, e o `no_log` esconde o
   motivo. Simule:

   ```bash
   log=~/.local/share/sbx-agente/tarefas-check-$(date +%H%M).log; (cd ansible && ansible-playbook -i localhost, playbooks/forgejo-repositorios.yml --check --diff -e '{"forgejo_repositorios_alvos":["nextlevelcode/tarefas"]}') > "$log" 2>&1; tail -5 "$log"
   ```

   Confira: `failed=0`, e no log só o `nextlevelcode/tarefas`. Aplique:

   ```bash
   log=~/.local/share/sbx-agente/tarefas-$(date +%H%M).log; (cd ansible && ansible-playbook -i localhost, playbooks/forgejo-repositorios.yml -e forgejo_repositorios_aplicar=true -e '{"forgejo_repositorios_alvos":["nextlevelcode/tarefas"]}') > "$log" 2>&1; tail -5 "$log"
   ```

   Confira: `failed=0`, e `changed=0` ao repetir. Depois, a conferência do
   [`forgejo.md`](forgejo.md), "Conferir um repo sem CI".
4. **Gerar o token.** É manual porque só se gera no navegador. Logado como
   `hermes`, em **Settings → Applications → Generate new token**:

   - acesso a repositórios: **Specific repositories**, só o
     `nextlevelcode/tarefas`;
   - permissões: `write:issue` e `read:repository`, nenhuma outra.

   Confira, na lista de tokens, o repo e as duas permissões. Guarde-o no
   Bitwarden.
5. **Conferir o alcance do token.** O comando pede o token sem mostrá-lo:

   ```bash
   bash -c '
   read -rsp "Token do hermes: " token; echo
   api() {
     printf "Authorization: token %s" "$token" |
       curl -s -o /dev/null -w "$1 $2: %{http_code}\n" -X "$1" -H @- \
         -H "Content-Type: application/json" ${3:+-d "$3"} \
         "https://forge.nextlevelcode.pro/api/v1/repos/nextlevelcode/$2"
   }
   api GET infra/issues/10
   api POST tarefas/issues "{\"title\":\"Teste do token do hermes\"}"
   api POST tarefas/branches "{}"
   api GET ops
   '
   ```

   Confira, na ordem: `200`, `201`, `403` e `404`. O terceiro pede uma branch
   sem nome de propósito: um token que escreve código recebe `422`, sem criar
   nada. Com `422`, ou `200` no `ops`, revogue o token e refaça o passo 4; com
   outro código, não o entregue ao Hermes antes de entender o motivo. No fim,
   feche a issue de teste.

## Backup

Prefixo `hermes-*` no borgmatic do LXC, às 03:15 ([`backup.md`](backup.md)). O
Hermes para durante a cópia, para o SQLite ficar consistente. Ficam de fora os
logs e o que ele baixa de novo sozinho. O archive leva a chave do modelo. Restore:
[`hermes-restore.md`](hermes-restore.md).

## Operação

**Um site ou programa não abre de dentro do Hermes.** Veja o que o proxy
recusou, no LXC:

```bash
docker compose -f /opt/hermes/compose.yml logs --since 10m saida | grep -i '"allow":false'
```

Recusa de IP interno é o esperado. Sem linha nenhuma, o programa não usa o
proxy.

**Fuso.** Vem da variável `timezone` do Ansible. Não o defina no Hermes: o do
`config.yaml` venceria. Depois de mudar, veja a hora e os agendamentos:

```bash
ssh -J root@<proxmox_host> root@10.50.0.206 'cd /opt/hermes && docker compose exec -T hermes date && docker compose exec -T hermes hermes cron list'
```

Confira: a hora é a local. O Hermes acerta sozinho os agendamentos repetidos. O
de data única guarda o horário antigo: apague-o e crie de novo.

**Atualizar.** Leia as notas da versão e pegue o digest, na sua máquina:

```bash
docker buildx imagetools inspect nousresearch/hermes-agent:v<versão> | grep Digest
```

Troque tag e digest em `inventory/group_vars/all/vars.yml`, faça um backup à mão
(passo 8), anote o nome do archive e reaplique o playbook.

**Voltar de versão.** A versão nova pode ter migrado o banco, então a antiga
precisa dos dados de antes, nesta ordem:

1. Reverta o commit e aplique `playbooks/hermes.yml`. Ele pode falhar se a
   versão antiga não abrir o banco novo, mas o compose já fica certo.
2. Restaure o archive anotado ([`hermes-restore.md`](hermes-restore.md),
   "Executar").
3. Reaplique `playbooks/hermes.yml`. Confira: `failed=0`.
