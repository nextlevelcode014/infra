#!/usr/bin/env python3
"""Copia variáveis do vault.yml para o all.sops.yaml (ADR 0052).

Uso, de dentro de ansible/:

    ./mover-para-sops.py vault_x [vault_y ...]
    ./mover-para-sops.py --conferir vault_x [vault_y ...]

O valor nunca aparece na tela nem na lista de processos: sai do
`ansible-vault view` (que pede a senha do vault) e entra no `sops set` pela
entrada padrão. Lista, que o `sops set` recusa, vai pelo `sops edit`, com
este script como editor e o valor por variável de ambiente. Esse caminho
recifra o arquivo inteiro: linhas de outras variáveis podem mudar no diff
sem o valor mudar, e comentários do arquivo se perdem.

Depois de copiar, decifra o arquivo SOPS na memória e compara cada variável
com a do vault, imprimindo só "conferida" ou "DIFERENTE": é essa comparação,
e não o diff, que prova que nada mudou. Com --conferir, só compara.

Só copia, não apaga. Tirar a variável do vault.yml é passo à parte, com
`ansible-vault edit`, depois do `--check --diff` sem mudança
(docs/segredos.md, "Mover um segredo do vault").
"""

import json
import os
import shlex
import subprocess
import sys
from pathlib import Path

import yaml

PASTA = Path(__file__).resolve().parent
VAULT = PASTA / "inventory/group_vars/all/vault.yml"
SOPS = PASTA / "inventory/group_vars/all.sops.yaml"
# Valor a gravar quando o script roda como editor do `sops edit`. Variável de
# ambiente só o próprio usuário lê; argumento aparece na lista de processos.
AMBIENTE_VALOR = "MOVER_PARA_SOPS_VALOR"


def gravar_como_editor(caminho):
    """Papel de $EDITOR: acrescenta a variável ao arquivo decifrado pelo sops."""
    nome, valor = json.loads(os.environ.pop(AMBIENTE_VALOR))
    arquivo = Path(caminho)
    dados = yaml.safe_load(arquivo.read_text()) or {}
    dados[nome] = valor
    # sort_keys=False: reordenar faria o sops recifrar valores que não mudaram.
    arquivo.write_text(yaml.safe_dump(dados, sort_keys=False, allow_unicode=True))


def gravar_lista(nome, valor):
    """O `sops set` recusa lista ("Invalid --set value format"): vai pelo edit."""
    # O sops prefere SOPS_EDITOR a EDITOR: um herdado abriria o editor de
    # verdade com o arquivo inteiro decifrado. Os dois apontam para cá, com
    # aspas para caminho com espaço.
    editor = shlex.join([sys.executable, "-I", str(Path(__file__).resolve()), "--editor"])
    ambiente = {
        **os.environ,
        "EDITOR": editor,
        "SOPS_EDITOR": editor,
        AMBIENTE_VALOR: json.dumps([nome, valor]),
    }
    subprocess.run(["sops", "edit", str(SOPS)], env=ambiente, check=True, cwd=PASTA)


def conferir(nomes, vault):
    """Compara o SOPS com o vault sem mostrar valor; devolve se todas batem."""
    decifrado = subprocess.run(
        ["sops", "--decrypt", "--output-type", "json", str(SOPS)],
        stdout=subprocess.PIPE, check=True, cwd=PASTA,
    ).stdout
    sops = json.loads(decifrado)
    todas = True
    for nome in nomes:
        igual = nome in sops and sops[nome] == vault[nome]
        todas = todas and igual
        print(f"{nome}: {'conferida' if igual else 'DIFERENTE'}")
    return todas


def main(argumentos):
    if argumentos[:1] == ["--editor"]:
        gravar_como_editor(argumentos[1])
        return
    so_conferir = argumentos[:1] == ["--conferir"]
    nomes = argumentos[1:] if so_conferir else argumentos
    if not nomes:
        sys.exit(f"uso: {sys.argv[0]} [--conferir] <variável> [<variável> ...]")
    claro = subprocess.run(
        ["ansible-vault", "view", str(VAULT)],
        stdout=subprocess.PIPE, check=True, cwd=PASTA,
    ).stdout
    try:
        vault = yaml.safe_load(claro)
    except yaml.YAMLError:
        # A mensagem do PyYAML traz um trecho da linha, que pode ser um valor.
        sys.exit("o vault.yml decifrado não é YAML simples (tag !unsafe ou !vault?); mova à mão com sops")
    faltam = [nome for nome in nomes if nome not in vault]
    if faltam:
        sys.exit(f"não estão no vault.yml: {', '.join(faltam)}")

    if so_conferir:
        sys.exit(0 if conferir(nomes, vault) else 1)

    for nome in nomes:
        valor = json.dumps(vault[nome])
        if SOPS.exists() and isinstance(vault[nome], list):
            gravar_lista(nome, vault[nome])
        elif SOPS.exists():
            # O índice vai como JSON para aceitar qualquer nome de chave.
            subprocess.run(
                ["sops", "set", "--value-stdin", str(SOPS), json.dumps([nome])],
                input=valor.encode(), check=True, cwd=PASTA,
            )
        else:
            # Arquivo novo: o --filename-override aplica a regra do .sops.yaml
            # da raiz (os destinatários) a um conteúdo vindo do stdin.
            cifrado = subprocess.run(
                ["sops", "--encrypt", "--filename-override", str(SOPS),
                 "--input-type", "json", "--output-type", "yaml", "/dev/stdin"],
                input=json.dumps({nome: vault[nome]}).encode(),
                stdout=subprocess.PIPE, check=True, cwd=PASTA,
            ).stdout
            SOPS.write_bytes(cifrado)
        print(f"{nome}: copiada")

    if not conferir(nomes, vault):
        sys.exit("a cópia não bate com o vault: não apague nada do vault.yml")


if __name__ == "__main__":
    main(sys.argv[1:])
