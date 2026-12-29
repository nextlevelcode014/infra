#!/usr/bin/env python3
"""Lê e escreve as tarefas do dia a dia, que são issues do Forgejo.

Só escreve no repo tarefas: o --repo existe apenas nos comandos de leitura. O
limite de verdade é o token (ADR 0080); aqui ele evita o comentário por engano
num repo público.
"""
import argparse
import json
import os
import sys
import urllib.error
import urllib.request

API = os.environ.get("TAREFAS_API", "https://forge.nextlevelcode.pro/api/v1/repos/nextlevelcode")
TAREFAS = "tarefas"
LEITURA = [TAREFAS, "infra", "lab"]


def chamar(metodo, caminho, dados=None):
    token = os.environ.get("TAREFAS_TOKEN")
    if not token:
        sys.exit("Falta o TAREFAS_TOKEN (ansible/docs/hermes.md do infra).")
    pedido = urllib.request.Request(
        f"{API}/{caminho}",
        method=metodo,
        data=None if dados is None else json.dumps(dados).encode(),
        headers={"Authorization": f"token {token}", "Content-Type": "application/json"},
    )
    try:
        with urllib.request.urlopen(pedido, timeout=30) as resposta:
            return json.load(resposta)
    except urllib.error.HTTPError as erro:
        sys.exit(f"O Forgejo respondeu {erro.code} a {metodo} {caminho}.")
    except OSError as erro:
        sys.exit(f"Sem resposta do Forgejo: {erro}")


def linha(issue):
    etiquetas = ", ".join(e["name"] for e in issue["labels"])
    return f"#{issue['number']} {issue['title']}" + (f" [{etiquetas}]" if etiquetas else "")


def ids_das_etiquetas(nomes):
    existentes = {e["name"]: e["id"] for e in chamar("GET", f"{TAREFAS}/labels?limit=50")}
    faltam = [n for n in nomes if n not in existentes]
    if faltam:
        sys.exit(f"Etiqueta inexistente: {', '.join(faltam)}. Há: {', '.join(existentes)}.")
    return [existentes[n] for n in nomes]


def listar(args):
    estado = "closed" if args.fechadas else "open"
    issues, pagina = [], 1
    # Até a página vazia: o servidor pode devolver menos que o limit pedido.
    while lote := chamar("GET", f"{args.repo}/issues?type=issues&state={estado}&limit=50&page={pagina}"):
        issues += lote
        pagina += 1
    print("\n".join(map(linha, issues)) or "Nenhuma.")


def ver(args):
    base = f"{args.repo}/issues/{args.numero}"
    issue = chamar("GET", base)
    print(f"{linha(issue)} ({issue['state']}, por {issue['user']['login']})\n\n{issue['body']}")
    for c in chamar("GET", f"{base}/comments"):
        print(f"\n--- {c['user']['login']}, {c['created_at']}\n{c['body']}")


def criar(args):
    dados = {"title": args.titulo, "body": args.corpo}
    if args.etiqueta:
        dados["labels"] = ids_das_etiquetas(args.etiqueta)
    print("Criada:", linha(chamar("POST", f"{TAREFAS}/issues", dados)))


def comentar(args):
    chamar("POST", f"{TAREFAS}/issues/{args.numero}/comments", {"body": args.texto})
    print(f"Comentada: #{args.numero}")


def mudar(args, dados, feito):
    print(feito, linha(chamar("PATCH", f"{TAREFAS}/issues/{args.numero}", dados)))


def editar(args):
    dados = {c: v for c, v in (("title", args.titulo), ("body", args.corpo)) if v is not None}
    if not dados:
        sys.exit("Diga o que mudar: --titulo ou --corpo.")
    mudar(args, dados, "Editada:")


def main():
    p = argparse.ArgumentParser(description="Tarefas do dia a dia no Forgejo.")
    sub = p.add_subparsers(required=True)

    def comando(nome, funcao, numero=True, repo=False):
        c = sub.add_parser(nome)
        c.set_defaults(funcao=funcao)
        if numero:
            c.add_argument("numero", type=int)
        if repo:
            c.add_argument("--repo", choices=LEITURA, default=TAREFAS)
        return c

    comando("listar", listar, numero=False, repo=True).add_argument("--fechadas", action="store_true")
    comando("ver", ver, repo=True)
    c = comando("criar", criar, numero=False)
    c.add_argument("titulo")
    c.add_argument("--corpo", default="")
    c.add_argument("--etiqueta", action="append")
    comando("comentar", comentar).add_argument("texto")
    c = comando("editar", editar)
    c.add_argument("--titulo")
    c.add_argument("--corpo")
    comando("fechar", lambda a: mudar(a, {"state": "closed"}, "Fechada:"))
    comando("reabrir", lambda a: mudar(a, {"state": "open"}, "Reaberta:"))

    args = p.parse_args()
    args.funcao(args)


if __name__ == "__main__":
    main()
