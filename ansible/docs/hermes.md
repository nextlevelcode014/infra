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

Em `ansible/`, exceto onde indicado.

1. **Criar o LXC.** Em `terraform/`:

   ```bash
   tofu plan -out=/tmp/hermes.plan > /tmp/hermes-plan.log 2>&1; grep -E '^Plan:|will be|must be' /tmp/hermes-plan.log
   ```

   Confira: `2 to add, 0 to change, 0 to destroy`, só o `module.hermes` e o
   `ansible_host.hermes`. Depois:

   ```bash
   tofu apply /tmp/hermes.plan && rm /tmp/hermes.plan
   ```

2. **Configurar a base.** Se o Tailscale SSH pedir, reautentique antes com
   `ssh root@<proxmox_host> true`:

   ```bash
   ansible-playbook playbooks/lxc.yml --limit proxmox,hermes -e '{"lxc_flags_alvos":["hermes"]}' > /tmp/hermes-lxc.log 2>&1; tail -5 /tmp/hermes-lxc.log
   ```

   Confira: `failed=0`, e **Machines** mostra `hermes-lxc`.
3. **Dar a tag.** No console, **Machines → hermes-lxc → Edit ACL tags**, só
   `tag:proxmox-lxc`. É manual porque usa a sua sessão de administrador. A
   ACL já libera a 8080 do Caddy para essa tag.
4. **Subir o Hermes, a rota e o painel do Caddy:**

   ```bash
   ansible-playbook playbooks/hermes.yml > /tmp/hermes.log 2>&1; tail -5 /tmp/hermes.log
   ```

   ```bash
   ansible-playbook playbooks/caddy.yml --limit caddy > /tmp/hermes-caddy.log 2>&1; tail -5 /tmp/hermes-caddy.log
   ```

   ```bash
   ansible-playbook playbooks/observabilidade.yml > /tmp/hermes-obs.log 2>&1; tail -5 /tmp/hermes-obs.log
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
   ansible-playbook playbooks/uptime-kuma.yml --limit vps > /tmp/hermes-kuma.log 2>&1; tail -5 /tmp/hermes-kuma.log
   ```

   Confira: `failed=0`, e o monitor *Hermes* verde.
8. **Fazer o primeiro backup,** no LXC:

   ```bash
   borgmatic -c /etc/borgmatic/hermes.yaml --verbosity 1 --stats > /tmp/hermes-borg.log 2>&1; tail -5 /tmp/hermes-borg.log
   ```

   Confira: sem `ERROR`, e o monitor *Backup Hermes* verde.
9. **Trazer o LXC para o `imports.tf`,** num PR (`../../terraform/AGENTS.md`,
   "Como adicionar um container").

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
