#!/usr/bin/env python3
"""Executa verificações locais sobre o conteúdo de um commit."""

import argparse
import json
import os
from pathlib import Path
import re
import shlex
import subprocess
import sys
import tarfile
import tempfile

REPO = Path(__file__).resolve().parent
TAILNET = re.compile(r"(?<![\w-])[a-zA-Z0-9-]+\.ts\.net\b", re.IGNORECASE)
IP_TAILSCALE = re.compile(r"\b100\.(?:6[4-9]|[7-9]\d|1[01]\d|12[0-7])\.\d+\.\d+\b")
IPS_GENERICOS = {"100.64.0.0", "100.100.100.100", "100.127.255.255"}

FIXTURES_DNS = {"b/ansible/roles/lxc_dns/tests/integracao.py"}
ROOTS = {Path("terraform"), Path("terraform/hetzner")}
MODULO_LXC = Path("terraform/modules/lxc")
# Código Go que vai para a máquina dentro de um role (ADR 0051). A imagem do
# build vem do role, com a tag que o LXC usa no docker_image_build.
ENTREGA_MATRIX = Path("ansible/roles/observabilidade/files/entrega-matrix")
DEFAULTS_OBSERVABILIDADE = Path("ansible/roles/observabilidade/defaults/main.yml")
VARIAVEL_IMAGEM_GO = "observabilidade_entrega_matrix_imagem_go"
LIBOLM = "maunium.net/go/mautrix/crypto/libolm"
CHAVE_PUBLICA_FICTICIA = (
    "ssh-ed25519 AAAAC3NzaC1lZDI1NTE5AAAAIE2KoaFI8P7vBpDODBgikCziATYb8eyH1rXXicOIQWnY verificacao-local"
)


def git(*args):
    return subprocess.check_output(["git", "-C", REPO, *args])


def tem_valor_privado(texto, dominios_ficticios=()):
    texto = texto.replace("100.64.0.0/10", "")
    dominios = set(TAILNET.findall(texto.lower())) - set(dominios_ficticios)
    return bool(dominios or set(IP_TAILSCALE.findall(texto)) - IPS_GENERICOS)


def conferir_privacidade(base, head=None):
    """Sem head, compara a base com a árvore de trabalho (arquivos rastreados).

    Com head, confere o diff, a mensagem e a autoria de cada commit de
    base..head, e não só o resultado: o push publica o histórico, então o valor
    posto num commit e tirado no seguinte já vazou, mesmo com squash merge.
    Merge é comparado com o primeiro pai, e por isso o resultado também é
    conferido: um merge que mantém o valor que a base já tirou não acrescenta
    linha nenhuma em relação a esse pai.
    """
    if head is None:
        conferir_diff(base)
        return
    erros = []
    for commit in git("rev-list", "--reverse", f"{base}..{head}", "--").decode().split():
        # Só o SHA identifica o commit: a mensagem pode trazer o valor, e o log
        # da CI é público. A autoria entra porque, sem user.email, o git monta
        # o e-mail com o nome completo da máquina.
        textos = git("show", "-s", "--format=%an%n%ae%n%cn%n%ce%n%B", commit, "--")
        if tem_valor_privado(textos.decode(errors="replace")):
            erros.append(f"commit {commit[:12]}: Possível valor privado na mensagem ou na autoria")
        try:
            conferir_diff(f"{commit}^", commit)
        except ValueError as erro:
            erros.append(f"commit {commit[:12]}: {erro}")
    try:
        conferir_diff(git("merge-base", base, head).decode().strip(), head)
    except ValueError as erro:
        erros.append(f"resultado da branch: {erro}")
    if erros:
        raise ValueError("\n".join(erros))


