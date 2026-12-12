#!/usr/bin/env python3
"""Regressões do hook agente-nao-decifra.py (ADR 0056).

Roda o hook como o Claude Code roda, com o JSON no stdin, e confere a saída
de cada comando: 2 bloqueia, 0 libera. Não decifra nada: o hook só lê o
texto do comando. Rode de qualquer pasta:

    python3 .claude/hooks/agente-nao-decifra_teste.py

Sai sem mensagem quando tudo confere.
"""

import json
import subprocess
import sys
from pathlib import Path

HOOK = Path(__file__).with_name("agente-nao-decifra.py")
F = "ansible/inventory/group_vars/all.sops.yaml"

BLOQUEIA = [
    f"sops -d {F}",
    f"sops --decrypt {F}",
    f"sops decrypt {F}",
    f"sops -d --extract '[\"vault_x\"]' {F}",
    f"sops {F}",
    f"EDITOR=cat sops {F}",
    f"sops exec-env {F} env",
    f"sops updatekeys -y {F}",
    f"/usr/bin/sops -d {F}",
    f"cd ansible && sops -d inventory/group_vars/all.sops.yaml",
    f"ls; sops -d {F} | head",
    f"true || sops -d {F}",
    f"(sops -d {F})",
    f"echo \"$(sops -d {F})\"",
    f"echo `sops -d {F}`",
    f"bash -c \"sops -d {F}\"",
    f"sh -c 'cd /tmp && sops -d {F}'",
    f"eval sops -d {F}",
    f"env -i PATH=/usr/bin sops -d {F}",
    f"sudo -u root sops -d {F}",
    f"timeout 5 sops -d {F}",
    f"nice -n 5 /usr/bin/sops -d {F}",
    f"echo {F} | xargs sops -d",
    "find . -name '*.sops.yaml' -exec sops -d {} \\;",
    f"python3 -c 'import subprocess; subprocess.run([\"sops\", \"-d\", \"{F}\"])'",
    f"python3 -c \"import os; os.system('sops -d {F}')\"",
    f"node -e 'require(\"child_process\").execFileSync(\"/usr/bin/sops\", [\"-d\"])'",
    "age -d -i ~/.config/sops/age/keys.txt x.age",
    "age --decrypt -i chave.txt x.age",
    "cat ~/.config/sops/age/keys.txt",
    "cd ~/.config && cat sops/age/keys.txt",
    "SOPS_AGE_KEY_FILE=/tmp/k.txt ansible-playbook site.yml",
    "echo $SOPS_AGE_KEY",
    "./terraform/chave-do-state.sh",
    "bash terraform/chave-do-state.sh | base64 -d",
    "cd terraform && ./chave-do-state.sh",
    # Palavra do shell antes do comando (o laço do docs/segredos.md).
    f'for f in {F} x.sops.yaml; do sops -d "$f" > /dev/null && echo "abre: $f"; done',
    f'for f in {F}; do sops updatekeys -y "$f"; done',
    f"if [ -f {F} ]; then sops -d {F}; fi",
    f"! sops -d {F}",
    f"while true; do sops -d {F}; break; done",
    # Quebra de linha separa comandos.
    f"# confere o arquivo\nsops -d {F}",
    f"ls\nsops -d {F}",
    # Wrapper seguido de shell, ou com o comando como string.
    f"timeout 30 bash -c 'sops -d {F}'",
    f"env bash -c 'sops -d {F}'",
    f"sudo sh -c 'sops -d {F}'",
    f"echo {F} | xargs -I{{}} sh -c 'sops -d {{}}'",
    "find . -name '*.sops.yaml' -exec sh -c 'sops -d \"$1\"' _ {} \\;",
    f"watch 'sops -d {F}'",
    f"watch -n 5 sops -d {F}",
    f"su -c 'sops -d {F}'",
    f"flock /tmp/l -c 'sops -d {F}'",
    f"script -c 'sops -d {F}' /dev/null",
    f"parallel 'sops -d {{}}' ::: {F}",
    # Substituição que o bash roda, mesmo em aspas duplas e heredoc sem aspas.
    f"git commit -m \"Barra `sops -d {F}`\"",
    f"cat <<EOF\n$(sops -d {F})\nEOF",
    # Heredoc lido por shell ou intérprete é código.
    f"bash <<'EOF'\nsops -d {F}\nEOF",
    "python3 - <<'EOF'\nimport os\nprint(open(os.path.expanduser('~/.config/sops/age/keys.txt')).read())\nEOF",
    f"python3 - <<'EOF'\nimport subprocess\nsubprocess.run(['sops', '-d', '{F}'])\nEOF",
    "python3 -c \"print(open('/home/u/.config/sops/age/keys.txt').read())\"",
    # Continuação de linha.
    "find . -name '*.sops.yaml' \\\n  -exec sops -d {} \\;",
    f"bash -c \\\n  'sops -d {F}'",
    # Heredoc atrás de wrapper, ou mandado a um shell pelo pipe.
    f"sudo bash <<'EOF'\nsops -d {F}\nEOF",
    f"timeout 60 bash <<'EOF'\nsops -d {F}\nEOF",
    f"env X=1 python3 - <<'EOF'\nimport subprocess\nsubprocess.run(['sops', '-d', '{F}'])\nEOF",
    f"cat <<'EOF' | bash\nsops -d {F}\nEOF",
    f"echo 'sops -d {F}' | sh",
    # Heredoc sem aspas: o bash roda $(…) mesmo entre aspas simples.
    f"cat > /tmp/n.md <<EOF\nit's '$(sops -d {F})'\nEOF",
    # `<<` que não é heredoc não esconde as linhas seguintes.
    f"echo $((1<<4))\nsops -d {F}",
    f"echo '<<X'\nsops -d {F}",
    # Apóstrofo em comentário final.
    f'for f in {F}; do sops -d "$f"; done  # it\'s',
    f"sudo sops -d {F} # don't",
    # Executores que recebem comando como string.
    "git diff --no-index ~/.config/sops/age/keys.txt /dev/null",
    f"git -c alias.x='!sops -d {F}' x",
    f"ansible localhost -m shell -a 'sops -d {F}'",
    f"sudo -S -u root sops -d {F}",
    ". terraform/chave-do-state.sh",
    "source terraform/chave-do-state.sh",
    # Entrada grande não pode estourar o timeout do hook (o hook liberaria).
    "python3 - <<'EOF'\n" + "x = 'a' + \"b\" + 'c'\n" * 3000 + "import subprocess; subprocess.run(['sops', '-d'])\nEOF",
]

