# 0051. O Go da entrega-matrix é conferido no Podman, fora da CI, com `--go`

- **Status:** Aceita
- **Data:** 2026-12-10

## Contexto

A entrega do relatório pelo Matrix (ADR 0047) é um programa em Go dentro do
role (`ansible/roles/observabilidade/files/entrega-matrix/`), construído no
LXC pelo `docker_image_build` na aplicação. O `verificar.py` tratava esses
arquivos como Ansible: só `--syntax-check`, que não lê nenhum deles. Um
`main.go` que não compila, ou um bump do mautrix-go que traga a `libolm` de
volta, passava no PR e só falhava dentro do LXC de produção (#184).

Conferir o Go pede o toolchain da imagem do role
(`observabilidade_entrega_matrix_imagem_go`) e os módulos do `go.sum`,
baixados da internet. O job da CI roda num container sem socket do Docker
(`container.docker_host: "-"`, ADR 0027), e a imagem de ferramentas dele
não tem Go.

## Decisão

- **O check é opt-in: `verificar.py pr|completo ... --go`.** A seleção
  marca o Go quando muda `files/entrega-matrix/`, o `defaults/main.yml` do
  role (que tem a tag da imagem) ou o próprio `verificar.py`. Sem `--go`, a
  saída diz `Go (entrega-matrix): NÃO EXECUTADO`, e o PR registra a
  execução local ou a ausência dela.
- **Roda no Podman sem root, em duas fases.** Na primeira, com rede, o
  Podman baixa a imagem se faltar e o `go mod download` preenche um cache de
  módulos no diretório temporário. Na segunda, com `--network=none`,
  `GOPROXY=off`, `GOTOOLCHAIN=local` e o cache e o código só para leitura,
  rodam `gofmt -l`, `go vet -tags goolm`, `go mod verify` e a trava do
  Dockerfile contra a `crypto/libolm`. O que compila e checa não tem como
  baixar nem trocar dependência.
- **A classe é "integração com requisitos especiais"**
  (`docs/fluxo-de-mudanca.md`): baixa a imagem para o armazenamento do
  Podman do usuário e os módulos da internet, o que a classe "local comum"
  não permite.
- **O `go vet` roda com `CGO_ENABLED=0`.** A imagem não tem gcc; o
  Dockerfile instala antes do build. Sem cgo, o `go-sqlite3` compila o stub,
  e o `main.go` é checado inteiro. A trava da `libolm` roda com
  `CGO_ENABLED=1`, como no build: `go list` não compila e não precisa do
  gcc.

## Alternativas descartadas

- **Go na imagem de ferramentas da CI:** exigiria reconstruir e publicar a
  imagem do runner, mais um cache de módulos ou um proxy alcançável pela
  rede do runner. É uma mudança maior que o problema.
- **Só offline, com imagem e cache já presentes (`--pull=never`):**
  continuaria precisando de container, sem chegar à CI, e tiraria de quem
  roda o primeiro preparo, que é justamente o que se esquece.
- **Docker em vez de Podman:** o Podman roda sem root e sem daemon na
  máquina de quem verifica. O build no LXC continua no Docker. Os dois usam
  a mesma imagem com tag exata (ADR 0005).

## Consequências

- PR que toca a entrega-matrix ou a tag da imagem roda `--go` localmente e
  registra o resultado. A CI só mostra que o check foi selecionado.
- O `go build` com cgo e o link estático continuam sendo conferidos só no
  `docker_image_build`, na aplicação.
- Código não Ansible novo dentro de um role (outro programa em `files/`)
  ganha regra de seleção própria no mesmo modelo: container com a imagem do
  role, dependências baixadas numa fase e o check sem rede na outra.
- A imagem do Go fica no armazenamento do Podman do usuário depois da
  primeira execução. Os módulos somem com o diretório temporário.
