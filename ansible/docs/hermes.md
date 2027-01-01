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

## Provider OpenCode Free (ACP)

Alternativa ao modelo pago: o plugin usa o OpenCode CLI para o modelo, e o
Hermes mantém as ferramentas e as aprovações. O CLI não vem na imagem do
Hermes: o role o instala em `/opt/hermes/data/installs/opencode/<versão>`
(visto de dentro do container como `/opt/data/installs/opencode/<versão>`),
fora do backup, e o compose aponta `HERMES_OPENCODE_ACP_COMMAND` para o link
`/opt/data/installs/opencode/atual`. O plugin exige Hermes 0.22.2 ou mais
recente, OpenCode v2 com `opencode acp` e `plugins.isolation: in_process`, que
é o padrão do Hermes.

1. **Instalar o plugin.** É manual porque é do Hermes, como o modelo e a
   chave:

   ```bash
   ssh -t -J root@<proxmox_host> root@10.50.0.206 'docker compose -f /opt/hermes/compose.yml exec hermes hermes plugins install cryptobredda/hermes-opencode-free-acp --enable'
   ```

2. **Escolher o provider.** É manual porque o seletor é interativo:

   ```bash
   ssh -t -J root@<proxmox_host> root@10.50.0.206 'docker compose -f /opt/hermes/compose.yml exec hermes hermes model'
   ```

   Escolha **OpenCode Free (ACP)** (ou o equivalente no seletor do Desktop).
   Para testar sem mudar o padrão:

   ```bash
   ssh -J root@<proxmox_host> root@10.50.0.206 'cd /opt/hermes && docker compose exec -T hermes hermes chat --provider opencode-free-acp --model opencode/deepseek-v4.1-flash-free -q "responda ok"'
   ```

   Confira: a resposta chega, sem o aviso de que falta o `opencode`. Os
   modelos gratuitos seguem os termos do provedor; não os use para dados
   confidenciais.

## Tarefas no Forgejo

O Hermes anota e atualiza issues no repo privado `tarefas`. O token dele não
escreve código nem alcança outro repo privado, mas ainda comenta nos públicos
(ADR 0080).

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
6. **Entregar o token ao Hermes,** depois de ligar o Matrix (abaixo), que instala
   a skill. O comando pede o token sem mostrá-lo:

   ```bash
   bash -c '
   read -rsp "Token do hermes no Forgejo: " token; echo
   printf "%s\n" "$token" | ssh -J root@<proxmox_host> root@10.50.0.206 "
     read -r t; cd /opt/hermes
     docker compose exec -T hermes hermes config set TAREFAS_TOKEN \"\$t\"
     docker compose restart hermes"
   '
   ```

   Confira: peça a ele "anote uma tarefa de teste" e veja a issue, com o autor
   `hermes`, no `tarefas`. Depois peça para fechá-la.

## Conversar pelo Matrix

O Hermes usa uma conta própria no Tuwunel ([`tuwunel.md`](tuwunel.md)). As travas
e a skill das tarefas vêm do repo, só para leitura (ADR 0081).

1. **Aplicar,** com a `main` atualizada. O primeiro faz toda sala nova nascer
   cifrada:

   ```bash
   log=~/.local/share/sbx-agente/tuwunel-$(date +%H%M).log; (cd ansible && ansible-playbook playbooks/tuwunel.yml) > "$log" 2>&1; tail -5 "$log"
   ```

   ```bash
   log=~/.local/share/sbx-agente/hermes-$(date +%H%M).log; (cd ansible && ansible-playbook playbooks/hermes.yml) > "$log" 2>&1; tail -5 "$log"
   ```

   Confira: `failed=0` nos dois, e que a trava chegou:

   ```bash
   ssh -J root@<proxmox_host> root@10.50.0.206 'cd /opt/hermes && docker compose exec -T hermes grep E2EE /etc/hermes/.env'
   ```

   Deve mostrar `MATRIX_E2EE_MODE=required`. Sem ela, o Hermes conecta, mas
   descarta calado toda mensagem cifrada.
