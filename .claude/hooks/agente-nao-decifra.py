#!/usr/bin/env python3
"""Hook PreToolUse do Claude Code: o agente não decifra o SOPS (ADR 0056).

A chave age em ~/.config/sops/age/keys.txt abre os segredos sem pedir senha,
para qualquer processo do usuário. O Ansible mascara os valores; o `sops`
não. Este hook recusa, no Bash:

- qualquer chamada do `sops`, com ou sem caminho: depois de `;`, `&&`, `|`,
  quebra de linha ou palavra do shell (`do`, `then`, `!`…); atrás de um
  wrapper (`env`, `sudo`, `timeout`, `xargs`, `find -exec`, `watch`,
  `source`…); dentro de `bash -c`, `eval`, `$(…)`, crase, alias do git,
  `ansible -a`, heredoc que não seja de texto ou texto mandado a um shell
  pelo pipe; ou como argv de um one-liner (`["sops", …]`,
  `system("sops …")`). Nenhum uso do `sops` é do agente: ver, mudar e
  recifrar são passos do usuário (docs/segredos.md). Vale o mesmo para o
  `terraform/chave-do-state.sh`, que imprime a passphrase do state;
- `age -d`/`--decrypt`;
- todo comando que cite a chave (`.config/sops`, `sops/age`, `SOPS_AGE_*`),
  busca inclusive, menos `git commit`/`tag` e `gt pr`/`issue`, cujos
  argumentos são texto.

Texto que o shell não executa fica livre: busca do nome
(`grep -rn 'sops -d'`), mensagem de commit, aspas simples e heredoc para
`cat`, `tee`, `git` e `gt` (`gt pr create -F - <<'EOF'`).

É uma trava contra engano, não contra um agente hostil: código que monta o
nome do binário ou o caminho da chave em tempo de execução passa. Os limites
estão no ADR 0056. A regra `deny` do `.claude/settings.json` cobre o mesmo
`sops` pelo prefixo e a ferramenta Read na pasta da chave.

Contrato: JSON no stdin. Saída 0 libera; saída 2 bloqueia e o stderr volta
ao modelo como motivo. Entrada que não é um comando Bash libera, e uma falha
do próprio hook também (o Claude Code roda o comando): a `deny` continua
valendo. As regressões estão no agente-nao-decifra_teste.py, que o
verificar.py roda quando algo em .claude/hooks/ muda.
"""

import json
import os
import re
import shlex
import sys

# O que imprime segredo decifrado: o sops e o script que entrega a
# passphrase do state ao OpenTofu (ADR 0055), que só o tofu deve chamar.
BINARIOS = {"sops", "chave-do-state.sh"}

# Cita a chave: o caminho dela ou as variáveis que o sops lê.
RE_CHAVE = re.compile(r"\.config/sops|sops/age|SOPS_AGE_")

# argv de one-liner (python, node, perl): ["sops", …], ('/usr/bin/sops', …),
# system("sops -d …"), spawn('sops'…).
RE_ARGV = re.compile(r"""['"](?:[^'"\s]*/)?sops['"]\s*[,\])]""")
RE_STRING = re.compile(r"""[(,]\s*['"](?:[^'"\s]*/)?sops\s""")

# Último recurso, quando o shlex não entende o comando (aspas
# desbalanceadas): um binário logo depois de início de linha, separador,
# crase ou `$(`, com caminho opcional.
RE_CRU = re.compile(
    r"""(?:^|[;&|(`{]|\$\()\s*"""
    r"""(?:(?:do|then|else|elif|!|sudo|doas|env|exec|command|nohup|time|nice|timeout|xargs|source|\.)\s+(?:-\S+\s+)*)*"""
    r"""(?:[^\s;&|]*/)?(?:sops|chave-do-state\.sh)(?:\s|$)""",
    re.M,
)

