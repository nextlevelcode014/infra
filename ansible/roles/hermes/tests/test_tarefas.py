#!/usr/bin/env python3
"""A skill das tarefas contra um Forgejo falso: o que escreve fica no tarefas."""
import json
import os
import subprocess
import sys
import threading
import unittest
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlsplit

SCRIPT = Path(__file__).parents[1] / "files/skills/tarefas/scripts/tarefas.py"
ISSUE = {"number": 1, "title": "Renovar", "body": "x", "state": "open", "labels": [], "user": {"login": "hermes"}}


class Forja(BaseHTTPRequestHandler):
    pedidos = []

    def responder(self):
        corpo = self.rfile.read(int(self.headers.get("Content-Length") or 0))
        self.pedidos.append((self.command, self.path.split("?")[0], json.loads(corpo or "null")))
        if self.path.split("?")[0].endswith("/labels"):
            dados = [{"id": 7, "name": "estudo"}]
        else:
            pagina = int(parse_qs(urlsplit(self.path).query).get("page", ["1"])[0])
            dados = [{**ISSUE, "number": pagina}] if pagina < 3 else []
            if self.command != "GET":
                dados = ISSUE
        saida = json.dumps(dados).encode()
        self.send_response(200)
        self.send_header("Content-Length", str(len(saida)))
        self.end_headers()
        self.wfile.write(saida)

    do_GET = do_POST = do_PATCH = responder

    def log_message(self, *_):
        pass


class Tarefas(unittest.TestCase):
    def setUp(self):
        Forja.pedidos.clear()
        self.servidor = HTTPServer(("127.0.0.1", 0), Forja)
        threading.Thread(target=self.servidor.serve_forever, daemon=True).start()
        self.addCleanup(self.servidor.server_close)
        self.addCleanup(self.servidor.shutdown)

    def rodar(self, *args, token="falso"):
        ambiente = {
            **os.environ, "no_proxy": "127.0.0.1", "TAREFAS_TOKEN": token,
            "TAREFAS_API": f"http://127.0.0.1:{self.servidor.server_port}",
        }
        return subprocess.run([sys.executable, SCRIPT, *args], env=ambiente, capture_output=True, text=True)

    def test_escrita_so_no_tarefas(self):
        for args in (["criar", "x"], ["comentar", "1", "x"], ["editar", "1", "--titulo", "x"],
                     ["fechar", "1"], ["reabrir", "1"]):
            with self.subTest(args=args):
                self.assertEqual(self.rodar(*args).returncode, 0)
                self.assertTrue(all(p[1].startswith("/tarefas/") for p in Forja.pedidos))
                Forja.pedidos.clear()
                self.assertNotEqual(self.rodar(*args, "--repo", "infra").returncode, 0)
                self.assertEqual(Forja.pedidos, [])

    def test_etiqueta(self):
        self.assertEqual(self.rodar("criar", "x", "--etiqueta", "estudo").returncode, 0)
        self.assertEqual(Forja.pedidos[-1], ("POST", "/tarefas/issues", {"title": "x", "body": "", "labels": [7]}))
        Forja.pedidos.clear()
        self.assertNotEqual(self.rodar("criar", "x", "--etiqueta", "nada").returncode, 0)
        self.assertNotIn("POST", [p[0] for p in Forja.pedidos])

    def test_leitura_e_sem_token(self):
        self.assertEqual(self.rodar("listar", "--repo", "infra").stdout, "#1 Renovar\n#2 Renovar\n")
        self.assertNotEqual(self.rodar("listar", "--repo", "ops").returncode, 0)
        self.assertIn("TAREFAS_TOKEN", self.rodar("listar", token="").stderr)


if __name__ == "__main__":
    unittest.main()