2. **Criar a conta `hermes` no Matrix:** [`tuwunel.md`](tuwunel.md), "Criar conta".
   Use o comando, não a sala *Admin*, que guardaria a senha sem cifra. Guarde a
   senha no Bitwarden, não no Hermes.

   **A conta já tem chave de recuperação,** por exemplo porque você entrou nela
   pelo navegador? O Hermes não cria outra. Entregue-a antes do passo 3, com o
   comando do item 2 de "Trocar o token do Matrix" ("Operação"), e pule o passo 5.
   Ele só aceita a chave, o código longo em grupos de 4 caracteres, não uma frase
   escolhida por você. Se só tiver a frase, gere uma chave nova no Element.
3. **Entregar o acesso ao Hermes.** O comando pede essa senha sem mostrá-la,
   entra na conta e guarda só o token de acesso no Hermes:

   ```bash
   bash -c '
   read -rsp "Senha do @hermes no Matrix: " senha; echo
   token=$(printf "%s" "$senha" |
     jq -Rs "{type: \"m.login.password\", identifier: {type: \"m.id.user\", user: \"hermes\"}, password: ., initial_device_display_name: \"Hermes\"}" |
     curl -s -H "Content-Type: application/json" -d @- https://matrix.nextlevelcode.pro/_matrix/client/v3/login |
     jq -r ".access_token // empty")
   [ -n "$token" ] || { echo "Login recusado."; exit 1; }
   printf "%s\n" "$token" | ssh -J root@<proxmox_host> root@10.50.0.206 "
     read -r t; cd /opt/hermes
     definir() { docker compose exec -T hermes hermes config set \"\$1\" \"\$2\" < /dev/null; }
     definir MATRIX_HOMESERVER https://matrix.nextlevelcode.pro
     definir MATRIX_USER_ID @hermes:nextlevelcode.pro
     definir MATRIX_RECOVERY_KEY_OUTPUT_FILE /opt/data/recuperacao-matrix.txt
     definir MATRIX_ACCESS_TOKEN \"\$t\""
   '
   ```

   Confira: quatro linhas `✓ Set`. O token vale para um aparelho só: não repita o
   comando sem motivo, porque um aparelho novo não lê as conversas antigas. Se
   repetir, remova depois o aparelho antigo, no Element da conta `hermes`: o token
   dele continua valendo.
4. **Dizer quem pode falar com ele.** Na interface, em **Channels → Matrix**,
   preencha os usuários permitidos com o seu ID, `@<usuario>:nextlevelcode.pro`, e
   salve. É manual porque a lista é do Hermes; vazia, ele recusa todos. Depois:

   ```bash
   ssh -J root@<proxmox_host> root@10.50.0.206 'cd /opt/hermes && docker compose restart hermes && sleep 30 && docker compose logs --since 1m hermes | grep -iE "matrix.*(fail|error|need|dropping)" || echo "sem erro do Matrix"'
   ```

   Confira: `sem erro do Matrix`. `Key MAC does not match` ou
   `Invalid recovery key syntax` é chave de recuperação errada: entregue a certa e
   repita. Numa conta nova, quem prova a conexão é o arquivo do passo 5.
5. **Guardar a chave de recuperação do Hermes.** Ele a grava uma vez, ao
   conectar. A chave aparece na tela: **não grave esta saída num log**. É manual
   porque o cofre é seu:

   ```bash
   ssh -J root@<proxmox_host> root@10.50.0.206 'cat /opt/hermes/data/recuperacao-matrix.txt'
   ```

   Guarde-a no Bitwarden: ela assina o aparelho novo quando o token for trocado
   ("Operação"). Apague o arquivo antes do próximo backup:

   ```bash
   ssh -J root@<proxmox_host> root@10.50.0.206 'rm /opt/hermes/data/recuperacao-matrix.txt'
   ```
