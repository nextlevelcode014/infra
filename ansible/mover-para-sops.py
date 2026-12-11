#!/usr/bin/env python3
"""Copia variáveis do vault.yml para o all.sops.yaml (ADR 0052).

Uso, de dentro de ansible/:

    ./mover-para-sops.py vault_x [vault_y ...]

O valor nunca aparece na tela nem na lista de processos: sai do
`ansible-vault view` (que pede a senha do vault) e entra no `sops set` pela
entrada padrão. Só copia. Tirar a variável do vault.yml é passo à parte,
com `ansible-vault edit`, depois do `--check --diff` sem mudança
(docs/segredos.md, "Mover um segredo do vault").
"""

import json
import subprocess
import sys
from pathlib import Path

import yaml

PASTA = Path(__file__).resolve().parent
VAULT = PASTA / "inventory/group_vars/all/vault.yml"
SOPS = PASTA / "inventory/group_vars/all.sops.yaml"


def main(nomes):
    if not nomes:
        sys.exit(f"uso: {sys.argv[0]} <variável> [<variável> ...]")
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

    for nome in nomes:
        valor = json.dumps(vault[nome])
        if SOPS.exists():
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


if __name__ == "__main__":
    main(sys.argv[1:])