def conferir_diff(base, head=None):
    arquivo = ""
    suspeitos = set()
    revisoes = [base] if head is None else [base, head]
    patch = git(
        "diff", "--no-ext-diff", "--no-textconv", "--no-renames", "--no-color",
        "--src-prefix=a/", "--dst-prefix=b/", "-U0", *revisoes, "--",
    )
    em_bloco = False
    for linha in patch.decode(errors="replace").splitlines():
        if linha.startswith("diff --git "):
            em_bloco = False
        elif linha.startswith("+++ ") and not em_bloco:
            arquivo = linha[4:].removesuffix("\t")
        elif linha.startswith("@@ "):
            em_bloco = True
        elif em_bloco and linha.startswith("+"):
            ficticios = {"test-tailnet" + ".ts.net"} if arquivo in FIXTURES_DNS else ()
            if tem_valor_privado(linha[1:], ficticios):
                suspeitos.add(arquivo)
    if suspeitos:
        raise ValueError("Possível valor privado em " + ", ".join(sorted(suspeitos)))
    # Roda aqui, e não só no perfil pr, para o hook barrar antes do push.
    nomes = git("diff", "--name-only", "--no-renames", "--diff-filter=d", "-z", *revisoes, "--")
    for nome in (os.fsdecode(n) for n in nomes.split(b"\0") if n):
        if nome.endswith(".sops.yaml") and Path(nome).name != ".sops.yaml":
            texto = (REPO / nome).read_text() if head is None else git("show", f"{head}:{nome}").decode()
            conferir_sops(nome, texto)


def executar(comando, pasta, ambiente):
    print(f"[{pasta}] {shlex.join(map(str, comando))}", flush=True)
    subprocess.run(comando, cwd=pasta, env=ambiente, check=True)


def terraform(copia, roots, formatar, ambiente, espelho):
    if not roots and not formatar:
        return

    config = Path(ambiente["HOME"]) / "terraform.rc"
    if espelho:
        config.write_text(
            "provider_installation {\n"
            f"  filesystem_mirror {{ path = {json.dumps(str(espelho))} }}\n"
            "}\n"
        )
    else:
        config.touch()
    ambiente = {**ambiente, "TF_CLI_CONFIG_FILE": str(config), "TF_IN_AUTOMATION": "1"}
    # O init baixa os providers. No sandbox do agente, a rede só libera o
    # registry pelo proxy; sem proxy no ambiente, nada é repassado.
    for nome in ("HTTP_PROXY", "HTTPS_PROXY", "NO_PROXY"):
        for chave in (nome, nome.lower()):
            if chave in os.environ:
                ambiente[chave] = os.environ[chave]
    executar(["tofu", "version"], copia, ambiente)
    for pasta in sorted(formatar):
        executar(["tofu", "fmt", "-check", "-diff", "-no-color"], copia / pasta, ambiente)
    for pasta in sorted(roots):
        executar(
            ["tofu", "init", "-backend=false", "-input=false", "-lockfile=readonly", "-no-color"],
            copia / pasta, ambiente,
        )
        executar(["tofu", "validate", "-no-color"], copia / pasta, ambiente)


def ambiente_ansible(ambiente, temporario, pasta, colecoes):
    config = temporario / "ansible.cfg"
    config.write_text("[defaults]\n")
    return {
        **ambiente,
        "ANSIBLE_CONFIG": str(config),
        "ANSIBLE_ROLES_PATH": str(pasta / "roles"),
        "ANSIBLE_COLLECTIONS_PATH": str(colecoes),
        "ANSIBLE_LOCAL_TEMP": str(temporario / "ansible-local"),
        "ANSIBLE_REMOTE_TEMP": str(temporario / "ansible-remote"),
        "ANSIBLE_INVENTORY_ENABLED": "host_list",
        "ANSIBLE_NOCOLOR": "1",
    }


def sintaxe(pasta, playbooks, ambiente):
    executar(["ansible-playbook", "--version"], pasta, ambiente)
    comando = ["ansible-playbook", "-i", "localhost,", "--syntax-check"]
    # O inventário local não contém os grupos de produção declarados nos playbooks.
    ambiente = {**ambiente, "ANSIBLE_HOST_PATTERN_MISMATCH": "ignore"}
    for playbook in sorted(playbooks):
        executar([*comando, playbook], pasta, ambiente)


