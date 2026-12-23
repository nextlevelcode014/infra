"""Exercita o investigador real, em modo simulado, contra um MCP e uma entrega
fictícios só em loopback: assinatura, junção, duplicados, autorização e os
resultados que os testes de saída da produção precisam distinguir
(docs/observabilidade.md). Nenhum modelo é chamado."""
from contextlib import contextmanager
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import hashlib
import hmac
import importlib.util
import json
import os
from pathlib import Path
import socket
import sqlite3
import subprocess
import sys
import tempfile
import threading
import time
import unittest
import urllib.error
import urllib.request

import yaml


INVESTIGADOR = Path(__file__).resolve().parents[1] / "files/investigador/investigador.py"
RUNBOOKS = INVESTIGADOR.parent / "runbooks"
REGRAS = INVESTIGADOR.parents[1] / "grafana/provisioning/alerting/regras.yml"
URL_RUNBOOKS = ("https://forge.nextlevelcode.pro/nextlevelcode/infra/src/branch/main/"
                "ansible/roles/observabilidade/files/investigador/runbooks/")
TOKEN_MCP = "token-mcp-ficticio"
CHAVE_HMAC = "chave-hmac-ficticia"


class Falsos:
    """O MCP responde initialize e tools/call; uma fonte pode falhar, e o
    MCP inteiro pode devolver lixo. A entrega guarda o que recebe."""

    def __init__(self):
        self.fonte_fora = None
        self.mcp_quebrado = False
        self.entregues = []
        falsos = self

        class Mcp(BaseHTTPRequestHandler):
            def log_message(self, *args):
                pass

            def do_POST(self):
                corpo = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
                if self.headers.get("Authorization") != f"Bearer {TOKEN_MCP}":
                    self.send_response(401)
                    self.end_headers()
                    return
                if "id" not in corpo:
                    self.send_response(202)
                    self.end_headers()
                    return
                if falsos.mcp_quebrado and corpo["method"] == "tools/call":
                    dados = b"{isto nao e json"
                else:
                    if corpo["method"] == "initialize":
                        resultado = {}
                    else:
                        argumentos = corpo["params"]["arguments"]
                        # Como o guardrail de custo do MCP real: seletor sem
                        # rótulo de valor exato é recusado.
                        erro = (argumentos["datasourceUid"] == falsos.fonte_fora
                                or '="' not in argumentos.get("logql", '="'))
                        resultado = {"isError": erro, "content": [{"type": "text", "text": "falhou" if erro else "[]"}]}
                    dados = json.dumps({"jsonrpc": "2.0", "id": corpo["id"], "result": resultado}).encode()
                self.send_response(200)
                self.send_header("Content-Type", "application/json")
                self.send_header("Mcp-Session-Id", "sessao")
                self.send_header("Content-Length", str(len(dados)))
                self.end_headers()
                self.wfile.write(dados)

        class Entrega(BaseHTTPRequestHandler):
            def log_message(self, *args):
                pass

            def do_POST(self):
                falsos.entregues.append(json.loads(self.rfile.read(int(self.headers["Content-Length"]))))
                dados = b'{"evento": "$ficticio"}'
                self.send_response(200)
                self.send_header("Content-Length", str(len(dados)))
                self.end_headers()
                self.wfile.write(dados)

        self.mcp = ThreadingHTTPServer(("127.0.0.1", 0), Mcp)
        self.entrega = ThreadingHTTPServer(("127.0.0.1", 0), Entrega)
        for servidor in (self.mcp, self.entrega):
            threading.Thread(target=servidor.serve_forever, daemon=True).start()

    def parar(self):
        self.mcp.shutdown()
        self.entrega.shutdown()


def porta_livre():
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


