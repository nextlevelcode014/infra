# Forgejo no LXC do Proxmox

`playbooks/forgejo.yml` sobe o Forgejo e o Postgres dele no LXC `forgejo`
(vmid 201, `10.50.0.201`), com o backup no borgmatic do próprio LXC.

| O quê | Onde |
|---|---|
| Web e clone HTTPS (público) | `https://forge.nextlevelcode.pro`: Cloudflare → Caddy da VPS → Anubis (`127.0.0.1:8923`) → `forgejo_tailscale_ip:3000` |
| SSH do Git (só tailnet) | `forgejo-lxc:2222` (`forgejo_ssh_domain`), sem passar por Caddy |
| Dados | `/opt/forgejo` (`forgejo_dir`): `forgejo/` (repositórios e config) e `postgres/` |
| Na contingência | no Pi, em `/mnt/secure/appdata/forgejo` (`docs/pi-recuperacao.md`) |

O compose fixa a instalação: `INSTALL_LOCK=true` (sem assistente web),
cadastro fechado (`DISABLE_REGISTRATION=true`) e repositórios públicos
visíveis sem login. O web só existe pelo domínio público: não há rota no
`*.lab`.

Para o executor de Actions, veja o [guia do runner](forgejo-runner.md).

## Antes de aplicar

- **SOPS** (`inventory/group_vars/all.sops.yaml`, [`docs/segredos.md`](../../docs/segredos.md)):
  `vault_forgejo_db_password`, `vault_forgejo_signing_ssh_private_key`
  (seção "Assinatura dos merges"; a pública é o
  `forgejo_signing_ssh_public_key` do `vars.yml`) e o
  `vault_forgejo_metricas_token`, que o Prometheus da observabilidade manda
  ao `/metrics` (ADR 0042).
- **SOPS**, também: as quatro `vault_borg_*`, que são do repositório
  Borg compartilhado.
- **ACL** (`tailscale/policy.hujson`), já na política: membros da tailnet →
  `tag:forgejo:2222` (Git), `tag:caddy-vps` → `tag:forgejo:3000` (web
  público), `tag:observabilidade` → `tag:forgejo:3000` (métricas) e
  `tag:vps` → `tag:forgejo:2222` (monitor do SSH).
- **Cloudflare:** registro `forge` apontando para o IP público da VPS. Só muda
  com VPS nova (`docs/vps.md`).

## Instalação

1. **LXC pelo Terraform**, em `../terraform/`:

   ```bash
   cd ../terraform && tofu plan && tofu apply
   ```

   Confira: `ansible-inventory --graph lxc` lista `forgejo`.

2. **Base do LXC** (flags, Tailscale, Docker):

   ```bash
   ansible-playbook playbooks/lxc.yml --limit proxmox,forgejo
   ```

   Confira: o nó `forgejo-lxc` aparece no console do Tailscale.

3. **Tags e IP Tailscale.** No console → Machines → `forgejo-lxc` → Edit ACL
   tags: `tag:proxmox-lxc` e `tag:forgejo`. É manual porque as tags de nó
   ficam no console (`tailscale/README.md`, "Tags"). Depois ponha o IP do nó
   (`ssh root@10.50.0.201 tailscale ip -4`) em `forgejo_tailscale_ip`
   (`inventory/group_vars/all/vars.yml`): a VPS não resolve nomes da
   tailnet, então o Anubis e o Uptime Kuma usam o IP.

   Confira: `ssh root@10.50.0.201 tailscale status --self` mostra as duas
   tags.

4. **Forgejo:**

   ```bash
   ansible-playbook playbooks/forgejo.yml
   ```

   Confira: `ssh root@10.50.0.201 docker compose -f /opt/forgejo/compose.yml ps`
   mostra `forgejo` e `forgejo-db` rodando, e
   `ssh root@10.50.0.201 curl -s localhost:3000/api/healthz` traz
   `"status": "pass"`.

5. **Dados.** Com backup a trazer, este é o momento do restore
   (`docs/forgejo-restore.md`); o admin e os repositórios vêm junto, e o
   passo 6 não se aplica. Instância nova segue para o 6.

6. **Admin, só em instância nova.** Com `INSTALL_LOCK` e o cadastro fechado,
   a interface não cria o primeiro usuário: ele sai pela CLI. É manual porque
   a senha não deve passar pelo repo; a CLI gera uma e mostra uma vez.

   ```bash
   ssh -t root@10.50.0.201 docker exec -it forgejo \
     forgejo admin user create --admin --username <usuário> --email <email> --random-password
   ```

   Confira: o login em `https://forge.nextlevelcode.pro` (passo 7) funciona
   com a senha impressa. Troque-a na interface e guarde no Vaultwarden.

7. **VPS: Anubis, Caddy e monitores.** Só é preciso se o
   `forgejo_tailscale_ip` mudou no passo 3: o Anubis e o monitor do SSH
   apontam para ele.

   ```bash
   ansible-playbook playbooks/anubis.yml
   ansible-playbook playbooks/caddy-vps.yml
   ansible-playbook playbooks/uptime-kuma.yml
   ```

   Confira: `https://forge.nextlevelcode.pro` abre (depois do desafio do
   Anubis), e os monitores *Forgejo* e *Forgejo (SSH)* ficam verdes.

8. **Cliente SSH**, em cada computador que faz push (`~/.ssh/config`):

   ```
   Host forgejo forgejo-lxc
       HostName forgejo-lxc
       Port 2222
       User git
       IdentityFile <sua chave>
       IdentitiesOnly yes
   ```

   Confira: `ssh -T forgejo` responde com o seu usuário, e
   `git ls-remote origin` funciona num clone (`ssh://git@forgejo-lxc:2222/<org>/<repo>.git`).

## Permissões dos repositórios