def imagem_go(copia):
    defaults = (copia / DEFAULTS_OBSERVABILIDADE).read_text()
    achado = re.search(rf'^{VARIAVEL_IMAGEM_GO}:\s*"?([^"\s]+)"?\s*$', defaults, re.MULTILINE)
    if not achado:
        raise ValueError(f"{VARIAVEL_IMAGEM_GO} não encontrada em {DEFAULTS_OBSERVABILIDADE}")
    imagem = achado.group(1)
    # O Docker do LXC completa o nome curto com o Docker Hub; o Podman
    # perguntaria ou recusaria, então o nome vai completo.
    if "/" not in imagem:
        imagem = "docker.io/library/" + imagem
    elif "." not in imagem.split("/", 1)[0]:
        imagem = "docker.io/" + imagem
    return imagem


def go(copia, temporario):
    """Confere a entrega-matrix num container do Go, em duas fases (ADR 0051)."""
    imagem = imagem_go(copia)
    fonte = (copia / ENTREGA_MATRIX).resolve()
    modulos = temporario / "go-modulos"
    modulos.mkdir()
    # O Podman sem root guarda as imagens no HOME do usuário e precisa do
    # diretório de runtime da sessão; o HOME temporário dos outros checks
    # baixaria a imagem a cada execução.
    ambiente = {
        chave: os.environ[chave]
        for chave in ("PATH", "HOME", "XDG_RUNTIME_DIR", "XDG_CONFIG_HOME", "XDG_DATA_HOME")
        if chave in os.environ
    }
    base = [
        "podman", "run", "--rm",
        "--volume", f"{fonte}:/src:ro", "--workdir", "/src",
        # Toolchain da imagem, nunca baixar outra pelo go.mod.
        "--env", "GOTOOLCHAIN=local", "--env", "GOCACHE=/tmp/go-build",
    ]
    executar(["podman", "--version"], fonte, ambiente)

    # Fase 1, com rede: a imagem (se faltar) e os módulos do go.sum.
    # -modcacherw deixa o cache apagável junto com o diretório temporário.
    executar([
        *base, "--pull=missing",
        "--volume", f"{modulos}:/go/pkg/mod",
        "--env", "GOFLAGS=-mod=readonly -modcacherw",
        imagem, "go", "mod", "download",
    ], fonte, ambiente)

    # Fase 2, sem rede e com os módulos só para leitura: o que roda aqui
    # não consegue baixar nem trocar dependência.
    offline = [
        *base, "--pull=never", "--network=none",
        "--volume", f"{modulos}:/go/pkg/mod:ro",
        "--env", "GOFLAGS=-mod=readonly", "--env", "GOPROXY=off",
        imagem, "sh", "-euc",
    ]
    executar([*offline, "go version"], fonte, ambiente)
    executar([*offline, 'f=$(gofmt -l .); [ -z "$f" ] || { echo "gofmt: $f" >&2; exit 1; }'],
             fonte, ambiente)
    # A imagem não tem gcc (o Dockerfile instala antes do build). Sem cgo, o
    # go-sqlite3 compila o stub; o main.go é checado inteiro do mesmo jeito.
    executar([*offline, "CGO_ENABLED=0 go vet -tags goolm ."], fonte, ambiente)
    executar([*offline, "go mod verify"], fonte, ambiente)
    # A mesma trava do Dockerfile, com cgo ligado como no build: go list não
    # compila, então não precisa do gcc.
    executar([*offline, (
        "d=$(CGO_ENABLED=1 go list -deps -tags goolm .); "
        f"if printf '%s\\n' \"$d\" | grep -qx '{LIBOLM}'; then "
        "echo 'crypto/libolm nas dependências: confira a tag goolm' >&2; exit 1; fi"
    )], fonte, ambiente)


