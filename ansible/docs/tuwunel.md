# Matrix (Tuwunel) na VPS

`playbooks/tuwunel.yml` sobe o [Tuwunel](https://github.com/matrix-construct/tuwunel),
o servidor Matrix de `nextlevelcode.pro`. As escolhas estão no
[ADR 0078](../../docs/decisoes/0078-servidor-matrix-proprio-com-tuwunel.md).

| O quê | Onde |
|---|---|
| IDs | `@usuario:nextlevelcode.pro` |
| API | `https://matrix.nextlevelcode.pro` (Caddy da VPS → `127.0.0.1:8008`), sem Anubis |
| Descoberta | `https://nextlevelcode.pro/.well-known/matrix/client`, servida pelo Caddy |
| Dados | `/opt/tuwunel/data`: o banco (RocksDB) e a mídia |

```text
aplicativo ──1. "onde fica nextlevelcode.pro?"──► site (.well-known)
     └───────2. matrix.nextlevelcode.pro ──► Caddy ──► Tuwunel
```

Cadastro fechado e federação desligada: só existem as contas criadas por
comando, e elas só conversam entre si. O playbook confere as duas coisas no
servidor que está no ar.

## Instalação

Os comandos rodam da raiz do repo, no host. Não há DNS a criar: o curinga
`*.nextlevelcode.pro` já aponta para a VPS.

1. **Subir o servidor:**

   ```bash
   log=~/.local/share/sbx-agente/tuwunel-$(date +%H%M).log; (cd ansible && ansible-playbook playbooks/tuwunel.yml) > "$log" 2>&1; tail -5 "$log"
   ```

   Confira: `failed=0`.
2. **Abrir a rota no Caddy.** O conteúdo do Caddyfile não aparece no
   diff; confira no primeiro comando `failed=0` e só ele como mudança:

   ```bash
   log=~/.local/share/sbx-agente/tuwunel-caddy-check-$(date +%H%M).log; (cd ansible && ansible-playbook playbooks/caddy-vps.yml --check --diff) > "$log" 2>&1; tail -5 "$log"
   ```

   ```bash
   log=~/.local/share/sbx-agente/tuwunel-caddy-$(date +%H%M).log; (cd ansible && ansible-playbook playbooks/caddy-vps.yml) > "$log" 2>&1; tail -5 "$log"
   ```

   Confira: o primeiro mostra `{"m.homeserver"…` e o segundo começa com
   `{"versions"`:

   ```bash
   curl -s https://nextlevelcode.pro/.well-known/matrix/client; echo; curl -s https://matrix.nextlevelcode.pro/_matrix/client/versions | head -c 80; echo
   ```

3. **Criar a sua conta,** com a seção abaixo. A primeira vira administradora,
   então comece pela sua.
4. **Entrar pelo celular,** no Element X: escolha outro servidor, digite
   `nextlevelcode.pro` e entre com o usuário e a senha gerada. Depois troque a
   senha e guarde a chave de recuperação no cofre. Sem a chave, um aparelho
   novo não lê as conversas cifradas antigas. É manual porque a cifra nasce no
   aparelho.
5. **Criar os monitores:**

   ```bash
   log=~/.local/share/sbx-agente/tuwunel-kuma-$(date +%H%M).log; (cd ansible && ansible-playbook playbooks/uptime-kuma.yml) > "$log" 2>&1; tail -5 "$log"
   ```

   Confira: `failed=0`, e o monitor *Matrix* verde.
6. **Fazer o primeiro backup:**

   ```bash
   log=~/.local/share/sbx-agente/tuwunel-borg-$(date +%H%M).log; ssh hetzner@hetzner 'sudo borgmatic -c /etc/borgmatic/tuwunel.yaml --verbosity 1 --stats' 2>&1 | sed 's#/api/push/[^? ]*#/api/push/***#' > "$log"; tail -5 "$log"
   ```

   O `sed` tira do log o token do monitor. Confira: sem `ERROR`, e o monitor
   *Backup Matrix* verde. O restore procura archives feitos por `hetzner`:
   confira que `ssh hetzner@hetzner hostname` mostra esse nome.

## Criar conta

É manual para a senha não passar pelo Ansible. O Tuwunel precisa parar por
alguns segundos, porque só um processo abre o banco por vez. Troque `<usuario>`
(minúsculas, sem o `@`). A senha aparece na tela: **não grave esta saída num
log**.

```bash
ssh hetzner@hetzner 'c="sudo docker compose -f /opt/tuwunel/compose.yml"; $c stop; $c run --rm -T tuwunel --maintenance --execute "users create-user <usuario>" --execute "server shutdown" 2>&1 | grep -iE "password|error"; $c start'
```

Confira: `Created user with user_id: @<usuario>:nextlevelcode.pro and password: …`.
Troque a senha no aplicativo depois de entrar.

A conta administradora também faz isso sem parar nada, na sala *Admin* que
aparece para ela: `!admin users create-user <usuario>`. A senha fica escrita
nessa sala, que não é cifrada.

**Senha perdida:** o mesmo comando, com `users reset-password <usuario>`. Ele
encerra as sessões da conta.

## Backup

Prefixo `tuwunel-*` no borgmatic da VPS, às 03:00 ([`backup.md`](backup.md)),
monitor *Backup Matrix*. O Tuwunel para durante a cópia, para o banco e a mídia
saírem do mesmo instante. O archive leva as contas e as salas. Mensagem de sala
cifrada continua cifrada nele; toda sala nova nasce cifrada, menos a *Admin*
(ADR 0081). Restore: [`tuwunel-restore.md`](tuwunel-restore.md).

## Operação

**Mudar a configuração.** Edite `roles/tuwunel/templates/tuwunel.toml.j2` e
reaplique: o container é recriado quando o arquivo muda. Opção com nome errado
impede a subida, e o motivo está em `sudo docker logs tuwunel`.

**Atualizar.** Leia as [notas da versão](https://github.com/matrix-construct/tuwunel/releases),
faça um backup (passo 6) e pegue o digest:

```bash
docker buildx imagetools inspect ghcr.io/matrix-construct/tuwunel:v<versão> | grep -m1 Digest
```

Troque `tuwunel_image` em `inventory/group_vars/all/vars.yml` e repita o passo
1. O banco migra ao subir. Para voltar à versão anterior:

1. Desfaça a troca do `tuwunel_image` e repita o passo 1. A conferência pode
   falhar aqui, com a versão antiga sobre o banco já migrado: siga mesmo assim.
2. Restaure o archive de antes da atualização, pelo nome
   ([`tuwunel-restore.md`](tuwunel-restore.md)).

**Ligar a federação** é decisão nova (ADR 0078), não só trocar o `enable`.

## Limitações

- **Os avisos do Uptime Kuma e do investigador ficam no matrix.org** (ADR 0046
  e 0047): um servidor na VPS cairia junto com quem avisa.
- **Sem chamada de voz e vídeo:** pedem um servidor de mídia à parte.
- **A notificação do celular passa por fora:** o servidor avisa o serviço de
  push do aplicativo, que fica sabendo que chegou algo, não o texto da sala
  cifrada.
- **Outra conta deste domínio num servidor novo não recupera esta:** trocar o
  `tuwunel_server_name` é começar do zero.
