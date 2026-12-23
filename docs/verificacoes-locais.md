# Verificações locais

Na raiz do repositório, com a revisão proposta em checkout:

```bash
python3 verificar.py pr origin/main HEAD
python3 verificar.py completo origin/main HEAD
```

Use como base a referência atual do destino do PR. O perfil `pr` seleciona
os checks pelo diff do ancestral comum com a base até o head. O perfil
`completo` roda todos os checks locais. O comando imprime os SHAs e testa
uma cópia temporária dos arquivos versionados no head. Faça um commit para
incluir alterações locais no ensaio. Um arquivo sem regra de seleção exige
classificação, e qualquer comando que falhar interrompe a verificação.

| Alteração | Check | Efeito e dependências |
|---|---|---|
| Terraform Proxmox ou módulo LXC | `tofu fmt -check -diff` no root e no módulo, `tofu init -backend=false -input=false -lockfile=readonly` e `tofu validate` no root (OpenTofu, ADR 0050) | Providers fixados pelo lock. Inicialização pode baixar providers para a cópia temporária |
| Rede do runner (`ansible/vars/rede-runner.yml`) | Checks do root Proxmox e do Ansible | Terraform e Ansible leem os mesmos parâmetros |
| Terraform Hetzner | Os mesmos comandos no root `terraform/hetzner` | Mesmo isolamento, com o lock do root Hetzner |
| Go da entrega-matrix (`ansible/roles/observabilidade/files/entrega-matrix/`) e `defaults/main.yml` do role, que tem a tag da imagem | Só com `--go`: `gofmt -l`, `go vet -tags goolm`, `go mod verify` e a trava contra a `crypto/libolm`, no Podman com a imagem do role | Integração com requisitos especiais: baixa a imagem e os módulos ([Go da entrega-matrix](#go-da-entrega-matrix)). Sem `--go`, a saída diz `NÃO EXECUTADO` |
| SLOs (`prometheus-slos.yml.j2` e `observabilidade_slos`) | À parte, de dentro de `ansible/`: `PROMTOOL=docker python3 roles/observabilidade/tests/test_slos.py` (ou `podman`) | Integração com requisitos especiais: roda o `promtool` na imagem do Prometheus do role, que pode ser baixada. No `verificar.py`, a conta sai como `NÃO EXECUTADO` |
| Ansible, incluindo roles, inventário e dependências | `ansible-playbook -i localhost, --syntax-check` no `site.yml` e nos playbooks. Regressões de DNS, Forgejo e AdGuard | Inventário fictício; só no syntax-check, padrões de hosts sem correspondência são ignorados. API HTTP simulada em loopback e arquivos descartáveis. O teste DNS usa `systemctl --root` numa árvore temporária |
| `verificar.py` | Todos os checks locais (o Go só com `--go`) | Mesmo efeito dos checks individuais |
| `.forgejo/workflows/` | Todos os checks locais | Mudança na orquestração da CI deve validar os componentes que ela pode selecionar |
| Markdown, política Tailscale ou `.gitignore` | Conferência de valores privados | Revisão da política Tailscale é manual |
| Config do Claude Code (`.claude/`) | Conferência de valores privados | Revisão do hook é manual; os casos ensaiados ficam no PR |
| Chaves do SOPS (`.sops.yaml` da raiz) | Conferência de valores privados | Revisão manual da lista de chaves age (ADR 0052) |
| Arquivo cifrado (`*.sops.yaml`) | Trava do SOPS, nos dois perfis: todo valor e comentário como `ENC[...]`, bloco `sops:` presente e nada de topo depois dele | Lê o arquivo em cada commit que o altera, ou da árvore de trabalho no `privacidade` sem head. Dentro de `ansible/`, seleciona também os checks do Ansible |

A conferência de privacidade roda nos dois perfis. Ela busca nomes de
tailnet e IPv4 Tailscale nas linhas acrescentadas e, por commit, na mensagem
e na autoria, com exceções para os endereços genéricos e, nas linhas, para o
domínio fictício do teste DNS. Mostra apenas os caminhos suspeitos e o SHA do
commit, nunca o conteúdo da linha ou da mensagem. Junto com ela roda a trava do SOPS em cada
`*.sops.yaml` alterado (a linha "Arquivo cifrado" da tabela). Revise também os demais dados sensíveis antes de publicar.

Para rodar só essa conferência, sem a cópia do checkout:

```bash
python3 verificar.py privacidade HEAD
python3 verificar.py privacidade origin/main HEAD
```

Com uma revisão, ela compara a revisão com a árvore de trabalho, incluindo o
que ainda não foi commitado nos arquivos rastreados. Com duas, confere cada
commit que a segunda tem a mais que a primeira, o diff contra o primeiro pai,
a mensagem e a autoria, e diz qual commit recusou; confere também o resultado,
contra o ancestral comum. O perfil `pr` faz o mesmo. A mensagem só é conferida
nessa segunda forma, e quem a barra é o hook antes do push. Sem o hook, rode-a
à mão antes de empurrar: a CI só confere depois de publicado. O texto do PR e
a mensagem do squash, escritos na web, não são conferidos: revise-os.

O hook do Claude Code em `.claude/hooks/grep-de-vazamento.sh` usa a
primeira forma antes do `git commit` e a segunda, a partir do ancestral comum
com a default, antes do `git push`. Saída `1` indica valor suspeito.

O recorte é por commit porque o push publica o histórico da branch: um valor
posto num commit e tirado no seguinte continua lá, mesmo com squash merge. Se
um commit for recusado antes do push, reescreva a branch (`git rebase -i`)
para tirar o valor dele, do diff ou da mensagem; um commit por cima não
resolve. Se já foi publicado, reescrever não desfaz o vazamento: trate o valor
como exposto.

## Execução em pull requests

O workflow `.forgejo/workflows/pull-request.yml` inicia nas aberturas,
reaberturas e atualizações de commits (`synchronize`). Ele busca os SHAs da
base e do head informados pelo evento, confere que o head é o `HEAD` do
checkout e executa `python3 verificar.py pr <base> <head>`. O workflow não
filtra caminhos: mudança documental também recebe o check, e mudança em
`.forgejo/workflows/` seleciona todos os checks locais. Um novo evento do
mesmo PR cancela uma execução anterior ainda em andamento. A síntese do job
registra os SHAs, a seleção e os limites, e o título da execução mostra o
número do PR e o SHA do head. Checks obrigatórios para merge são configurados
separadamente na Etapa 7.

## Repetir uma verificação de um PR

Use os SHAs completos da base e do head registrados no PR ou no resumo do
job. Em um clone separado, confirme o remote e busque o head do PR se
ele ainda faltar, inclusive após o squash e a exclusão da branch:

```bash
git remote -v
git fetch origin "$base" "refs/pull/${numero_pr}/head"
git switch --detach "$head"
git rev-parse HEAD "$base"
git status --short
python3 verificar.py pr "$base" "$head"
```

Preencha `numero_pr`, `base` e `head` com os valores do PR. Confira os
dois SHAs na ordem head e base e a saída vazia do status. Se o comando
original usava `origin/main HEAD`, passe os SHAs registrados no lugar
dessas referências. Preserve o perfil e as opções, como `--colecoes` e
`--espelho-providers`, ajustando os caminhos para as dependências
equivalentes no novo ambiente. Registre o tempo de execução, a seleção,
o resultado e as diferenças de ambiente. Em caso de nova tentativa,
registre o motivo e o tempo até o primeiro resultado útil.

## Dependências

Referência para reprodução em Linux: Git, Python **3.14.8**, OpenTofu
**1.13.10**, Ansible **14.5.0** (core **2.21.5**, com PyYAML **6.0.3**),
`artis3n.tailscale` **1.2.1** e systemd (`systemctl`). O pacote Ansible
inclui as coleções citadas pelos playbooks. A coleção adicional é procurada
em `~/.ansible/collections`, com alternativa explícita em
`--colecoes /caminho/collections`. O diretório deve conter
`ansible_collections/artis3n/tailscale`. Só com `--go`, Podman sem
root **6.2.1**. Confira as versões antes do ensaio e registre diferenças
no PR.

Para usar apenas providers disponíveis num espelho local:

```bash
python3 verificar.py completo origin/main HEAD --espelho-providers /caminho/espelho
```

O espelho deve ter a estrutura de um
[filesystem mirror do OpenTofu](https://opentofu.org/docs/cli/config/config-file/#provider-installation),
com os providers sob `registry.opentofu.org/`, o registry do lock: uma
árvore em `registry.terraform.io/` não serve.
Se faltar uma versão do lock, a inicialização falha. O root Proxmox
recebe uma chave pública fictícia no diretório temporário. O ambiente
descarta configurações e variáveis da sessão, incluindo credenciais e
inventário operacional. A exceção é o proxy: `HTTP_PROXY`, `HTTPS_PROXY` e
`NO_PROXY` (maiúsculas ou minúsculas), se existirem, chegam aos comandos do
OpenTofu, porque o `init` baixa os providers. O Ansible e o Go não os
recebem. O teste Forgejo precisa
conseguir abrir um socket em `127.0.0.1`. Se o ambiente negar a abertura
desse socket, registre a limitação e repita onde o loopback local seja
permitido.

Integração DNS por namespaces, consultas a provedores reais e operações em
máquinas têm procedimentos no [guia DNS](../ansible/docs/lxc-dns.md#testes-locais).
Registre a execução pelo [contrato de evidências](fluxo-de-mudanca.md).

## Go da entrega-matrix

A CI não tem socket de container (ADR 0027), então o check do Go é opt-in
([ADR 0051](decisoes/0051-go-da-entrega-matrix-conferido-fora-da-ci.md)).
Quando a seleção mostrar `Go (entrega-matrix): NÃO EXECUTADO`, repita na
sua máquina:

```bash
python3 verificar.py pr origin/main HEAD --go
```

Precisa de Podman sem root e de saída HTTPS para o Docker Hub e o
`proxy.golang.org`. A primeira fase baixa a imagem do role
(`observabilidade_entrega_matrix_imagem_go`), se faltar, e os módulos do
`go.sum` para o diretório temporário. A segunda roda os checks com
`--network=none` e `GOPROXY=off`. É a exceção ao ambiente descartável dos
outros checks: o Podman recebe o `HOME` e os `XDG_*` da sua sessão, e com
eles lê a config de containers do usuário (`~/.config/containers/`) e as
credenciais de registry do `auth.json`. Uma rede, volume ou `env` padrão
definido lá muda o check sem aparecer na saída. Confira na saída `all modules verified`
e o fim `Verificações selecionadas concluídas.`; registre no PR a versão do
Podman e o `go version` impressos. A imagem fica no armazenamento do Podman
(`podman image rm` a remove). O build com cgo e o link estático só são
conferidos no `docker_image_build`, na aplicação.