def conferir_sops(nome, texto):
    """Recusa um *.sops.yaml com valor em texto puro (ADR 0052).

    O sops grava cada valor como ENC[...] e o bloco sops: no fim. Um arquivo
    salvo depois de um sops -d, ou com linha escrita à mão, publicaria os
    segredos no repo público.
    """
    linhas = texto.splitlines()
    if "sops:" not in linhas:
        raise ValueError(f"{nome}: sem o bloco sops:, o arquivo não foi cifrado pelo sops")
    depois_do_bloco = False
    for numero, linha in enumerate(linhas, 1):
        if linha == "sops:":
            depois_do_bloco = True
            continue
        conteudo = linha.strip()
        if not conteudo or conteudo == "---":
            continue
        if conteudo.startswith("#"):
            # O sops cifra os comentários também (#ENC[...]); um em claro
            # antes do bloco foi escrito à mão e pode carregar um valor.
            if not depois_do_bloco and not conteudo.startswith("#ENC["):
                raise ValueError(f"{nome}:{numero}: comentário em texto puro fora do bloco sops:")
            continue
        if depois_do_bloco:
            # Dentro do bloco tudo é indentado; uma chave de topo depois
            # dele foi acrescentada à mão e não está cifrada.
            if not linha[0].isspace():
                raise ValueError(f"{nome}:{numero}: chave depois do bloco sops:, fora da cifra")
            continue
        if conteudo.startswith("- "):
            conteudo = conteudo[2:]
        _, separador, valor = conteudo.partition(": ")
        if not separador:
            if conteudo.endswith(":"):
                continue  # abre um mapa ou uma lista
            valor = conteudo
        # Vazio não tem o que cifrar: o sops grava "", [] e {} como estão.
        if not valor.startswith("ENC[") and valor not in {'""', "''", "[]", "{}"}:
            raise ValueError(f"{nome}:{numero}: valor em texto puro fora do bloco sops:")


# A camada da trava do sops que fica no infra (ADR 0059): sem o plugin
# nextlevelcode ativo, é a única.
DENY_DO_SOPS = ("Bash(sops:*)", "Bash(/usr/bin/sops:*)", "Bash(age -d:*)",
                "Bash(age --decrypt:*)", "Read(~/.config/sops/**)", "Edit(~/.config/sops/**)")


def conferir_deny(copia):
    """Recusa um .claude/settings.json que perdeu uma regra deny do sops."""
    settings = json.loads((copia / ".claude/settings.json").read_text())
    deny = set(settings.get("permissions", {}).get("deny", []))
    faltam = [regra for regra in DENY_DO_SOPS if regra not in deny]
    if faltam:
        raise ValueError(".claude/settings.json sem a regra deny: " + ", ".join(faltam))