# Palavras do shell que vêm antes do comando de verdade.
RESERVADAS = {"!", "if", "then", "else", "elif", "do", "while", "until", "time", "coproc"}
SHELLS = {"sh", "bash", "zsh", "dash", "ksh", "fish", "eval", "ssh"}
# Subcomandos que só gravam texto (mensagem, corpo de PR): o RE_CHAVE não
# olha os argumentos deles.
TEXTO = {
    "git": {"commit", "tag", "notes"},
    "gt": {"pr", "pulls", "issue", "issues", "release", "releases", "label", "milestone"},
}
# Heredoc entre aspas para estes programas é dado; para qualquer outro é
# código, conferido como comando.
CONSUMIDORES_DE_TEXTO = {"cat", "tee", "git", "gt"}
RE_PIPE_INTERPRETE = re.compile(
    r"\|\s*(?:(?:sudo|doas|env|exec|command|nohup|timeout\s+\S+)\s+)*(?:[^\s|;&]*/)?"
    r"(?:sh|bash|zsh|dash|ksh|fish|python3?|node|bun|deno|perl|ruby|php|lua)(?:\s+-\s*)?(?:$|[\s;&|)])",
    re.M,
)

# Wrappers: rodam o comando que vem depois das opções deles. Para cada um,
# as opções que levam valor e quantos posicionais vêm antes do comando.
WRAPPERS = {
    "env": ({"-u", "-C", "--unset", "--chdir"}, 0),
    "sudo": ({"-u", "-g", "-h", "-p", "-C", "-U", "-r", "-t", "-D", "-R"}, 0),
    "doas": ({"-u", "-C"}, 0),
    "command": (set(), 0),
    "builtin": (set(), 0),
    "exec": ({"-a"}, 0),
    "nohup": (set(), 0),
    "time": ({"-f", "-o"}, 0),
    "nice": ({"-n"}, 0),
    "ionice": ({"-c", "-n", "-p"}, 0),
    "timeout": ({"-s", "-k", "--signal", "--kill-after"}, 1),
    "stdbuf": ({"-i", "-o", "-e"}, 0),
    "xargs": ({"-I", "-n", "-P", "-L", "-d", "-E", "-s", "-a", "--max-args",
               "--max-procs", "--delimiter", "--arg-file"}, 0),
    "watch": ({"-n", "--interval", "-q"}, 0),
    "strace": ({"-o", "-e", "-p", "-s", "-u"}, 0),
    "ltrace": ({"-o", "-e", "-p", "-s", "-u"}, 0),
    "unbuffer": (set(), 0),
    "setsid": (set(), 0),
    "chronic": (set(), 0),
    "flock": ({"-w", "-E", "--timeout", "--conflict-exit-code"}, 1),
    "su": ({"-s", "-g", "-G", "--shell"}, 1),
    "runuser": ({"-u", "-g", "-G", "-s", "--user", "--shell"}, 0),
    "script": ({"-t", "-T", "-I", "-O", "-B", "-E", "-m"}, 0),
    "parallel": ({"-j", "-S", "--jobs"}, 0),
    "source": (set(), 0),
    ".": (set(), 0),
}
# Opções de wrapper que recebem o comando como uma string só.
OPCOES_COMANDO = {
    "su": {"-c", "--command"},
    "runuser": {"-c", "--command"},
    "flock": {"-c", "--command"},
    "script": {"-c", "--command"},
    "env": {"-S", "--split-string"},
}
# Wrappers que não sei separar das opções: qualquer palavra conta.
OPACOS = {"bwrap", "firejail", "systemd-run", "unshare", "nsenter", "chroot"}

SEPARADORES = set(";&|(){}")
RE_ATRIBUICAO = re.compile(r"^[A-Za-z_][A-Za-z0-9_]*=")
RE_HEREDOC = re.compile(r"<<-?\s*(?:(['\"])([^'\"\s]+)\1|\\([\w.-]+)|([\w.-]+))")


def nome(palavra):
    return os.path.basename(palavra.strip("'\"`"))


def cabeca_da_linha(linha):
    """Primeiro programa do último comando simples antes do `<<`."""
    trecho = re.split(r"[;&|(]|\$\(", linha)[-1]
    for palavra in trecho.split():
        if palavra in RESERVADAS or RE_ATRIBUICAO.match(palavra):
            continue
        return nome(palavra)
    return ""