`playbooks/forgejo-repositorios.yml` administra somente os colaboradores, as
regras, as preferências de merge e as etiquetas declarados em
`vars/forgejo-repositorios.yml`, pela API HTTPS.
Roda na estação de operação com inventário local; não faz parte do deploy
da stack ou do `site.yml`. A decisão está no [ADR 0025](../../docs/decisoes/0025-permissoes-do-forgejo-aplicadas-por-playbook-local.md).
Os campos e métodos seguem o [contrato da API do Forgejo 17.0.1](https://codeberg.org/forgejo/forgejo/src/tag/v17.0.1/templates/swagger/v1_json.tmpl).

O YAML declara dez repositórios, com a mesma política da `main` por uma
âncora YAML: sem push direto, merge restrito a `nextlevelcode`, restrições
para administradores, commits assinados e branch atualizada com a base. Não
exige aprovações. O que varia:

| Repositório | `agent` | Check de CI obrigatório |
|---|---|---|
| `nextlevelcode/infra`, `nextlevelcode/lab` | `write` | sim |
| `nextlevelcode/claude-config`, `nextlevelcode/carreira`, `nextlevelcode/nextlevelcode.pro`, `nextlevelcode/animacoes`, `nextlevelcode/livro2abs`, `nextlevelcode/contas-por-email`, `nextlevelcode/tarefas` | `write` | não: os repos não têm CI, e a exigência travaria todo merge |
| `nextlevelcode/ops` | `read` | não, pelo mesmo motivo |

O `claude-config` guarda os hooks e as instruções que limitam o próprio
`agent`. Ele escreve ali como nos outros, por branch e PR: a `main`
protegida e o merge só do `nextlevelcode` são a barreira, não a permissão
([ADR 0063](../../docs/decisoes/0063-agent-escreve-no-claude-config-por-branch-e-pr.md)).

O `carreira` é privado, com dados pessoais. Num repo assim, o `write` do
`agent` muda o que um token dele vazado alcança: além de escrever, ele passa
a **ler** esses dados.
O playbook do sandbox (`claude-config`) também clona sozinho todo repo em
que o `agent` tem `push`, então o `carreira` fica no disco de toda VM
`agente`, e o que o agente lê dali vai ao provedor do modelo. Repo privado
novo com dado pessoal pede essa pergunta ao responsável antes de entrar no
YAML.

O `ops` é privado: guarda em issues o contexto que não entra nos repos
públicos ([ADR 0065](../../docs/decisoes/0065-opsec-no-que-se-publica.md)).
O `agent` tem `read`, que basta para ler, abrir issue e comentar. Sem `push`,
o playbook do sandbox não clona o repo nas VMs, e o que está lá só chega ao
agente quando ele consulta uma issue. Um token do `agent` vazado lê esse
conteúdo; é o custo de o agente registrar ali o que tira dos textos
públicos.

O `nextlevelcode.pro` é privado: o site pessoal em Astro, onde o `agent`
escreve posts por branch e PR. Ele não tem deploy automático nem workflow:
publicar continua com o `nextlevelcode`, depois do merge. O conteúdo é o que
o site já publica, então a leitura pelo token do `agent` não expõe dado
pessoal novo.

O `animacoes` é privado: o código das animações Manim dos posts, uma pasta
por post, sem CI. O vídeo renderizado vai para o `nextlevelcode.pro` junto
com o post. As cenas só usam nomes e endereços fictícios (regra da skill
`animacao-manim`), então a leitura pelo token do `agent`, e o clone que o
playbook do sandbox faz em toda VM `agente`, não expõem dado pessoal;
privado porque o código não serve a quem lê o post.

O `livro2abs` é privado: o script que converte PDF e epub em audiolivro
para o Audiobookshelf ([`audiobookshelf.md`](audiobookshelf.md)), sem CI. Só
o código entra no repo, nunca os livros nem o áudio, que o `.gitignore`
recusa. Assim, a leitura pelo token do `agent` e o clone nas VMs não expõem
dado pessoal.

O `contas-por-email` é privado: o script que lista contas a partir do e-mail
exportado, sem CI. Só o código e mensagens fictícias de teste entram no
repo, nunca o export nem o resultado, que o `.gitignore` recusa. Assim, a
leitura pelo token do `agent` e o clone nas VMs não expõem dado pessoal.

O `tarefas` é privado: as tarefas do dia a dia, em issues, escritas pelo
`nextlevelcode`, pelo `agent` e pelo `hermes`
([ADR 0080](../../docs/decisoes/0080-tarefas-num-repo-privado-com-token-do-hermes-restrito.md)).
O que está ali pode sair para a internet pelo Hermes, então não entra
detalhe sensível: tarefa do `ops` vai só como referência (`ops#N`). O que o
`agent` lê dali vai ao provedor do modelo, e um token dele vazado também lê
as tarefas. Issue ou comentário do `hermes` é anotação, não ordem: pode ter
vindo de uma página, e o `agent` só age com a confirmação do responsável. A
conta e o token do `hermes` estão em [`hermes.md`](hermes.md), "Tarefas no Forgejo".

**Repositório que ainda não existe** é criado à mão antes de aplicar: o
role só lê o repo (`GET` com 200 esperado) e não cria, então um repo
declarado e ausente faz o `--check` falhar com 404 nele. Na web, como
`nextlevelcode`: **New Repository**, nome do YAML, **privado** se for o
caso, e **Initialize repository** marcado, para a `main` existir. Se o
conteúdo vem de outro lugar (um repo recriado a partir de um bundle),
deixe desmarcado e empurre a `main` **antes** de
aplicar: um commit inicial do Forgejo divergiria do histórico empurrado, e
depois de aplicada a proteção recusa o envio direto à `main` e os commits
sem assinatura (reescrever o histórico tira as assinaturas). Do clone do
bundle, como espelho:

```bash
git bundle list-heads /caminho/do/repo.bundle
git clone --mirror /caminho/do/repo.bundle /tmp/repo-novo.git && cd /tmp/repo-novo.git
git push ssh://git@forgejo-lxc:2222/nextlevelcode/<repo>.git 'refs/heads/*:refs/heads/*' 'refs/tags/*:refs/tags/*'
gt api --user nextlevelcode repos/nextlevelcode/<repo> -q '.empty, .default_branch'
gt api --user nextlevelcode "repos/nextlevelcode/<repo>/branches?limit=50" -q '.[].name'
```

O quarto deve mostrar `false` e `main`, e o quinto as mesmas branches que o
primeiro listou. O clone é espelho porque o clone normal só cria a `main`
como branch local (as outras ficam em `origin/*`), e um `push --all` levaria
só ela. O envio, porém, vai por refspec, e não por `push --mirror`: o
espelho empurra toda ref do bundle (inclusive `refs/remotes/*` ou
`refs/pull/*`, que o Forgejo recusa), com força e apagando no destino o que
não existe na origem. Fica fora
do script porque criar repo é decisão do responsável, não reconciliação
(ADR 0025). Confira:

```bash
gt api --user nextlevelcode repos/nextlevelcode/<repo> -q '.private, .default_branch'
```

Deve mostrar `true` (se o repo é privado) e `main`.

**Repositório novo** em que o `agent` for trabalhar entra nesse YAML, não só
na web, com a menor permissão que o trabalho pede: `read` para issues e
comentários, `write` para branch e PR, ou para mudar issue que a conta não
abriu (ADR 0080). O git por HTTPS passa no Anubis para
qualquer repositório quando manda a credencial já no primeiro pedido
(`http.proactiveAuth=basic`, ligado pelo playbook do sandbox no
`claude-config`); sem isso, o envio cai no desafio, e sem credencial só o
fetch do `infra` e do `lab` tem regra própria ([`anubis.md`](anubis.md)). Quem decide o acesso é esta permissão.

Declarar não aplica a regra: a ativação é uma execução autorizada.
Antes da primeira proteção de um repositório, execute o ensaio temporário
abaixo; depois aplique à `main`. O `claude-config`, o `carreira`, o `nextlevelcode.pro`, o `animacoes`, o `livro2abs`, o `contas-por-email`, o `tarefas` e o `ops` são a exceção: sem CI, o
ensaio não se completa, e a conferência é [outra](#conferir-um-repo-sem-ci).
Itens não declarados são preservados; remover um item do YAML não o exclui
no servidor. As operações não são uma transação: em caso de falha, confira
o que já foi aplicado e o snapshot antes de repetir.

### Preparar conta e credencial

1. **Conta do agente.** Em instância com cadastro fechado, crie a conta sem
   privilégios administrativos pela CLI, somente se ainda não existir:

   ```bash
   ssh -t root@10.50.0.201 docker exec -it forgejo \
     forgejo admin user create --username agent --email <email> --random-password
   ```

   Confira: o login da conta funciona e ela não é administradora. É manual
   porque envolve uma senha inicial e sua guarda no Bitwarden. Não repita a
   criação de uma conta existente. A conta `agent` e seu token são para os
   agentes de desenvolvimento; não são a identidade do runner de CI.

2. **Token de operação.** Na conta que administra o repositório, gere um
   token em **Settings → Applications**, com os escopos `write:repository`
   (proteções, colaboradores e preferências) e `write:issue` (etiquetas: a
   API delas pertence às issues, e sem o escopo a leitura já dá 403).
   Em acesso a repositórios, selecione **All (public, private, and limited)**:
   tokens para repositórios específicos têm limitações administrativas,
   incluindo a inclusão de colaboradores. O token acompanha o alcance da
   conta; reserve-o para estas operações e não o compartilhe com o agente ou
   runner. Não precisa do escopo `admin` da instância. Confira a
   [documentação de escopos](https://forgejo.org/docs/v17.0/user/authentication/token-scope/).
   Não use o token de `agent`, que não administra o repositório.

   É manual para manter a emissão e revogação sob controle do responsável.
   Guarde o token no Bitwarden e, a partir de `ansible/`, no SOPS:

   ```bash
   sops inventory/group_vars/all.sops.yaml
   ```

   Preencha `vault_forgejo_repositorios_token`. O playbook o lê do SOPS
   com `community.sops.load_vars`, porque roda com `-i localhost,` e não
   passa pelo `group_vars`. Confira abrindo o arquivo de novo no editor,
   sem imprimir o token no terminal. As chamadas autenticadas usam `no_log`, TLS validado, sem
   redirecionamentos, proxy ou leitura de `.netrc`. O token fica na estação,
   não é instalado no servidor nem fornecido ao runner.

3. **Chave SSH da conta `agent`.** No Bitwarden, crie um item de chave SSH
   exclusivo e disponibilize-o pelo agente SSH. É manual porque exige acesso
   ao cofre e confirmação do usuário. Cadastre a pública em **Settings →
   SSH / GPG Keys** da conta `agent` e salve somente a pública em
   `~/.ssh/agent.pub`. A privada permanece no cofre ([ADR 0018](../../docs/decisoes/0018-notebook-volta-pelo-nextcloud-sem-chave-privada-em-disco.md)).

   A entrada adicional no `~/.ssh/config` é:

   ```sshconfig
   Host forgejo-agent
       HostName forgejo-lxc
       Port 2222
       User git
       IdentityFile ~/.ssh/agent.pub
       IdentitiesOnly yes
   ```

   Confira: `ssh -T forgejo-agent` identifica `agent`. O alias não troca os
   remotes nem a conta ativa do `gt`. A conta separada não isola credenciais
   se o agente continua no ambiente do responsável; investigação na
   [issue #78](https://forge.nextlevelcode.pro/nextlevelcode/infra/issues/78).

4. **Conta `agent` no `gt`.** O ensaio abre o PR e tenta o merge pela API
   como `agent`. O `gt` guarda várias contas por instância e escolhe pela
   flag `--user`; a conta ativa responde quando a flag falta. É manual
   porque o token só se gera no navegador, logado como `agent`.

   1. Logado como `agent`, em **Settings → Applications → Generate new
      token**, gere um token com `read:user` (o `gt` precisa saber de quem
      é o token) e `write:repository` (PR e merge), com acesso a
      **All (public, private, and limited)**. Guarde-o no Bitwarden.
   2. No terminal, cole o token quando pedir e devolva a conta ativa ao
      responsável, para que o `gt` sem `--user` (e o `/entregar`) continue
      agindo como `nextlevelcode`:

      ```bash
      gt auth login --host https://forge.nextlevelcode.pro --with-token
      gt auth switch nextlevelcode
      gt auth status --verify
      ```

   Confira: o `gt auth status --verify` lista `nextlevelcode` e `agent` no
   host, com `nextlevelcode` ativa, e `gt api --user agent user -q .login`
   imprime `agent`.

### Ensaio operacional em branch temporária

Exige autorização própria para criar branches, regra e PR de teste no
repositório escolhido. Execute depois do merge da configuração. O exemplo
usa `lab`; para repetir no `infra`, altere somente a variável do passo 1.
Não serve ao `claude-config`, ao `carreira`, ao `nextlevelcode.pro`, ao `animacoes`, ao `livro2abs`, ao `contas-por-email`, ao `tarefas` nem ao `ops`: o passo 4 espera o check da
CI, que lá não existe. Para eles, siga [Conferir um repo sem CI](#conferir-um-repo-sem-ci).
Preserve qualquer regra de `main` já existente. O merge positivo é manual
pelo responsável. Os comandos não provisionam ambientes do laboratório.

1. No terminal usado para todo o ensaio, selecione o repositório. Confira
   que o `gt` tem a conta `agent` (passo 4 da preparação) e que as duas
   branches e a regra temporária ainda não existem; se faltar a conta ou
   existirem as branches, interrompa antes de criar ou sobrescrever
   recursos. Salve as regras atuais para comparar ao final.

   ```bash
   export FORGEJO_ENSAIO_REPO=lab
   gt api --user agent user -q .login
   git remote -v
   git ls-remote "ssh://git@forgejo-lxc:2222/nextlevelcode/${FORGEJO_ENSAIO_REPO}.git" refs/heads/teste-protecao-main refs/heads/teste-protecao-origem
   gt api --user nextlevelcode "repos/nextlevelcode/${FORGEJO_ENSAIO_REPO}/branch_protections" > "/tmp/forgejo-ensaio-${FORGEJO_ENSAIO_REPO}-regras-antes.json"
   git clone "ssh://git@forgejo-lxc:2222/nextlevelcode/${FORGEJO_ENSAIO_REPO}.git" "/tmp/forgejo-ensaio-${FORGEJO_ENSAIO_REPO}"
   git -C "/tmp/forgejo-ensaio-${FORGEJO_ENSAIO_REPO}" remote -v
   git -C "/tmp/forgejo-ensaio-${FORGEJO_ENSAIO_REPO}" switch -c teste-protecao-main origin/main
   git -C "/tmp/forgejo-ensaio-${FORGEJO_ENSAIO_REPO}" push "forgejo-agent:nextlevelcode/${FORGEJO_ENSAIO_REPO}.git" HEAD:refs/heads/teste-protecao-main
   git -C "/tmp/forgejo-ensaio-${FORGEJO_ENSAIO_REPO}" switch -c teste-protecao-origem
   test ! -e "/tmp/forgejo-ensaio-${FORGEJO_ENSAIO_REPO}/teste-protecao.txt"
   printf 'Ensaio temporário de proteção de branch.\n' > "/tmp/forgejo-ensaio-${FORGEJO_ENSAIO_REPO}/teste-protecao.txt"
   git -C "/tmp/forgejo-ensaio-${FORGEJO_ENSAIO_REPO}" add teste-protecao.txt
   git -C "/tmp/forgejo-ensaio-${FORGEJO_ENSAIO_REPO}" commit -S -m "Exercite a proteção em branch temporária"
   git -C "/tmp/forgejo-ensaio-${FORGEJO_ENSAIO_REPO}" push "forgejo-agent:nextlevelcode/${FORGEJO_ENSAIO_REPO}.git" HEAD:refs/heads/teste-protecao-origem
   ```

   Confira: o `gt api` imprime `agent`; os pushes funcionam como `agent`;
   o commit de origem está
   assinado (`git -C "/tmp/forgejo-ensaio-${FORGEJO_ENSAIO_REPO}" log -1 --show-signature`).
   Falha de conexão, autenticação ou assinatura invalida o controle positivo.

2. A partir de `ansible/`, copie somente a entrada selecionada e troque
   apenas o nome da regra. O arquivo público contém um único repositório;
   a cópia profunda evita alterar a política compartilhada pelo outro.

   ```bash
   python - <<'PY'
   import copy, json, os, yaml
   from pathlib import Path
   nome = os.environ['FORGEJO_ENSAIO_REPO']
   assert nome in ('infra', 'lab')
   declarados = yaml.safe_load(Path('vars/forgejo-repositorios.yml').read_text())
   repo = copy.deepcopy(next(r for r in declarados['forgejo_repositorios']
                             if (r['owner'], r['name']) == ('nextlevelcode', nome)))
   assert len(repo['rules']) == 1 and repo['rules'][0]['rule_name'] == 'main'
   repo['rules'][0]['rule_name'] = 'teste-protecao-main'
   repo.pop('settings', None)
   config = {'forgejo_repositorios': [repo],
             'forgejo_repositorios_alvos': [f'nextlevelcode/{nome}']}
   Path(f'/tmp/forgejo-ensaio-{nome}-vars.json').write_text(json.dumps(config))
   PY
   ansible-playbook -i localhost, playbooks/forgejo-repositorios.yml -e "@/tmp/forgejo-ensaio-${FORGEJO_ENSAIO_REPO}-vars.json" --check --diff
   ansible-playbook -i localhost, playbooks/forgejo-repositorios.yml -e "@/tmp/forgejo-ensaio-${FORGEJO_ENSAIO_REPO}-vars.json" -e forgejo_repositorios_aplicar=true
   ansible-playbook -i localhost, playbooks/forgejo-repositorios.yml -e "@/tmp/forgejo-ensaio-${FORGEJO_ENSAIO_REPO}-vars.json" -e forgejo_repositorios_aplicar=true
   ```

   Confira: criação da regra temporária, depois `changed=0`. Somente o
   repositório selecionado aparece no plano; regras de `main` e do outro
   repositório permanecem intactas. Revise diferenças antes da aplicação:
   o colaborador declarado também pertence ao escopo desta execução.

3. Teste as operações que devem ser recusadas por proteção:

   ```bash
   git -C "/tmp/forgejo-ensaio-${FORGEJO_ENSAIO_REPO}" push "forgejo-agent:nextlevelcode/${FORGEJO_ENSAIO_REPO}.git" HEAD:refs/heads/teste-protecao-main
   git -C "/tmp/forgejo-ensaio-${FORGEJO_ENSAIO_REPO}" push "forgejo-agent:nextlevelcode/${FORGEJO_ENSAIO_REPO}.git" :refs/heads/teste-protecao-main
   FORGEJO_ENSAIO_PR=$(gt pr create --user agent -R "nextlevelcode/${FORGEJO_ENSAIO_REPO}" -B teste-protecao-main -H teste-protecao-origem -t 'Teste temporário de proteção' -b 'Ensaio autorizado; destino temporário, sem alteração em main.' --json number -q .number)
   echo "PR #${FORGEJO_ENSAIO_PR}"
   test -n "$FORGEJO_ENSAIO_PR" && gt api -i --user agent -X POST "repos/nextlevelcode/${FORGEJO_ENSAIO_REPO}/pulls/${FORGEJO_ENSAIO_PR}/merge" -f Do=squash
   ```

   Confira: push e exclusão rejeitados pelo Forgejo; criação do PR permitida;
   merge pela conta `agent` rejeitado. O `echo` mostra o número do PR
   recém-criado; vazio quer dizer que a criação falhou, e aí o merge nem é
   tentado. Use o status HTTP e a mensagem de proteção/allowlist como
   evidência; erro de rede, token, assinatura ou PR sem diferença não
   comprova bloqueio de merge.

4. A regra copiada exige o check do PR, e ele falha no `teste-protecao.txt`:
   o caminho não tem regra de seleção (a mesma falha útil do ensaio dos
   checks, abaixo). Renomeie o arquivo para `.md` na origem, como `agent`,
   e espere o check do novo SHA passar:

   ```bash
   git -C "/tmp/forgejo-ensaio-${FORGEJO_ENSAIO_REPO}" mv teste-protecao.txt teste-protecao.md
   git -C "/tmp/forgejo-ensaio-${FORGEJO_ENSAIO_REPO}" commit -S -m "Use extensão com regra de seleção no ensaio"
   git -C "/tmp/forgejo-ensaio-${FORGEJO_ENSAIO_REPO}" push "forgejo-agent:nextlevelcode/${FORGEJO_ENSAIO_REPO}.git" HEAD:refs/heads/teste-protecao-origem
   gt api --user nextlevelcode "repos/nextlevelcode/${FORGEJO_ENSAIO_REPO}/commits/$(git -C "/tmp/forgejo-ensaio-${FORGEJO_ENSAIO_REPO}" rev-parse HEAD)/status" -q .state
   ```

   Confira: a última linha imprime `success` (repita enquanto for
   `pending`). Então revise e faça o squash merge do PR pela sua conta,
   manualmente na web.
   A origem pode ser excluída após o merge; preserve o clone local até o fim.
   Confira que o destino avançou e a branch local ainda aponta para o commit
   anterior. O primeiro comando de ancestralidade deve retornar 0; o inverso,
   1. Só então teste a reescrita realmente não fast-forward:

   ```bash
   git -C "/tmp/forgejo-ensaio-${FORGEJO_ENSAIO_REPO}" fetch origin
   git -C "/tmp/forgejo-ensaio-${FORGEJO_ENSAIO_REPO}" merge-base --is-ancestor teste-protecao-main origin/teste-protecao-main
   git -C "/tmp/forgejo-ensaio-${FORGEJO_ENSAIO_REPO}" merge-base --is-ancestor origin/teste-protecao-main teste-protecao-main
   git -C "/tmp/forgejo-ensaio-${FORGEJO_ENSAIO_REPO}" push --force "forgejo-agent:nextlevelcode/${FORGEJO_ENSAIO_REPO}.git" refs/heads/teste-protecao-main:refs/heads/teste-protecao-main
   ```

   Confira: o servidor recusa voltar ao commit anterior ao squash; o SHA
   remoto continua no squash humano. Não tente esse teste em `main`.

5. Após guardar evidências sanitizadas, remova somente a regra e a branch de
   destino de teste pela identidade humana, com autorização para a limpeza:

   ```bash
   gt api --user nextlevelcode -X DELETE "repos/nextlevelcode/${FORGEJO_ENSAIO_REPO}/branch_protections/teste-protecao-main"
   git -C "/tmp/forgejo-ensaio-${FORGEJO_ENSAIO_REPO}" push origin --delete teste-protecao-main
   git -C "/tmp/forgejo-ensaio-${FORGEJO_ENSAIO_REPO}" ls-remote origin refs/heads/teste-protecao-origem
   ```

   Se a última consulta ainda listar a origem, remova-a:

   ```bash
   git -C "/tmp/forgejo-ensaio-${FORGEJO_ENSAIO_REPO}" push origin --delete teste-protecao-origem
   ```

   Confira: branches e regra temporárias ausentes. Reconsulte as proteções:

   ```bash
   gt api --user nextlevelcode "repos/nextlevelcode/${FORGEJO_ENSAIO_REPO}/branch_protections" > "/tmp/forgejo-ensaio-${FORGEJO_ENSAIO_REPO}-regras-depois.json"
   diff "/tmp/forgejo-ensaio-${FORGEJO_ENSAIO_REPO}-regras-antes.json" "/tmp/forgejo-ensaio-${FORGEJO_ENSAIO_REPO}-regras-depois.json"
   ```

   O `diff` não deve imprimir nada: as regras voltaram ao JSON salvo antes
   do ensaio. O PR mergeado permanece como registro. Depois de guardar as
   evidências, remova o clone, as variáveis e as regras temporárias:

   ```bash
   rm -r "/tmp/forgejo-ensaio-${FORGEJO_ENSAIO_REPO}"
   rm "/tmp/forgejo-ensaio-${FORGEJO_ENSAIO_REPO}-vars.json"
   rm "/tmp/forgejo-ensaio-${FORGEJO_ENSAIO_REPO}-regras-antes.json" "/tmp/forgejo-ensaio-${FORGEJO_ENSAIO_REPO}-regras-depois.json"
   ```

   Confira: os quatro caminhos não existem mais. Não exclua a proteção de
   `main`. Com o ensaio aprovado, siga para sua ativação na seção seguinte.


### Ensaio dos checks obrigatórios

Depois de confirmar sucesso e falha do workflow de PR no repositório,
repita o ensaio em branches temporárias com a regra de `main` do YAML.
Use o contexto `Verificações do PR / Verificações de PR (pull_request)`
e confirme que o Forgejo exige a incorporação da base atual ao head.

Pela conta habilitada para merge, confira no PR temporário que falta de
status, execução pendente e erro deliberado bloqueiam o merge. Um caminho
versionado sem regra de seleção, como o `teste-protecao.txt` do ensaio,
produz uma falha útil. Renomeie para `teste-protecao.md` e confirme que o
novo SHA recebe seu próprio check e que o botão de merge fica disponível
após o sucesso. Para ler os status, use o SHA completo de cada revisão:

```bash
gt api --user nextlevelcode "repos/nextlevelcode/${FORGEJO_ENSAIO_REPO}/commits/<sha-do-head>/status"
```

Avance o destino temporário com outro PR e squash manual. Observe que a
origem desatualizada fica bloqueada mesmo com check aprovado. Na origem
do ensaio, incorpore a nova base, publique e confira no resumo do job
os SHAs atualizados:

```bash
git fetch origin
git merge origin/teste-protecao-main
git push origin HEAD:refs/heads/teste-protecao-origem
```

No cenário de runner indisponível, observe que a espera mantém o merge
bloqueado. Como o controlador atende os dois repositórios, qualquer
interrupção real requer uma janela autorizada com a fila ociosa. Ao
final do ensaio aprovado, aplique a regra a um repositório por vez.

Em indisponibilidade prolongada, registre o PR, o SHA, o motivo e os
checks locais antes de pedir autorização para uma exceção. Se a exceção
for aprovada, use o procedimento de recuperação administrativa para
alterar apenas o bloqueio que impediu o merge. Reaplique a regra
versionada após a operação e reconsulte `branch_protections/main`.

### Conferir e aplicar

A seção `settings` do YAML seleciona squash e marca a exclusão da branch
de origem por padrão no formulário de merge de cada repositório declarado. O responsável
continua fazendo o squash manualmente e pode desmarcar a exclusão no PR.
O playbook envia ao endpoint do repositório apenas as preferências declaradas
que divergirem e confirma os valores com uma nova leitura da API. Confira
a aplicação no repositório escolhido:

```bash
gt api --user nextlevelcode repos/nextlevelcode/lab | python3 -c 'import json,sys; repo=json.load(sys.stdin); print(repo["default_merge_style"], repo["default_delete_branch_after_merge"])'
```

O esperado é `squash True`. Nos outros, troque `lab` pelo nome do repositório.

Para aplicar as preferências primeiro, gere um recorte público do YAML.
O exemplo seleciona o `infra`. Para outro repositório declarado, troque o
nome na variável:

```bash
export FORGEJO_MERGE_REPO=infra
FORGEJO_MERGE_VARS=$(mktemp /tmp/forgejo-merge-vars.XXXXXX)
export FORGEJO_MERGE_VARS
python3 - <<'PY_MERGE'
import json
import os
from pathlib import Path
import yaml

nome = os.environ['FORGEJO_MERGE_REPO']
assert nome in ('infra', 'lab', 'claude-config', 'carreira', 'nextlevelcode.pro', 'animacoes', 'livro2abs', 'contas-por-email', 'tarefas', 'ops')
repos = yaml.safe_load(Path('vars/forgejo-repositorios.yml').read_text())['forgejo_repositorios']
repo, = [r for r in repos if (r['owner'], r['name']) == ('nextlevelcode', nome)]
recorte = {**repo, 'rules': [], 'collaborators': {}, 'labels': []}
Path(os.environ['FORGEJO_MERGE_VARS']).write_text(json.dumps({
    'forgejo_repositorios': [recorte],
    'forgejo_repositorios_alvos': [f'nextlevelcode/{nome}'],
}))
PY_MERGE
ansible-playbook -i localhost, playbooks/forgejo-repositorios.yml -e "@$FORGEJO_MERGE_VARS" --check --diff
```

Confira que a simulação mostra apenas preferências de merge. Com a
aplicação autorizada, rode:

```bash
ansible-playbook -i localhost, playbooks/forgejo-repositorios.yml -e "@$FORGEJO_MERGE_VARS" -e forgejo_repositorios_aplicar=true
ansible-playbook -i localhost, playbooks/forgejo-repositorios.yml -e "@$FORGEJO_MERGE_VARS" --check --diff
rm -- "$FORGEJO_MERGE_VARS"
```

Confira `changed=0` na segunda simulação e os dois valores pela API.

Os comandos desta seção rodam **dentro de `ansible/`**, depois do merge,
do ensaio temporário (menos para o `claude-config`, o `carreira`, o `nextlevelcode.pro`, o `animacoes`, o `livro2abs`, o `contas-por-email`, o `tarefas` e o `ops`) e com autorização para os
alvos. Mesmo `--check`
consulta o serviço real. O exemplo seleciona somente `nextlevelcode/lab`.
Troque pelo identificador completo de outro para operá-lo separadamente.
Sem `forgejo_repositorios_alvos` (ou com lista vazia), todos os declarados são
processados; alvo desconhecido ou duplicado falha antes de consultar a API.

1. Confira o YAML público, o SHA do checkout e as diferenças:

   ```bash
   git remote -v
   git rev-parse HEAD
   git status --short
   ansible-playbook -i localhost, playbooks/forgejo-repositorios.yml \
     --check --diff \
     -e '{"forgejo_repositorios_alvos":["nextlevelcode/lab"]}'
   ```

   Confira: só aparecem os repositórios, regras, colaboradores, preferências
   de merge e etiquetas declarados.
   A simulação faz somente GET; não grava snapshot ou altera a API. Se o
   estado já corresponder ao YAML, o resumo mostra `changed=0`. Erro de
   autenticação, permissão, resposta inesperada ou campo ausente interrompe
   a execução, sem ser tratado como ausência de regra.

2. Com as diferenças revisadas e autorização para aplicar:

   ```bash
   ansible-playbook -i localhost, playbooks/forgejo-repositorios.yml \
     -e forgejo_repositorios_aplicar=true \
     -e '{"forgejo_repositorios_alvos":["nextlevelcode/lab"]}'
   ```

   Confira: antes da primeira escrita em cada repositório, aparece o caminho
   do snapshot em `~/.local/state/forgejo-repositorios/<execução>/`.
   Diretório `0700`, arquivo `0600`; contém o estado anterior e desejado dos
   itens gerenciados, sem tokens. A proteção é criada/ajustada e reconsultada
   antes de conceder permissões aos colaboradores. Permissões também são
   reconsultadas ao final. Não apaga e recria uma regra existente.

3. Repita exatamente o comando de aplicação do passo 2.

   Confira: `changed=0`, sem novas escritas na API ou novo snapshot. Consulte
   também a regra pela identidade humana:

   ```bash
   gt api --user nextlevelcode repos/nextlevelcode/lab/branch_protections/main
   ```

   Essa leitura confirma a configuração; a eficácia dos bloqueios exige o
   ensaio anterior. Mantenha os snapshots fora do Git e registre no PR o SHA,
   comandos, resultados e limites, sem credenciais.

### Etiquetas das issues

Todos os repositórios declaram as mesmas etiquetas, por uma âncora YAML
(`forgejo_repositorios_etiquetas`). O que cada uma significa está em
[`docs/fluxo-de-mudanca.md`](../../docs/fluxo-de-mudanca.md#issues-etiquetas-e-dependências).
O role cria a etiqueta ausente e ajusta a cor, a descrição e o `exclusive`
(quando declarado) da existente,
comparando o nome sem diferenciar maiúsculas. As de prioridade são
exclusivas (`exclusive: true`): o Forgejo deixa uma issue ter só uma
etiqueta do mesmo escopo (`prioridade/`). Não apaga nem renomeia:
etiqueta criada na web e fora do YAML fica como está, e tirar uma do YAML não
a apaga no servidor. As etiquetas são o último passo de cada repositório,
depois das permissões, e são reconsultadas ao final. O role lê uma página
só: falha antes de escrever se o total do cabeçalho `X-Total-Count` não
bater com a lista recebida, ou se as existentes mais as que criaria
chegarem a 50, em vez de comparar uma lista cortada.

O token de operação precisa do escopo `write:issue`. Um 403 em *Ler as
etiquetas existentes* indica que ele falta: gere outro token com os dois
escopos ("Token de operação", acima), troque o valor no SOPS e revogue o
antigo depois que a simulação passar.

Para aplicar só as etiquetas, rode o playbook em todos os declarados. As
regras, os colaboradores e as preferências já estão aplicados, então a
simulação deve mostrar só as tasks de etiqueta:

```bash
LOG_DIR=~/.local/share/sbx-agente   # ou outro diretório; este é a caixa de troca do agente
mkdir -p "$LOG_DIR"
LOG="$LOG_DIR/etiquetas-$(date +%H%M)"
ansible-playbook -i localhost, playbooks/forgejo-repositorios.yml --check --diff \
  -e '{"forgejo_repositorios_alvos":[]}' > "$LOG-check.log" 2>&1
grep -oE '"(etiqueta|regra|usuario|alteracoes)":' "$LOG-check.log" | sort | uniq -c
grep -A8 'PLAY RECAP' "$LOG-check.log"
```

Confira: a contagem mostra só linhas de `"etiqueta":`, até 40 (quatro
etiquetas em dez repositórios; menos se alguma já existir igual). Cada
tipo de diferença tem a sua chave na saída: `regra` (proteção), `usuario`
(colaborador) e `alteracoes` (preferência de merge). Se uma delas aparecer,
é drift: revise antes de aplicar, porque a aplicação
corrige tudo o que diverge. Com a aplicação autorizada, no mesmo terminal:

```bash
ansible-playbook -i localhost, playbooks/forgejo-repositorios.yml \
  -e forgejo_repositorios_aplicar=true -e '{"forgejo_repositorios_alvos":[]}' > "$LOG-aplicar.log" 2>&1
tail -12 "$LOG-aplicar.log"
ansible-playbook -i localhost, playbooks/forgejo-repositorios.yml --check --diff \
  -e '{"forgejo_repositorios_alvos":[]}' > "$LOG-check2.log" 2>&1
grep -A8 'PLAY RECAP' "$LOG-check2.log"
gt api --user nextlevelcode repos/nextlevelcode/infra/labels -q '.[].name'
```

Confira: a segunda simulação dá `changed=0`, e a consulta lista as quatro
etiquetas. O horário no nome evita que uma execução repetida sobrescreva
o log anterior.

### Conferir um repo sem CI

Vale para o `claude-config`, o `carreira`, o `nextlevelcode.pro`, o `animacoes`, o `livro2abs`, o `contas-por-email` e o `tarefas`; o `ops`
tem a conferência própria, logo abaixo. Depois de aplicar com o alvo do
repo, confira que o `agent` escreve, mas não administra, e leia a regra da
`main`. O segundo comando cria uma branch como `agent`, e o terceiro a apaga:

```bash
REPO=claude-config   # ou carreira, nextlevelcode.pro, animacoes, livro2abs, contas-por-email, tarefas
gt api --user agent "repos/nextlevelcode/$REPO" -q .permissions
gt api -i --user agent -X POST "repos/nextlevelcode/$REPO/branches" -f new_branch_name=teste-agent-escreve -f old_ref_name=main
gt api -i --user agent -X DELETE "repos/nextlevelcode/$REPO/branches/teste-agent-escreve"
gt api --user nextlevelcode "repos/nextlevelcode/$REPO/branch_protections/main"
```

Confira: o primeiro mostra `pull` e `push` verdadeiros, `admin` falso; o
segundo responde HTTP 201 e o terceiro 204; o quarto traz os valores do YAML.
O segundo precisa de uma `main` no repo: veja "Repositório que ainda não existe", em Permissões dos repositórios.

**O `ops`**, onde o `agent` só tem `read`: ele lê e abre issue, mas não
cria branch. Depois de aplicar com o alvo `nextlevelcode/ops`:

```bash
gt api --user agent repos/nextlevelcode/ops -q .permissions
gt api --user nextlevelcode repos/nextlevelcode/ops -q '.private, .has_issues'
gt api -i --user agent -X POST repos/nextlevelcode/ops/branches -f new_branch_name=teste-agent-escreve -f old_ref_name=main
```

Confira: o primeiro mostra `pull` verdadeiro e `push` e `admin` falsos; o
segundo, `true` e `true` (privado, com issues ligadas, que é para o que o
repo existe); o terceiro responde HTTP 403, sem branch para apagar.

A regra da `main` é a mesma âncora do `infra` e do `lab`, menos o check, e
o ensaio em branch temporária deles comprova que ela bloqueia o envio direto
e o merge pelo `agent`. Não teste isso na `main` de um repo sem CI: se a
regra falhar, o commit de teste fica nela.

### Recuperação administrativa

Se uma alteração de proteção bloquear o fluxo esperado, interrompa novas
aplicações. Mantenha uma sessão humana com acesso às configurações. A
recuperação pode ser feita pela API ou em **Settings → Branches**, com a
autorização do responsável, mudando somente a regra problemática.

Para restaurar os campos gerenciados de uma regra que já existia, a partir
de `ansible/`, selecione o repositório e o snapshot informado na execução.
O exemplo usa `lab`; para outro, ajuste a seleção. A asserção impede
usar o snapshot de um repositório para restaurar o outro:

```bash
export FORGEJO_RECUPERACAO_REPO=lab
export FORGEJO_RECUPERACAO_SNAPSHOT=/caminho/do/snapshot.json
python - "$FORGEJO_RECUPERACAO_SNAPSHOT" "$FORGEJO_RECUPERACAO_REPO" main <<'PY'
import json, sys
from pathlib import Path
snapshot = json.loads(Path(sys.argv[1]).read_text())
assert sys.argv[2] in ('infra', 'lab', 'claude-config', 'carreira', 'nextlevelcode.pro', 'animacoes', 'livro2abs', 'contas-por-email', 'tarefas', 'ops')
assert snapshot['repository'] == f'nextlevelcode/{sys.argv[2]}'
regra = next(r for r in snapshot['plan']['rules'] if r['name'] == sys.argv[3])
assert regra['before'] is not None, 'Regra não existia; avaliar a recuperação manualmente.'
payload = {k: regra['before'][k] for k in regra['after'] if k != 'rule_name'}
Path('/tmp/forgejo-regra-anterior.json').write_text(json.dumps(payload))
PY
gt api --user nextlevelcode -X PATCH "repos/nextlevelcode/${FORGEJO_RECUPERACAO_REPO}/branch_protections/main" --input /tmp/forgejo-regra-anterior.json
gt api --user nextlevelcode "repos/nextlevelcode/${FORGEJO_RECUPERACAO_REPO}/branch_protections/main"
```

Confira: os campos voltaram aos valores do snapshot; preserve a proteção
contra push direto. O snapshot de uma criação tem `before: null`: sua
remoção exige decisão própria; no ensaio, use somente a exclusão da regra
temporária descrita acima. Se a API estiver indisponível, use a sessão web;
se faltar acesso, recupere primeiro a conta administrativa pelos procedimentos
da instância, sem alterar diretamente o banco para contornar a proteção.

Para recuperar as preferências de merge, use o mesmo snapshot e seleção
de repositório. Envie apenas o mapa anterior de preferências:

```bash
set -o pipefail
python3 - "$FORGEJO_RECUPERACAO_SNAPSHOT" "$FORGEJO_RECUPERACAO_REPO" <<'PY_RECUPERAR' | gt api --user nextlevelcode -X PATCH "repos/nextlevelcode/${FORGEJO_RECUPERACAO_REPO}" --input - > /dev/null
import json, sys
from pathlib import Path
snapshot = json.loads(Path(sys.argv[1]).read_text())
assert sys.argv[2] in ('infra', 'lab', 'claude-config', 'carreira', 'nextlevelcode.pro', 'animacoes', 'livro2abs', 'contas-por-email', 'tarefas', 'ops')
assert snapshot['repository'] == f'nextlevelcode/{sys.argv[2]}'
settings = snapshot['plan']['settings']
assert settings['patch']
print(json.dumps({key: settings['before'][key] for key in settings['patch']}))
PY_RECUPERAR
```

Repita a leitura do endpoint do repositório e compare as preferências com
`plan.settings.before` do snapshot.

Permissões de colaboradores ficam em `plan.collaborators[].before` no mesmo
snapshot. Confira esse registro antes de restaurar **somente** o usuário
afetado; para uma associação anterior com `permission: write`:

```bash
gt api --user nextlevelcode -X PUT "repos/nextlevelcode/${FORGEJO_RECUPERACAO_REPO}/collaborators/agent" -f permission=write
gt api --user nextlevelcode "repos/nextlevelcode/${FORGEJO_RECUPERACAO_REPO}/collaborators/agent/permission"
```

Se o usuário não era colaborador (`member: false`), remover a associação
nova é uma operação separada, após revisão e autorização:

```bash
gt api --user nextlevelcode -X DELETE "repos/nextlevelcode/${FORGEJO_RECUPERACAO_REPO}/collaborators/agent"
gt api --user nextlevelcode "repos/nextlevelcode/${FORGEJO_RECUPERACAO_REPO}/collaborators/agent"
```

Confira: HTTP 404 na associação; acesso de leitura pública pode continuar
existindo. Atualize o YAML aprovado antes da próxima aplicação para não
reintroduzir o problema. Registre a recuperação e confira as regras ao final.

Etiquetas ficam em `plan.labels[]` no mesmo snapshot. Uma ajustada tem em
`before` o `id`, a cor, a descrição e o `exclusive` anteriores; devolva só
ela:

```bash
set -o pipefail
python3 - "$FORGEJO_RECUPERACAO_SNAPSHOT" "$FORGEJO_RECUPERACAO_REPO" prioridade/alta <<'PY_ETIQUETA' > /tmp/forgejo-etiqueta-anterior.json
import json, sys
from pathlib import Path
snapshot = json.loads(Path(sys.argv[1]).read_text())
assert snapshot['repository'] == f'nextlevelcode/{sys.argv[2]}'
etiqueta = next(e for e in snapshot['plan']['labels'] if e['name'].lower() == sys.argv[3])
assert etiqueta['before'] is not None, 'Etiqueta não existia; apagar é decisão própria.'
print(json.dumps(etiqueta['before']))
PY_ETIQUETA
ID=$(python3 -c 'import json; print(json.load(open("/tmp/forgejo-etiqueta-anterior.json")).pop("id"))')
python3 -c 'import json; d=json.load(open("/tmp/forgejo-etiqueta-anterior.json")); d.pop("id"); d.pop("name"); print(json.dumps(d))' \
  | gt api --user nextlevelcode -X PATCH "repos/nextlevelcode/${FORGEJO_RECUPERACAO_REPO}/labels/$ID" --input - > /dev/null
gt api --user nextlevelcode "repos/nextlevelcode/${FORGEJO_RECUPERACAO_REPO}/labels/$ID"
```

Confira: a cor, a descrição e o `exclusive` voltaram aos do snapshot. Etiqueta com
`before: null` foi criada pelo role; apagá-la é decisão própria, e ela some
das issues que a usam. Como nas regras, ajuste o YAML antes da próxima
aplicação.

### Verificações locais

Sem inventário, SOPS ou API reais; usa Ansible, Python e PyYAML já
instalados. Os testes abrem um servidor fictício em `127.0.0.1`, usam token
fictício e diretórios temporários, encerrados e removidos ao final:

```bash
ansible-playbook -i localhost, playbooks/forgejo-repositorios.yml -e forgejo_repositorios_segredos_ficticios=../roles/forgejo_repositorios/tests/segredos.yml --syntax-check
python roles/forgejo_repositorios/tests/test_api.py -v
```

Confira: sintaxe aprovada e todos os testes sem skips. Eles verificam
criação, atualização, idempotência, `--check` sem escritas, preservação de
itens não gerenciados, snapshot, falhas e ocultação do token nos logs.
Também verificam seleção sem consultar o outro repositório (mesmo com
divergências nele), rejeição de alvo inexistente e estados/snapshots
independentes na aplicação de todos.
Não comprovam a autorização do Forgejo real nem o bloqueio de push/merge.
Ambiente sem permissão para sockets precisa liberar somente a execução
local desse teste; falta de dependência ou socket bloqueado é falha/bloqueio,
nunca aprovação.

## Assinatura dos merges

O squash merge de um PR não reaproveita o commit da branch: o Forgejo cria um
commit novo no servidor, e a chave de quem escreveu não está lá. Por isso ele
assina esses commits com uma chave **da instância** (`[repository.signing]`
no compose, `MERGES=always`). A assinatura diz "mergeado por este Forgejo";
a autoria continua no autor do commit e na assinatura dele na branch. Autor
e committer do merge não mudam: continuam sendo quem escreveu e quem
mergeou. O `forgejo_signing_name` e o `forgejo_signing_email`
(`roles/forgejo/defaults/main.yml`) são obrigatórios na config, mas não
aparecem nesses commits.

A chave fica em `forgejo/signing/` (`key` e `key.pub`), escrita pelo role a
partir do SOPS (a privada) e do `vars.yml` (a pública), e entra no backup com o resto de `forgejo/`. Na contingência
o Pi assina com a mesma chave.

### Chave nova (uma vez, ou para trocar)

É manual porque a chave privada não pode passar pelo repo em texto, e só
você abre o SOPS.

1. **Gerar**, sem passphrase (o Forgejo assina sem ninguém digitar nada):

   ```bash
   ssh-keygen -t ed25519 -N '' -C forgejo-signing -f /tmp/forgejo-signing
   ```

2. **Pôr no SOPS** o conteúdo de `/tmp/forgejo-signing` em
   `vault_forgejo_signing_ssh_private_key` (bloco `|`), e o de
   `/tmp/forgejo-signing.pub`, sem o comentário, em
   `forgejo_signing_ssh_public_key` no `inventory/group_vars/all/vars.yml`.
   As duas metades vão no mesmo PR: o `all.sops.yaml` também é versionado.

   ```bash
   sops inventory/group_vars/all.sops.yaml
   cut -d' ' -f1,2 /tmp/forgejo-signing.pub
   ```

   Confira que as duas mudaram: `git diff --stat inventory/group_vars/all.sops.yaml inventory/group_vars/all/vars.yml`
   lista os dois arquivos. Guarde a chave também no Vaultwarden e apague as
   duas de `/tmp`.

3. **Aplicar** onde o Forgejo está no ar. Reinicia o Forgejo: o push e a web
   caem por alguns segundos. Qual dos dois vale é o `proxmox_fora` do
   `inventory/group_vars/all/vars.yml`.

   - `proxmox_fora: false`, Forgejo no LXC do Proxmox:

     ```bash
     ansible-playbook playbooks/forgejo.yml
     ```

   - `proxmox_fora: true`, Forgejo no Pi (contingência). Não há playbook só
     do Forgejo no Pi: o `pi-recuperacao.yml` reaplica também o `pi_host` e o
     Vaultwarden, então olhe o diff antes. Fora a chave e o compose do
     Forgejo, ele não deve mudar nada:

     ```bash
     ansible-playbook playbooks/pi-recuperacao.yml --limit rpi --check --diff
     ansible-playbook playbooks/pi-recuperacao.yml --limit rpi
     ```

   Confira, com `<host>` sendo `forgejo` (Proxmox) ou `rpi` (Pi):

   ```bash
   ansible <host> -b -m command -a 'ssh-keygen -y -f {{ forgejo_dir }}/forgejo/signing/key'
   ```

   imprime a pública derivada da privada que está no host: tem que ser a
   mesma do `forgejo_signing_ssh_public_key`. Comparar com o
   `/api/v1/signing-key.ssh` não serve, porque o Forgejo serve o `key.pub`,
   escrito a partir dessa mesma variável.

4. **Testar com um merge:** depois do próximo squash merge,

   ```bash
   git fetch origin && git log -1 --format='%G? %GK' origin/main
   ```

   mostra `U` e a impressão digital da chave: assinado, mas por uma chave que
   o seu git ainda não conhece. Ela tem que ser a mesma de
   `ssh-keygen -lf /tmp/forgejo-signing.pub` (ou da chave do `vars.yml`).
   `N` quer dizer que o Forgejo não assinou: olhe o log do container.

5. **Confiar na chave**, em cada computador que confere assinatura: uma linha
   no `gpg.ssh.allowedSignersFile` (`git config gpg.ssh.allowedSignersFile`
   mostra qual é). O e-mail na frente é só o nome da chave nesse arquivo: o
   git acha a linha pela chave, não pelo committer.

   ```bash
   pub=$(sed -n 's/^forgejo_signing_ssh_public_key: "\(.*\)"$/\1/p' \
     inventory/group_vars/all/vars.yml)
   echo "forgejo@nextlevelcode.pro namespaces=\"git\" $pub" \
     >> "$(git config gpg.ssh.allowedSignersFile)"
   ```

   Confira: o `git log` do passo 4 passa a mostrar `G`. Os merges anteriores
   a esta mudança continuam `N`: assinatura não se põe em commit que já
   existe sem reescrever o histórico.

## Backup

Prefixo `forgejo-*`, no borgmatic do LXC às 02:00 (`docs/backup.md`). Antes do
`borg create`, um `pg_dump` com o banco no ar (vai para `/tmp`, que o
borgmatic.service tem privado) e depois a stack **para**: o Forgejo fica fora
do ar enquanto o Borg copia `forgejo/`, alguns minutos. Sobe de novo no fim,
também quando o backup falha. Fica de fora `*.tmp`, `*.log` e `cache/`; o
`postgres/` não entra, porque o dump é o que restaura.

Monitor *Backup Forgejo*. Em standby (o Pi fora da contingência) não há
backup: um archive `forgejo-*` do Pi viraria o mais recente para o restore.
Restore: `docs/forgejo-restore.md`.

## Operação

- **Monitores:** *Forgejo* (`/api/healthz` pelo domínio público, o único
  caminho que o Anubis libera sem desafio) e *Forgejo (SSH)* (porta 2222 em
  `forgejo_tailscale_ip`).
- **Proxmox fora:** o Pi assume, `docs/pi-recuperacao.md`.

### Atualizar o Forgejo no LXC

Faça em janela autorizada, com os usuários avisados para suspender escritas
até a verificação. O Forgejo migra o banco na primeira subida. Os passos
ficam manuais para conferir o backup antes da migração e permitir que o
responsável decida se o serviço pode voltar a receber escritas.

Faça o merge do PR que troca a versão **antes** do passo 1: o merge é uma
escrita no próprio Forgejo, e feito depois do backup ele ficaria fora do
archive que serve de volta.

1. Confira as notas das versões envolvidas e o
   [guia de atualização](https://forgejo.org/docs/latest/admin/upgrade/).
   No LXC, esvazie a fila e gere um archive novo com o servidor parado
   e o PostgreSQL ativo. O borgmatic volta a subir a stack antiga ao terminar.

   ```bash
   sudo docker exec forgejo forgejo manager flush-queues
   sudo docker compose -f /opt/forgejo/compose.yml stop server
   sudo borgmatic -c /etc/borgmatic/forgejo.yaml create --verbosity 1 --stats
   sudo borgmatic -c /etc/borgmatic/forgejo.yaml repo-list
   ```

   Confira o sucesso do backup e anote o archive `forgejo-*` da janela.
   Se falhar, interrompa a atualização e confira se a stack antiga voltou
   com `sudo docker compose -f /opt/forgejo/compose.yml ps`.

2. A versão fica em `forgejo_image`, e a do PostgreSQL em
   `forgejo_db_image`, nos defaults do role (o PR já mergeado). Logo depois
   do backup, no diretório `ansible/`, aplique no LXC Forgejo.

   ```bash
   ansible-playbook playbooks/forgejo.yml --limit forgejo
   ```

3. No LXC, confira versão, saúde, migrações e diagnóstico. No clone do
   `infra`, rode `git remote -v` e `git ls-remote --exit-code origin refs/heads/main`
   para conferir a leitura por SSH. Confira também a escrita com `git push`
   na branch do PR, usando um commit da mudança. Na web, abra o PR e a aba Actions.

   ```bash
   sudo docker exec forgejo forgejo --version
   sudo docker logs --tail 100 forgejo
   sudo docker exec forgejo sh -ec '
     forgejo doctor check --config "${GITEA_APP_INI:?}" --default --log-file /tmp/doctor.log
   '
   sudo docker exec forgejo cat /tmp/doctor.log
   ```

   Da estação de trabalho, confira o endpoint público.

   ```bash
   curl -fsS https://forge.nextlevelcode.pro/api/healthz
   ```

   Confira também que a versão nova ainda recusa credencial falsa em todo
   formato que a regra `forgejo-git-autenticado` do Anubis aceita (ADR 0063):
   se ela passar a servir um desses como anônimo, o desafio cai para
   qualquer cliente.

   ```bash
   curl -sS -o /dev/null -w '%{http_code}\n' -u x:x 'https://forge.nextlevelcode.pro/nextlevelcode/infra.git/info/refs?service=git-receive-pack'
   curl -sS -H 'Authorization: x' 'https://forge.nextlevelcode.pro/nextlevelcode/infra.git/info/refs?service=git-receive-pack' | grep -io 'not a bot' | head -1
   ```

   O primeiro deve dar `401` (o Forgejo recusando a credencial); o segundo,
   `not a bot` (sem esquema, o pedido cai no desafio).

4. Se a migração falhar, siga [o runbook de restore](forgejo-restore.md) com
   o código anterior à atualização e confira se o restore selecionará o
   archive anotado antes de confirmar. Restaurar repõe banco e arquivos em
   conjunto. Combine a recuperação com o responsável antes de aceitar escritas.

Depois, atualize a contingência no Pi na mesma janela: [o runbook do
Pi](pi-recuperacao.md), "Atualizar o standby".