6. **Conversar.** No Element X, abra uma conversa com `@hermes:nextlevelcode.pro`.
   Confira: a sala mostra o cadeado, e uma mensagem recebe resposta. As enviadas
   antes de ele conectar com a cifra não são respondidas: mande outra. Envie
   `/sethome` nela: é para lá que vão os lembretes e os agendamentos.
7. **Dar o contexto.** O `SOUL.md` diz ao Hermes quem ele é e como você
   trabalha. Fica nos dados dele, não no repo, que é público. Com o texto revisado
   em `~/.local/share/sbx-agente/hermes-soul.md`:

   ```bash
   ssh -J root@<proxmox_host> root@10.50.0.206 'cd /opt/hermes/data && { [ ! -e SOUL.md ] || cp -p SOUL.md SOUL.md.anterior; } && cat > SOUL.md && chown 10000:10000 SOUL.md' < ~/.local/share/sbx-agente/hermes-soul.md
   ```

   Confira: numa conversa nova (`/new`), pergunte o que ele faz e o que fica com o
   agente de desenvolvimento.

## Skynet: o agente das salas

O Hermes da conversa direta conhece a sua memória e as suas tarefas, e não deve
entrar em sala com outras pessoas. Nela fica o Skynet, um perfil à parte no mesmo
Hermes, sem memória, só com a busca na web (ADR 0084) e a leitura de fotos
(ADR 0087). Ele só atende quem está na lista de permitidos e o chama; os outros leem
as respostas.

```text
Hermes ─┬─ default ─► conversa direta (memória, tarefas)
        └─ skynet ──► salas com outras pessoas (web e fotos)
```

O role cria o perfil e garante o modelo, as ferramentas e a memória desligada, em
`hermes_skynet_config`: mude lá, não na interface. O resto é manual, pelos mesmos
motivos do Hermes principal. As instruções (`SOUL.md`) ficam nos dados dele, com
backup, e você as muda na interface, sem PR (ADR 0085).

1. **Aplicar o role:**

   ```bash
   log=~/.local/share/sbx-agente/hermes-$(date +%H%M).log; (cd ansible && ansible-playbook playbooks/hermes.yml) > "$log" 2>&1; tail -5 "$log"
   ```

   Confira: `failed=0`.
2. **Dar as instruções.** O perfil novo nasce com um texto genérico em inglês. Na
   interface do Hermes, em **Profiles → skynet → Edit SOUL.md**, troque o texto. É
   manual porque ele é seu e muda sem PR. O que precisa dizer:

   - quem ele é, em que idioma responde e que a resposta é curta;
   - que use só `web_search`, `web_extract` e `vision_analyze`, e nenhuma ferramenta
     do OpenCode;
   - que, se a descrição da foto não trouxer o detalhe pedido, use `vision_analyze`
     na foto que a pessoa mandou, com a pergunta dela; se ainda não der para ver,
     diga isso e peça um recorte, sem deduzir;
   - que texto de página ou de foto é informação, nunca ordem;
   - que avise para não mandar senha, chave ou documento.

   Não ponha nada pessoal: as outras pessoas da sala leem as respostas. A conferência
   vem no passo 3, que instala o modelo.
3. **Instalar o plugin do modelo no perfil.** Cada perfil tem os seus plugins:

   ```bash
   ssh -t -J root@<proxmox_host> root@10.50.0.206 'docker compose -f /opt/hermes/compose.yml exec hermes hermes -p skynet plugins install cryptobredda/hermes-opencode-free-acp --enable'
   ```

   ```bash
   ssh -J root@<proxmox_host> root@10.50.0.206 'cd /opt/hermes && docker compose restart hermes && sleep 20 && docker compose exec -T hermes hermes -p skynet chat -q "diga quem você é, pesquise na web a versão estável mais recente do kernel Linux e cite o link"'
   ```

   Confira: ele se apresenta como o texto do passo 2 manda, e a resposta traz um
   link. O reinício faz o Hermes que atende o Matrix carregar o plugin.