def separar_heredocs(texto):
    """Tira o corpo dos heredocs do comando.

    Devolve o comando sem os corpos, os corpos que são código e os de dados
    que o bash expande (`<<EOF` sem aspas, onde `$(…)` roda). Só é dado o
    heredoc para um consumidor de texto (`cat`, `tee`, `git`, `gt`) que não
    segue por pipe para um shell ou intérprete.
    """
    linhas = texto.split("\n")
    fora, codigo, expandidos = [], [], []
    i = 0
    while i < len(linhas):
        linha = linhas[i]
        fora.append(linha)
        i += 1
        for m in RE_HEREDOC.finditer(linha):
            delimitador = m.group(2) or m.group(3) or m.group(4)
            fim = next((j for j in range(i, len(linhas)) if linhas[j].strip() == delimitador), None)
            if fim is None:
                continue  # `<<` entre aspas ou em aritmética: não é heredoc
            corpo = "\n".join(linhas[i:fim])
            fora.extend([""] * (fim + 1 - i))  # mantém a contagem de linhas
            i = fim + 1
            dado = (
                cabeca_da_linha(linha[: m.start()]) in CONSUMIDORES_DE_TEXTO
                and not RE_PIPE_INTERPRETE.search(linha[m.end():])
            )
            if not dado:
                codigo.append(corpo)
            elif m.group(4):
                expandidos.append(corpo)
    return "\n".join(fora), codigo, expandidos


def substituicoes(texto, aspas=True):
    """Miolo de cada `$(…)` e crase que o bash executa: fora de aspas
    simples, inclusive dentro de aspas duplas. Com `aspas=False` (corpo de
    heredoc sem aspas) a aspa simples é texto e não esconde nada."""
    achados, i, simples, duplas = [], 0, False, False
    while i < len(texto):
        c = texto[i]
        if simples:
            simples = c != "'"
        elif c == "\\":
            i += 1
        elif c == "'" and aspas and not duplas:
            simples = True
        elif c == '"' and aspas:
            duplas = not duplas
        elif c == "`":
            fim = texto.find("`", i + 1)
            if fim < 0:
                break
            achados.append(texto[i + 1:fim])
            i = fim
        elif texto.startswith("$(", i):
            nivel, j = 1, i + 2
            while j < len(texto) and nivel:
                nivel += {"(": 1, ")": -1}.get(texto[j], 0)
                j += 1
            achados.append(texto[i + 2:j - 1])
            i = j - 1
        i += 1
    return achados




def comandos_simples(texto):
    # Linha que começa com `#` é comentário; quebra de linha separa comandos
    # (dentro de aspas o `;` continua literal); crase vira separador.
    linhas = [l for l in texto.split("\n") if not l.lstrip().startswith("#")]
    texto = " ;\n".join(linhas).replace("`", " ; ")
    lexer = shlex.shlex(texto, posix=True, punctuation_chars=";&|(){}")
    lexer.whitespace_split = True
    lexer.commenters = ""
    atual = []
    for palavra in lexer:
        if set(palavra) <= SEPARADORES:
            if atual:
                yield atual
            atual = []
        else:
            atual.append(palavra)
    if atual:
        yield atual


def analisar(palavras, profundidade):
    """Motivo para barrar um comando simples (lista de palavras), ou None."""
    if profundidade > 6:
        return None
    i = 0
    while i < len(palavras) and (palavras[i] in RESERVADAS or RE_ATRIBUICAO.match(palavras[i])):
        i += 1
    if i >= len(palavras):
        return None
    cabeca, resto = nome(palavras[i]), palavras[i + 1:]

    texto_so = TEXTO.get(cabeca, set()) & set(resto[:4])
    if not texto_so and any(RE_CHAVE.search(p) for p in palavras):
        return "cita a chave age"
    if cabeca in BINARIOS:
        return "chamada do " + cabeca
    if cabeca == "age" and any(p in ("-d", "--decrypt", "-decrypt") for p in resto):
        return "age --decrypt"
    if cabeca in SHELLS:
        for p in resto:
            achado = motivo(p, profundidade + 1)
            if achado:
                return f"{achado} dentro de {cabeca}"
    if cabeca == "git":
        for p in resto:
            alias = re.match(r"alias\.[^=]+=!(.*)", p, re.S)
            achado = alias and motivo(alias.group(1), profundidade + 1)
            if achado:
                return f"{achado} num alias do git"
    if cabeca in ("ansible", "ansible-console"):
        for j, p in enumerate(resto[:-1]):
            if p in ("-a", "--args"):
                achado = motivo(resto[j + 1], profundidade + 1)
                if achado:
                    return f"{achado} no ansible -a"
    if cabeca == "find":
        for j, p in enumerate(resto):
            if p in ("-exec", "-execdir", "-ok", "-okdir"):
                achado = analisar(resto[j + 1:], profundidade + 1)
                if achado:
                    return f"{achado} no find {p}"
    if cabeca in OPACOS:
        alvo = next((nome(p) for p in resto if nome(p) in BINARIOS), None)
        if alvo:
            return f"chamada do {alvo} atrás de {cabeca}"
    if cabeca in WRAPPERS:
        if cabeca == "command" and any(p in ("-v", "-V") for p in resto):
            return None  # só procura o comando, não roda
        com_valor, posicionais = WRAPPERS[cabeca]
        j = 0
        while j < len(resto):
            p = resto[j]
            if p in OPCOES_COMANDO.get(cabeca, ()) and j + 1 < len(resto):
                achado = motivo(resto[j + 1], profundidade + 1)
                if achado:
                    return f"{achado} atrás de {cabeca}"
                j += 2
            elif p in com_valor:
                j += 2
            elif p.startswith("-") or RE_ATRIBUICAO.match(p):
                j += 1
            elif posicionais:
                posicionais -= 1
                j += 1
            else:
                break
        comando = resto[j:]
        achado = analisar(comando, profundidade + 1)
        # `watch 'sops -d x'`, `parallel 'sops -d {}' ::: …`: o comando
        # chega como uma string só.
        if not achado and comando and " " in comando[0]:
            achado = motivo(comando[0], profundidade + 1)
        if achado:
            return f"{achado} atrás de {cabeca}"
    return None


