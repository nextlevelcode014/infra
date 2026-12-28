"""Confere, de dentro do container do Hermes, que a rede só sai pelo proxy.

Uso: conferir-saida.py <url permitida> <recusado>...
Recusado é uma url, testada pelo proxy, ou tcp://host:porta, testada sem ele.
Sai com 1 se algo que devia responder não responde, ou o contrário.
"""
import socket
import sys
import urllib.error
import urllib.parse
import urllib.request


def pelo_proxy(url):
    try:
        with urllib.request.urlopen(url, timeout=20) as resposta:
            return f"HTTP {resposta.status}"
    except urllib.error.HTTPError as erro:
        return f"HTTP {erro.code}"
    except OSError as erro:
        return f"erro: {erro}"


def direto(host, porta):
    try:
        socket.create_connection((host, porta), timeout=5).close()
        return "conectou"
    except OSError as erro:
        return f"erro: {erro}"


permitida, *recusadas = sys.argv[1:]
falhas = []

visto = pelo_proxy(permitida)
print(f"pelo proxy, {permitida}: {visto}")
# 407 em http:// chega como resposta do próprio proxy.
if not visto.startswith("HTTP") or visto == "HTTP 407":
    falhas.append(permitida)

for url in recusadas:
    if url.startswith("tcp://"):
        alvo = urllib.parse.urlsplit(url)
        visto = direto(alvo.hostname, alvo.port)
        print(f"sem proxy, {url}: {visto}")
        if visto == "conectou":
            falhas.append(url)
        continue
    visto = pelo_proxy(url)
    print(f"pelo proxy, {url}: {visto}")
    # Só a recusa do proxy vale: um tempo esgotado não prova nada.
    if "407" not in visto:
        falhas.append(url)

if falhas:
    sys.exit("Fora do esperado: " + ", ".join(falhas))
