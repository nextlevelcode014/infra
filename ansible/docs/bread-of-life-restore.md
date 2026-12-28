# Restore do Bread of Life

Substitui o `data/` do servidor (o `sync.db` e os arquivos do WAL) pelo
archive `bread-of-life-*` mais recente feito pelo LXC de produção
(`bread_of_life_restore_source_host: bread-of-life`). O
`bread-of-life.yml` nunca restaura.

O servidor fica fora do momento em que o restore o para até a saúde voltar,
alguns segundos. Os clientes guardam as edições e reenviam depois.

## O que volta e o que não volta

- **Volta:** as contas e tudo o que os clientes sincronizaram até o
  archive. A conta guarda a versão dos tokens, então os aparelhos seguem
  logados se o `TOKEN_SECRET` for o mesmo. O que mudou depois do archive só
  volta se um aparelho ainda tiver a edição e sincronizar de novo.
- **O `TOKEN_SECRET` não está no archive.** Ele vem do SOPS
  (`vault_bread_of_life_token_secret`), que o `bread-of-life.yml` grava em
  `sync.env`. Com o mesmo segredo, os tokens dos aparelhos continuam
  válidos; com outro, todos precisam entrar de novo. Numa reconstrução sem
  nenhuma máquina de operação, o SOPS abre com a chave age de backup
  ([`docs/fora-da-infra.md`](../../docs/fora-da-infra.md)).
- **Com criptografia de ponta a ponta ativa**, o servidor guarda os dados
  pessoais cifrados pelos aparelhos. O restore devolve o conteúdo cifrado, e
  um aparelho novo precisa da frase de recuperação da conta para lê-lo. A
  chave não está no servidor nem no Borg: sem a frase, o backup não serve
  para esses dados. Guarde-a fora da infra.
- **Fica só no aparelho:** as configurações que o servidor recusa por serem
  de um aparelho só (o caminho da biblioteca Missler) e o que nunca
  sincronizou.

## Antes de executar

1. **O Bread of Life instalado** no alvo, com `playbooks/bread-of-life.yml`.
   O restore confere o `compose.yml` e o `conferir-sqlite.sh` e para se
   faltar um deles: o compose e o `TOKEN_SECRET` vêm desse playbook.
2. **O archive é sempre o mais recente** do LXC de produção: o
   `borg_restore` não escolhe outro. Para conferir a data antes, no LXC:

   ```bash
   sudo borgmatic -c /etc/borgmatic/bread-of-life.yaml repo-list
   ```

   O playbook mostra o nome usado na task *Mostrar o archive escolhido*;
   depois do restore, `grep 'Archive restaurado' ~/.local/share/sbx-agente/bol-restore-*.log`.
3. **Fora das 02:45.** O backup da noite para e sobe o servidor; não rode
   o restore no mesmo horário.

## Executar

Em `ansible/`:

```bash
log=~/.local/share/sbx-agente/bol-restore-$(date +%H%M).log
ansible-playbook playbooks/bread-of-life-restore.yml \
  -e bread_of_life_restore_confirmation=RESTORE_BREAD_OF_LIFE \
  > "$log" 2>&1; tail -5 "$log"
```

O playbook extrai o archive numa área temporária, confere a integridade do
`sync.db` extraído (`PRAGMA integrity_check`, com o node da imagem do
servidor) e só então para o servidor, guarda o `data/` atual ao lado
(`data.antes-restore-<data>`), põe o do archive, sobe e espera o
healthcheck. Uma cópia com erro para o restore antes de mexer nos dados
atuais. Depois de conferir, apague a cópia guardada, no LXC:

```bash
ls -d /opt/bread-of-life/data.antes-restore-*
rm -rf /opt/bread-of-life/data.antes-restore-<data>
```

## Conferir

1. A saúde, de um aparelho autorizado:

   ```bash
   curl -s https://bread-of-life.lab.nextlevelcode.pro/health
   ```

   Deve responder `{"ok":true,...}`.
2. Num cliente, **Settings → Sync**: a conta entra e os dados aparecem.
   Uma edição nova chega ao outro aparelho.
3. O monitor *Bread of Life* do Uptime Kuma verde.

## Ensaio

Prova que o archive restaura, sem tocar na instância de produção: um
segundo servidor, no mesmo LXC, só no `127.0.0.1`, com o `data/` vindo do
archive e o mesmo `TOKEN_SECRET`. Use uma conta de teste, criada antes do
backup, e não dados pessoais. Fora das 02:45. No LXC, como root:

```bash
ensaio=/var/tmp/bol-ensaio
# 1. Extrair o archive mais recente numa pasta vazia.
rm -rf "$ensaio" && install -d -m 0700 "$ensaio"
borgmatic -c /etc/borgmatic/bread-of-life.yaml extract --archive latest --destination "$ensaio"
dados="$ensaio/opt/bread-of-life/data"
# 2. Conferir a integridade, como o restore faz.
/opt/bread-of-life/conferir-sqlite.sh "$dados"
# 3. Subir o servidor isolado, com a imagem, o server.mjs e as opções da
#    produção (o compose diz qual server-<commit>.mjs está em uso).
compose="docker compose -f /opt/bread-of-life/compose.yml"
servidor=$($compose config | grep -o '/opt/bread-of-life/server-[0-9a-f]*\.mjs' | head -n1)
docker run -d --name bol-ensaio --user 1000:1000 --read-only --init \
  --cap-drop ALL --security-opt no-new-privileges \
  -p 127.0.0.1:4001:4000 --env-file /opt/bread-of-life/sync.env \
  -e NODE_ENV=production -e PORT=4000 -e DB_PATH=/app/data/sync.db \
  -v "$servidor:/app/server.mjs:ro" \
  -v "$dados:/app/data" \
  "$($compose config --images)" \
  node /app/server.mjs
curl -s http://127.0.0.1:4001/health
```

O `/health` deve responder `{"ok":true,...}`. Depois, com a conta de
teste, um login em `http://127.0.0.1:4001/auth/login` deve devolver um
token, e um `POST /pull` com ele deve trazer os registros de teste. Ponha
o JSON com a senha num arquivo dentro de `$ensaio` (`curl -d
@"$ensaio/login.json"`), não na linha de comando: ela iria para o histórico
do shell, e dentro de `$ensaio` a limpeza a apaga.

Para comprovar que um cliente sincroniza com os dados restaurados, faça o
restore de verdade (acima) e confira com dois aparelhos.

Registre no PR ou na issue, sem credencial nem dado pessoal: o commit do
servidor (o `server-<commit>.mjs` em `$servidor`; o `/health` diz `0.5.0`
em qualquer versão), o nome do archive, o resultado da integridade, o
tempo entre o extract e o `/health` e o que não foi comprovado. Limpe
depois:

```bash
docker rm -f bol-ensaio && rm -rf /var/tmp/bol-ensaio
```