class InvestigadorTest(unittest.TestCase):
    def setUp(self):
        self.falsos = Falsos()
        self.addCleanup(self.falsos.parar)
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        base = Path(self.tmp.name)
        (base / "dados").mkdir()
        (base / "segredos").mkdir()
        for nome, valor in (("hmac", CHAVE_HMAC), ("mcp-token", TOKEN_MCP), ("claude-token", "x")):
            (base / "segredos" / nome).write_text(valor)
        self.porta = porta_livre()
        self.dados = base / "dados"
        self.segredos = base / "segredos"
        self.ambiente = {
            "PATH": os.environ.get("PATH", ""),
            "DADOS": str(self.dados), "SEGREDOS": str(self.segredos), "PORTA": str(self.porta),
            "MCP_URL": f"http://127.0.0.1:{self.falsos.mcp.server_port}/mcp",
            "ENTREGA_URL": f"http://127.0.0.1:{self.falsos.entrega.server_port}/enviar",
            "MODO": "simulado", "SIMULACAO_S": "0.2", "JUNCAO_S": "1800",
            "CATALOGO": json.dumps({"servicos": {"caddy-vps": "o Caddy da VPS"},
                                    "logs": {"vps": "journal do Caddy", "pi": "kernel e systemd"}}),
        }

    @contextmanager
    def servico(self):
        processo = subprocess.Popen([sys.executable, str(INVESTIGADOR), "servir"], env=self.ambiente,
                                    stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True)
        try:
            for _ in range(50):
                if self.comando("saude").returncode == 0:
                    break
                time.sleep(0.1)
            else:
                self.fail("o investigador não respondeu ao /healthz")
            yield
        finally:
            processo.terminate()
            self.log = processo.communicate(timeout=10)[0]

    def comando(self, *argumentos):
        return subprocess.run([sys.executable, str(INVESTIGADOR), *argumentos], env=self.ambiente,
                              capture_output=True, text=True, timeout=30)

    def alerta(self, nome, impressao):
        resultado = self.comando("alerta-teste", nome, impressao)
        self.assertEqual(resultado.returncode, 0, resultado.stderr)
        return json.loads(resultado.stdout)

    def incidentes(self, quantos):
        """Espera `quantos` incidentes terminados e entregues."""
        for _ in range(100):
            with sqlite3.connect(self.dados / "estado.db") as conexao:
                conexao.row_factory = sqlite3.Row
                linhas = conexao.execute("SELECT * FROM incidentes ORDER BY id").fetchall()
            if len(linhas) >= quantos and all(l["entrega"] == "entregue" for l in linhas):
                return [dict(l) for l in linhas]
            time.sleep(0.1)
        self.fail(f"esperava {quantos} incidentes entregues, há {[dict(l) for l in linhas]}")

    def test_sem_autorizacao_nao_investiga_e_avisa(self):
        with self.servico():
            self.alerta("Latência alta", "a1")
            [incidente] = self.incidentes(1)
        self.assertEqual(incidente["resultado"], "nao_autorizado")
        self.assertTrue(self.falsos.entregues[0]["markdown"].startswith("# Incidente 1: nao_autorizado"))

    def test_duplicado_e_alerta_tardio_entram_no_mesmo_incidente(self):
        self.comando("autorizar", "1")
        with self.servico():
            self.assertEqual(self.alerta("Latência alta", "b1")["novos"], 1)
            self.assertEqual(self.alerta("Latência alta", "b1")["duplicados"], 1)
            [incidente] = self.incidentes(1)
            self.assertEqual(self.alerta("Taxa de erros 5xx alta", "b2")["anexados"], 1)
        self.assertEqual(incidente["resultado"], "concluida")
        self.assertEqual(len(self.falsos.entregues), 1)

    def test_resultados_distinguiveis(self):
        # Junção zero: cada alerta é um incidente. Um a um, esperando o
        # anterior terminar, para a fonte fora valer só para o seu.
        self.ambiente["JUNCAO_S"] = "0"
        self.comando("autorizar", "5")
        casos = [
            ("parcial", lambda: setattr(self.falsos, "fonte_fora", "loki-pi")),
            ("fonte_ausente", lambda: setattr(self.falsos, "fonte_fora", None)),
            ("mcp_credencial", lambda: (self.segredos / "mcp-token").write_text("errado")),
            ("erro_interno", lambda: ((self.segredos / "mcp-token").write_text(TOKEN_MCP),
                                      setattr(self.falsos, "mcp_quebrado", True))),
        ]
        vistos = []
        with self.servico():
            for numero, (caso, preparar) in enumerate(casos, start=1):
                preparar()
                nome = "DatasourceNoData" if caso == "fonte_ausente" else f"Caso {caso}"
                self.alerta(nome, f"c{numero}")
                vistos.append(self.incidentes(numero)[-1])
                time.sleep(1.1)  # a junção conta em segundos inteiros
        self.assertEqual([(v["resultado"], v["motivo"]) for v in vistos], [
            ("parcial", "sem loki-pi"),
            ("fonte_ausente", "só alertas de fonte"),
            ("falhou", "mcp_credencial"),
            ("falhou", "erro_interno (JSONDecodeError)"),
        ])
        with sqlite3.connect(self.dados / "estado.db") as conexao:
            saldo = conexao.execute("SELECT saldo FROM autorizacao").fetchone()[0]
        self.assertEqual(saldo, 4, "só o parcial gasta autorização")
        # O texto do JSONDecodeError ("Expecting property name...") é o que
        # carregaria conteúdo do evento numa exceção qualquer: fica fora do
        # log, e o tipo e a pilha ficam nele.
        [falha] = [json.loads(l) for l in self.log.splitlines() if '"falha na investigação"' in l]
        self.assertEqual(falha["erro"], "JSONDecodeError")
        self.assertTrue(any(":investigar" in quadro for quadro in falha["pilha"]), falha["pilha"])
        self.assertNotIn("Expecting", self.log, "o log não leva o texto da exceção")

    def test_recusa_assinatura_errada_e_horario_velho(self):
        corpo = b'{"alerts": []}'
        with self.servico():
            for tempo, chave, motivo in ((str(int(time.time())), "outra", "assinatura_errada"),
                                         (str(int(time.time()) - 3600), CHAVE_HMAC, "tempo_fora")):
                assinatura = hmac.new(chave.encode(), tempo.encode() + b":" + corpo, hashlib.sha256).hexdigest()
                pedido = urllib.request.Request(f"http://127.0.0.1:{self.porta}/alerta", corpo, {
                    "X-Grafana-Alerting-Signature": assinatura, "X-Grafana-Alerting-Timestamp": tempo})
                with self.subTest(motivo=motivo), self.assertRaises(urllib.error.HTTPError) as erro:
                    urllib.request.urlopen(pedido, timeout=5)
                self.assertEqual(erro.exception.code, 401)
                self.assertEqual(json.loads(erro.exception.read())["erro"], motivo)

    @staticmethod
    def modulo(catalogo):
        spec = importlib.util.spec_from_file_location("investigador", INVESTIGADOR)
        modulo = importlib.util.module_from_spec(spec)
        antigo = dict(os.environ)
        os.environ["CATALOGO"] = json.dumps(catalogo)
        try:
            spec.loader.exec_module(modulo)
        finally:
            os.environ.clear()
            os.environ.update(antigo)
        return modulo

    def test_prompt_lista_as_fontes_e_servicos_das_variaveis(self):
        modulo = self.modulo({"servicos": {"caddy-vps": "o Caddy da VPS", "forgejo": "o Forgejo"},
                              "logs": {"vps": "journal do Caddy", "novo": "uma fonte nova"}})
        prompt = modulo.montar_prompt({"alertas": [], "janela": ["i", "f"], "fontes_ausentes": []})
        self.assertIn("- `loki-novo`: uma fonte nova", prompt)
        self.assertIn("- `forgejo`: o Forgejo", prompt)
        self.assertEqual(modulo.FONTES, ["prometheus", "loki-vps", "loki-novo"])
        self.assertNotIn("{{", prompt)
        self.assertIn("Nenhum runbook para estes alertas.", prompt)

    def test_toda_regra_tem_runbook_e_todo_runbook_tem_regra(self):
        regras = [r for g in yaml.safe_load(REGRAS.read_text())["groups"] for r in g["rules"]]
        self.assertTrue(regras)
        citados = set()
        for regra in regras:
            with self.subTest(regra=regra["uid"]):
                url = regra["annotations"].get("runbook_url", "")
                self.assertTrue(url.startswith(URL_RUNBOOKS), url)
                citados.add(url.removeprefix(URL_RUNBOOKS))
        self.assertEqual(citados, {arquivo.name for arquivo in RUNBOOKS.iterdir()})

    def test_runbook_sai_da_imagem_e_nunca_da_anotacao(self):
        modulo = self.modulo({})

        def alerta(url):
            return {"status": "firing", "labels": {"alertname": "Latência alta"}, "fingerprint": "a1",
                    "startsAt": "2026-01-01T00:00:00Z",
                    "annotations": {"runbook_url": url, "summary": "texto livre"}}

        conhecido = modulo.validar(alerta(URL_RUNBOOKS + "latencia-alta.md"))
        self.assertEqual(conhecido["runbook"], "latencia-alta")
        for url in ("", None, URL_RUNBOOKS + "inexistente.md", "https://exemplo/runbooks/../prompt.md"):
            with self.subTest(url=url):
                self.assertIsNone(modulo.validar(alerta(url))["runbook"])
        # Dois alertas com o mesmo runbook: o texto entra uma vez só.
        prompt = modulo.montar_prompt({"alertas": [conhecido, conhecido], "janela": ["i", "f"],
                                       "fontes_ausentes": []})
        self.assertEqual(prompt.count("### Latência alta\n"), 1)
        self.assertNotIn("texto livre", prompt)
        self.assertNotIn("{{", prompt)

    def claude_falso(self, custo, antes=""):
        """Um `claude` de mentira, que encerra como o CLI quando a API falha.
        Com custo None, morre sem o evento final."""
        falso = Path(self.tmp.name) / "claude"
        self.ambiente.update(MODO="claude", CLAUDE=str(falso))
        fim = {"type": "result", "subtype": "success", "is_error": True, "num_turns": 1,
               "total_cost_usd": custo, "result": "Request timed out."}
        falso.write_text(f"#!{sys.executable}\n{antes}\n"
                         + ("" if custo is None else f"print({json.dumps(fim)!r})\n"))
        falso.chmod(0o755)

    def saldo(self):
        with sqlite3.connect(self.dados / "estado.db") as conexao:
            return conexao.execute("SELECT saldo FROM autorizacao").fetchone()[0]

    def test_falha_da_api_tem_motivo_e_devolve_a_autorizacao(self):
        self.claude_falso(0)
        self.comando("autorizar", "3")
        self.ambiente["JUNCAO_S"] = "0"
        # O último caso revoga no meio da investigação: a devolução não pode
        # desfazer o autorizar 0.
        revogar = (f"import os, subprocess\nsubprocess.run([{sys.executable!r}, {str(INVESTIGADOR)!r},"
                   f" 'autorizar', '0'], env={{'DADOS': {str(self.dados)!r}}}, stdout=subprocess.DEVNULL)")
        with self.servico():
            for numero, (custo, antes, motivo, esperado) in enumerate((
                    (0, "", "claude_api", 3), (0.2, "", "claude_api", 2),
                    (None, "", "claude_sem_resultado", 1), (0, revogar, "claude_api", 0)), start=1):
                with self.subTest(custo=custo, revoga=bool(antes)):
                    self.claude_falso(custo, antes)
                    self.alerta("Latência alta", f"e{numero}")
                    incidente = self.incidentes(numero)[-1]
                    self.assertEqual((incidente["resultado"], incidente["motivo"]), ("falhou", motivo))
                    self.assertEqual(self.saldo(), esperado)
                time.sleep(1.1)  # a junção conta em segundos inteiros

    def test_banco_antigo_ganha_as_colunas_e_devolve_a_autorizacao(self):
        with sqlite3.connect(self.dados / "estado.db") as conexao:
            conexao.execute("CREATE TABLE alertas (chave TEXT PRIMARY KEY, incidente INTEGER NOT NULL,"
                            " nome TEXT NOT NULL, regra TEXT NOT NULL, servico TEXT, inicio TEXT NOT NULL,"
                            " recebido TEXT NOT NULL, reenvios INTEGER NOT NULL DEFAULT 0)")
            conexao.execute("CREATE TABLE autorizacao (id INTEGER PRIMARY KEY CHECK (id = 1), saldo INTEGER NOT NULL)")
            conexao.execute("INSERT INTO autorizacao VALUES (1, 1)")
        self.claude_falso(0)
        with self.servico():
            self.alerta("Latência alta", "d1")
            [incidente] = self.incidentes(1)
        self.assertEqual(incidente["motivo"], "claude_api")
        self.assertEqual(self.saldo(), 1)


if __name__ == "__main__":
    unittest.main()