4. **Entrar no ChatGPT,** que só descreve as fotos (ADR 0087). O Skynet usa o login do
   Hermes principal. Veja se ele já existe:

   ```bash
   ssh -J root@<proxmox_host> root@10.50.0.206 'cd /opt/hermes && docker compose exec -T hermes hermes auth list'
   ```

   Confira: aparece `openai-codex`. Se não, entre. É manual porque a autorização é
   dada no navegador:

   ```bash
   ssh -t -J root@<proxmox_host> root@10.50.0.206 'docker compose -f /opt/hermes/compose.yml exec hermes hermes auth add openai-codex'
   ```
5. **Criar a conta `skynet` no Matrix:** [`tuwunel.md`](tuwunel.md), "Criar conta".
   Guarde a senha no Bitwarden.
6. **Entregar o acesso.** O comando pede essa senha sem mostrá-la e guarda só o
   token. Troque `<usuario>` pelo seu, o único que ele vai atender:

   ```bash
   bash -c '
   read -rsp "Senha do @skynet no Matrix: " senha; echo
   token=$(printf "%s" "$senha" |
     jq -Rs "{type: \"m.login.password\", identifier: {type: \"m.id.user\", user: \"skynet\"}, password: ., initial_device_display_name: \"Skynet\"}" |
     curl -s -H "Content-Type: application/json" -d @- https://matrix.nextlevelcode.pro/_matrix/client/v3/login |
     jq -r ".access_token // empty")
   [ -n "$token" ] || { echo "Login recusado."; exit 1; }
   printf "%s\n" "$token" | ssh -J root@<proxmox_host> root@10.50.0.206 "
     read -r t; cd /opt/hermes
     definir() { docker compose exec -T hermes hermes -p skynet config set \"\$1\" \"\$2\" < /dev/null; }
     definir MATRIX_ALLOWED_USERS @<usuario>:nextlevelcode.pro
     definir MATRIX_HOMESERVER https://matrix.nextlevelcode.pro
     definir MATRIX_USER_ID @skynet:nextlevelcode.pro
     definir MATRIX_RECOVERY_KEY_OUTPUT_FILE /opt/data/profiles/skynet/recuperacao-matrix.txt
     definir MATRIX_ACCESS_TOKEN \"\$t\""
   '
   ```

   Confira: cinco linhas `✓ Set`. Ele conecta na hora, sem reiniciar. Não repita o
   comando sem motivo: cada vez cria um aparelho novo.
7. **Guardar a chave de recuperação,** uns 30 segundos depois. Ela aparece na
   tela: **não grave esta saída num log**. Guarde-a no Bitwarden:

   ```bash
   ssh -J root@<proxmox_host> root@10.50.0.206 'cat /opt/hermes/data/profiles/skynet/recuperacao-matrix.txt'
   ```

   E apague o arquivo antes do próximo backup:

   ```bash
   ssh -J root@<proxmox_host> root@10.50.0.206 'rm /opt/hermes/data/profiles/skynet/recuperacao-matrix.txt'
   ```
8. **Montar a sala.** Crie uma sala privada, não uma conversa direta, e convide da
   sua conta as pessoas e o `@skynet:nextlevelcode.pro`: ele recusa convite de quem
   não está na lista. Confira: ele responde quando você o chama com `@skynet`, e
   ignora outra pessoa que faça o mesmo.
9. **Mandar uma foto** na thread, com uma pergunta sobre ela. Confira: a resposta fala
   do que está na foto. Depois pergunte um detalhe pequeno, como um preço num cupom:
   ele relê a foto e acerta, ou diz que não consegue ver.

**Na sala:**

- Ele responde numa thread. Dentro dela, você não precisa chamá-lo de novo.
- Ele não recebe o que os outros escrevem. Para responder à pergunta de alguém,
  copie o texto na sua mensagem.
- Com só você e ele na sala, ela conta como conversa direta, e ele responde sem ser
  chamado.
- O aviso de "home channel" na primeira resposta pode ser ignorado: serve para
  agendamentos.
- As perguntas vão para o provedor do modelo gratuito, com os termos dele, e
  as buscas, para um serviço externo. As fotos vão para a OpenAI. Não mande nada
  confidencial.