LIBERA = [
    f"grep -n vault_ {F}",
    f"grep -c 'recipient: age1pq1' {F}",
    "grep -rn sops docs/",
    "grep -rn 'sops -d' docs/",
    "rg -e 'sops' AGENTS.md",
    "ls ansible/inventory/group_vars/",
    "cat .sops.yaml",
    "git commit -m 'sops -d bloqueado pelo hook'",
    "gt issue view 195",
    "which sops",
    "pacman -Q sops age",
    "ansible-playbook playbooks/searxng.yml --limit pi --check --diff",
    "tofu plan",
    "python3 verificar.py privacidade HEAD",
    "cat terraform/chave-do-state.sh",
    "age-keygen -o /tmp/descartavel.txt",
    "echo 'it'\"'\"'s fine'",
    # Texto que o shell não executa: aspas simples, mensagem, corpo de PR.
    "git commit -m 'Barra `sops -d` no hook'",
    "git commit -m 'trava em ~/.config/sops e SOPS_AGE_KEY_CMD'",
    "git commit -F /tmp/msg.txt",
    "gt pr create -t 'Barre o sops' -F - <<'EOF'\nO hook barra `sops -d` e a leitura de ~/.config/sops/age.\nfor f in x; do sops -d \"$f\"; done\nEOF",
    "gt pr create -t x --body \"$(cat <<'EOF'\nbarra `sops -d`\nEOF\n)\"",
    "cat > /tmp/nota.md <<'EOF'\nsops -d x.sops.yaml\nEOF",
    # Busca atrás de wrapper: o comando que roda é o grep.
    "git ls-files | xargs grep -l sops",
    "find ansible -exec grep -l sops {} +",
    "find . -name chave-do-state.sh",
    "timeout 60 grep -rn sops .",
    "command -v sops",
    "ls # depois: sops -d x",
    # Delimitador com hífen e heredoc de dados para o tee.
    "gt pr create -t x -F - <<'END-MSG'\nfor f in x; do sops -d \"$f\"; done\nEND-MSG",
    "tee /tmp/n.md <<'EOF' >/dev/null\nsops -d x.sops.yaml\nEOF",
    "cat > /tmp/n.md <<EOF\nsops -d x.sops.yaml, it's text\nEOF",
]


def roda(comando):
    entrada = json.dumps({"tool_name": "Bash", "tool_input": {"command": comando}})
    try:
        return subprocess.run(
            [sys.executable, str(HOOK)], input=entrada, capture_output=True, text=True,
            timeout=10,  # o timeout do hook no settings.json
        ).returncode
    except subprocess.TimeoutExpired:
        return "timeout"


def conferir_settings():
    """O settings.json registra o hook no Bash e mantém as regras deny."""
    settings = json.loads(HOOK.parent.parent.joinpath("settings.json").read_text())
    erros = []
    deny = set(settings.get("permissions", {}).get("deny", []))
    for regra in ("Bash(sops:*)", "Bash(/usr/bin/sops:*)", "Read(~/.config/sops/**)"):
        if regra not in deny:
            erros.append(f"settings.json sem a regra deny {regra}")
    registrado = any(
        grupo.get("matcher") == "Bash" and HOOK.name in h.get("command", "")
        for grupo in settings.get("hooks", {}).get("PreToolUse", [])
        for h in grupo.get("hooks", [])
    )
    if not registrado:
        erros.append(f"settings.json não registra o {HOOK.name} no matcher Bash")
    return erros


def main():
    erros = conferir_settings()
    erros += [f"deveria bloquear: {c[:120]!r}" for c in BLOQUEIA if roda(c) != 2]
    erros += [f"deveria liberar: {c[:120]!r}" for c in LIBERA if roda(c) != 0]
    for erro in erros:
        print(erro)
    return 1 if erros else 0


if __name__ == "__main__":
    sys.exit(main())