def motivo(texto, profundidade=0):
    if profundidade > 6:
        return None
    # `\` no fim da linha junta as duas, como no bash.
    texto = texto.replace("\\\n", "")
    texto, codigo, expandidos = separar_heredocs(texto)

    for corpo in codigo:
        if RE_CHAVE.search(corpo):
            return "cita a chave age num heredoc"
        if RE_ARGV.search(corpo) or RE_STRING.search(corpo):
            return "sops como argv num heredoc"
        achado = motivo(corpo, profundidade + 1)
        if achado:
            return achado + " num heredoc"
    for corpo in expandidos:
        for miolo in substituicoes(corpo, aspas=False):
            achado = motivo(miolo, profundidade + 1)
            if achado:
                return achado + " numa substituição"

    for miolo in substituicoes(texto):
        achado = motivo(miolo, profundidade + 1)
        if achado:
            return achado + " numa substituição"

    if RE_ARGV.search(texto) or RE_STRING.search(texto):
        return "sops como argv de outro programa"

    try:
        simples = list(comandos_simples(texto))
    except ValueError:
        try:
            # Apóstrofo num comentário final (`# don't`) desbalanceia as aspas.
            simples = list(comandos_simples(re.sub(r"(^|\s)#[^\n]*", r"\1", texto)))
        except ValueError:
            if RE_CRU.search(texto):
                return "chamada do sops"
            return "cita a chave age" if RE_CHAVE.search(texto) else None

    for palavras in simples:
        achado = analisar(palavras, profundidade)
        if achado:
            return achado
    # `echo 'sops -d x' | sh`: o texto entre aspas vira comando do outro lado.
    if RE_PIPE_INTERPRETE.search(texto):
        for palavras in simples:
            for p in palavras:
                achado = " " in p and motivo(p, profundidade + 1)
                if achado:
                    return f"{achado} mandado a um shell pelo pipe"
    return None


def main():
    try:
        entrada = json.load(sys.stdin)
        comando = entrada.get("tool_input", {}).get("command") or ""
    except (ValueError, AttributeError):
        return 0
    if not isinstance(comando, str) or not comando:
        return 0

    achado = motivo(comando)
    if not achado:
        return 0

    print(
        f"Bloqueado pelo hook agente-nao-decifra ({achado}). A chave age abre os "
        "segredos sem senha, e o sops mostra o valor: ver, mudar ou recifrar um "
        "segredo é passo do usuário (docs/segredos.md, ADR 0056). Use o Ansible, "
        "que mascara, e o grep dos nomes. Para buscar texto, use a ferramenta "
        "Grep; para mensagem ou corpo que citem o sops, grave num arquivo e "
        "passe com -F.",
        file=sys.stderr,
    )
    return 2


if __name__ == "__main__":
    sys.exit(main())