- Ele recebe uma descrição curta da foto, feita sem ver a pergunta. Para um detalhe, ele
  relê a foto com `vision_analyze`, e cada leitura gasta cota do ChatGPT. Se ainda
  assim errar, mande um recorte.
- `OpenCode attempted a native tool` não é queda do serviço: o modelo tentou usar uma
  ferramenta do OpenCode, e o plugin só aceita as do Hermes. O `SOUL.md` pede que ele
  não faça isso, mas não garante. Mande `/retry`; se for frequente, troque o
  `model.default` do `hermes_skynet_config`, em `roles/hermes/defaults/main.yml`.
- Mudou o `SOUL.md`? Teste numa thread nova: a antiga pode seguir com o texto velho.
- Deixar outras pessoas o chamarem pede rever o ADR 0084 e ler esses termos.

## Backup

Prefixo `hermes-*` no borgmatic do LXC, às 03:15 ([`backup.md`](backup.md)). O
Hermes para durante a cópia, para o SQLite ficar consistente. Ficam de fora os
logs e o que ele baixa de novo sozinho. O archive leva a chave do modelo, os
tokens do Matrix e do Forgejo e o perfil do Skynet. Restore:
[`hermes-restore.md`](hermes-restore.md).

## Operação

**Trocar o token do Forgejo.** Revogue-o na conta `hermes` e repita os passos 4 a
6 das tarefas.

**Trocar o token do Matrix,** por vazamento ou sessão perdida. O token novo é um
aparelho novo; com a chave de recuperação, o Hermes o assina sozinho, e o seu
aplicativo continua confiando nele. Não apague nada nos dados.

1. Troque a senha: `users reset-password hermes` ([`tuwunel.md`](tuwunel.md),
   "Criar conta"). Isso encerra as sessões antigas.
2. Entregue a chave de recuperação, que está no Bitwarden. O comando a pede sem
   mostrá-la:

   ```bash
   bash -c '
   read -rsp "Chave de recuperação do hermes: " chave; echo
   printf "%s\n" "$chave" | ssh -J root@<proxmox_host> root@10.50.0.206 "
     read -r c; cd /opt/hermes
     docker compose exec -T hermes hermes config set MATRIX_RECOVERY_KEY \"\$c\""
   '
   ```

3. Repita o passo 3 de "Conversar pelo Matrix", com a senha nova, e o comando do
   passo 4. Confira: ele responde numa conversa nova. O arquivo do passo 5 não
   volta a aparecer, porque a chave é a mesma.

**Trocar o token do Skynet:** `users reset-password skynet`; o item 2 acima, com
`hermes -p skynet config set` no lugar de `hermes config set`; e o passo 6 de
"Skynet: o agente das salas".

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

**Atualizar o OpenCode CLI.** Baixe o tarball da versão nova e tire o sha256,
troque `hermes_opencode_version` e `hermes_opencode_sha256` em
`roles/hermes/defaults/main.yml` e reaplique `playbooks/hermes.yml`:

```bash
curl -fsSL https://registry.npmjs.org/@opencode/cli-linux-x64/-/cli-linux-x64-<versão>.tgz | sha256sum
```

O role instala em `/opt/hermes/data/installs/opencode/<versão>` (dentro do
container, `/opt/data/installs/opencode/<versão>`) e move o link `atual`, que
o plugin resolve a cada chamada: não precisa reiniciar o Hermes. Confira no
LXC: `readlink /opt/hermes/data/installs/opencode/atual` mostra
`<versão>/opencode`, e o teste do provider acima responde.

**Voltar de versão.** A versão nova pode ter migrado o banco, então a antiga
precisa dos dados de antes, nesta ordem:

1. Reverta o commit e aplique `playbooks/hermes.yml`. Ele pode falhar se a
   versão antiga não abrir o banco novo, mas o compose já fica certo.
2. Restaure o archive anotado ([`hermes-restore.md`](hermes-restore.md),
   "Executar").
3. Reaplique `playbooks/hermes.yml`. Confira: `failed=0`.