def verificar(copia, caminhos, args, temporario, ambiente):
    roots = set()
    conferir_ansible = False
    conferir_go = False
    if args.perfil == "completo" or Path("verificar.py") in caminhos:
        roots.update(ROOTS)
        conferir_ansible = True
        conferir_go = True
    if args.perfil == "completo" or {Path("verificar.py"), Path(".claude/settings.json")} & set(caminhos):
        conferir_deny(copia)
        print("Regras deny do sops: presentes", flush=True)

    for caminho in caminhos:
        # Markdown dentro de files/ ou templates/ de um role vai para a
        # máquina (o prompt do investigador): é código, não documentação.
        if caminho.suffix == ".md" and caminho.is_relative_to("ansible/roles") \
                and {"files", "templates"} & set(caminho.parts):
            conferir_ansible = True
            continue
        # A config dos agentes vem antes do desvio do Markdown: ali o .md é
        # instrução de agente (AGENTS.md, "só documental"), não documentação.
        # O hook que barra o sops e as regressões dele moram no plugin do
        # claude-config (ADR 0059); o que sobra aqui não tem teste.
        agente = {".claude": "Claude Code", ".codex": "Codex", ".opencode": "OpenCode"}.get(caminho.parts[0])
        if agente:
            print(f"Revisão manual da config do {agente}: {caminho}")
            continue
        if caminho.suffix == ".md" or caminho.name == ".gitignore" or caminho == Path("verificar.py"):
            continue
        if caminho == Path(".sops.yaml"):
            print(f"Revisão manual das chaves age do SOPS: {caminho}")
            continue
        if caminho.is_relative_to(".forgejo/workflows"):
            roots.update(ROOTS)
            conferir_ansible = True
        elif caminho == Path("ansible/vars/rede-runner.yml"):
            roots.add(Path("terraform"))
            conferir_ansible = True
        elif caminho.is_relative_to("terraform/hetzner"):
            roots.add(Path("terraform/hetzner"))
        elif caminho.parent == Path("terraform") or caminho.is_relative_to(MODULO_LXC):
            roots.add(Path("terraform"))
        elif caminho.is_relative_to("ansible/tailscale"):
            print(f"Revisão manual da política Tailscale: {caminho}")
        elif caminho.is_relative_to(ENTREGA_MATRIX):
            # O Ansible não lê esses arquivos: só o docker_image_build no LXC.
            conferir_go = True
        elif caminho == DEFAULTS_OBSERVABILIDADE:
            # Tem a tag da imagem do Go, além das variáveis do role.
            conferir_ansible = True
            conferir_go = True
        elif caminho.is_relative_to("ansible"):
            conferir_ansible = True
        else:
            raise ValueError(f"Caminho sem regra de seleção: {caminho}")

    print("Terraform:", ", ".join(map(str, sorted(roots))) or "sem roots selecionados", flush=True)
    print("Ansible:", "sintaxe e regressões locais" if conferir_ansible else "sem alteração", flush=True)
    if not conferir_go:
        print("Go (entrega-matrix): sem alteração", flush=True)
    elif args.go:
        print("Go (entrega-matrix): gofmt, vet, mod verify e trava da libolm, no Podman", flush=True)
    else:
        # A CI não tem socket de container (ADR 0027): o check é opt-in.
        print("Go (entrega-matrix): NÃO EXECUTADO, selecionado mas sem --go; "
              "registre no PR ou repita com --go", flush=True)
    if conferir_ansible:
        pasta = copia / "ansible"
        env = ambiente_ansible(ambiente, temporario, pasta, args.colecoes.resolve())
        playbooks = [Path("site.yml")]
        playbooks.extend(
            p.relative_to(pasta) for p in (pasta / "playbooks").iterdir()
            if p.is_file() and p.suffix in {".yml", ".yaml"}
        )
        sintaxe(pasta, playbooks, env)
        executar(["systemctl", "--version"], pasta, env)
        executar([sys.executable, "roles/lxc_dns/tests/test_estado.py", "-v"], pasta, env)
        executar([sys.executable, "roles/forgejo_repositorios/tests/test_api.py", "-v"], pasta, env)
        executar([sys.executable, "roles/hermes/tests/test_tarefas.py", "-v"], pasta, env)
        executar([sys.executable, "roles/observabilidade/tests/test_investigador.py", "-v"], pasta, env)
        # A conta no promtool pede container: opt-in, por PROMTOOL (ADR 0027).
        executar([sys.executable, "roles/observabilidade/tests/test_slos.py", "-v"], pasta, env)
        executar([sys.executable, "roles/mailserver/tests/test_contas.py", "-v"], pasta, env)
        executar([sys.executable, "roles/mailserver/tests/test_migracao_dns.py", "-v"], pasta, env)
        executar([sys.executable, "roles/uptime_kuma/tests/test_cobertura.py", "-v"], pasta, env)
        executar(
            ["ansible-playbook", "-i", "localhost,", "-c", "local", "roles/adguard_dns/tests/test.yml"],
            pasta, env,
        )
        executar(
            ["ansible-playbook", "-i", "localhost,", "-c", "local", "roles/docker_daemon/tests/test.yml"],
            pasta, env,
        )
        executar(
            ["ansible-playbook", "-i", "localhost,", "-c", "local", "roles/tailscale_sem_snat/tests/test.yml"],
            pasta, env,
        )

    formatos = set(roots)
    if Path("terraform") in roots:
        # local.tf lê uma chave pública durante o carregamento do root.
        ssh = Path(ambiente["HOME"]) / ".ssh"
        ssh.mkdir(mode=0o700)
        chave = CHAVE_PUBLICA_FICTICIA + "\n"
        (ssh / "id_ed25519.pub").write_text(chave)
        formatos.add(MODULO_LXC)
    terraform(copia, roots, formatos, ambiente, args.espelho_providers and args.espelho_providers.resolve())
    if conferir_go and args.go:
        go(copia, temporario)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("perfil", choices=["pr", "completo", "privacidade"])
    parser.add_argument("base", help="Revisão de destino do PR")
    parser.add_argument(
        "head", nargs="?",
        help="Revisão proposta, igual ao HEAD do checkout; opcional só em privacidade",
    )
    parser.add_argument("--espelho-providers", type=Path, help="Espelho local exclusivo do Terraform")
    parser.add_argument(
        "--go", action="store_true",
        help="Confere o Go da entrega-matrix no Podman; baixa a imagem e os módulos (ADR 0051)",
    )
    parser.add_argument(
        "--colecoes", type=Path, default=Path.home() / ".ansible/collections",
        help="Diretório pai de ansible_collections para coleções adicionais",
    )
    args = parser.parse_args()

    if args.perfil == "privacidade":
        # Modo leve do hook do Claude Code: só a conferência de valores
        # privados, sem cópia do checkout. Sem head, olha a árvore de trabalho.
        try:
            conferir_privacidade(args.base, args.head)
        except (ValueError, subprocess.CalledProcessError) as erro:
            print(erro, file=sys.stderr)
            return 1
        return 0
    if args.head is None:
        parser.error(f"o perfil {args.perfil} exige head")

    try:
        head = git("rev-parse", "--verify", "--end-of-options", f"{args.head}^{{commit}}").decode().strip()
        base = git("rev-parse", "--verify", "--end-of-options", f"{args.base}^{{commit}}").decode().strip()
        if head != git("rev-parse", "HEAD").decode().strip():
            raise ValueError("A revisão proposta deve estar no HEAD do checkout.")
        if Path(__file__).read_bytes() != git("show", f"{head}:verificar.py"):
            raise ValueError("verificar.py precisa corresponder à versão do HEAD.")
        comum = git("merge-base", base, head).decode().strip()
        print(f"Perfil {args.perfil} | base {base} | head {head} | ancestral comum {comum}", flush=True)
        conferir_privacidade(comum, head)
        alterados = git("diff", "--name-only", "--no-renames", "-z", comum, head, "--")
        caminhos = [Path(os.fsdecode(nome)) for nome in alterados.split(b"\0") if nome]
        if args.espelho_providers and not args.espelho_providers.is_dir():
            raise ValueError("O diretório do espelho de providers não existe.")

        with tempfile.TemporaryDirectory(prefix="verificar-") as diretorio:
            temporario = Path(diretorio)
            copia = temporario / "checkout"
            copia.mkdir()
            print("Verificando cópia exclusiva dos arquivos versionados no head.", flush=True)
            with subprocess.Popen(["git", "-C", REPO, "archive", head], stdout=subprocess.PIPE) as arquivo:
                with tarfile.open(fileobj=arquivo.stdout, mode="r|") as tar:
                    tar.extractall(copia, filter="data")
                if arquivo.wait():
                    raise ValueError("Falha ao extrair o commit.")
            casa = temporario / "home"
            casa.mkdir()
            tmp = temporario / "tmp"
            tmp.mkdir()
            ambiente = {
                "PATH": os.environ["PATH"],
                "HOME": str(casa),
                "TMPDIR": str(tmp),
                "CHECKPOINT_DISABLE": "1",
                "PYTHONDONTWRITEBYTECODE": "1",
            }
            verificar(copia, caminhos, args, temporario, ambiente)
        print("Verificações selecionadas concluídas.")
    except (ValueError, OSError, subprocess.CalledProcessError, tarfile.TarError) as erro:
        print(f"Verificação interrompida. {erro}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
