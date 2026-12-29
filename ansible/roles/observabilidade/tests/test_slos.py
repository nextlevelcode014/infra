"""Renderiza as regras dos SLOs e confere que as faixas de latência existem, que
os alertas e o painel só usam séries que as regras gravam. Com PROMTOOL=docker
ou PROMTOOL=podman, confere também a conta e os limites no promtool da imagem
do role, que pode ser baixada (docs/verificacoes-locais.md). Sem ela, a saída
diz NÃO EXECUTADO."""
import json
import os
from pathlib import Path
import re
import subprocess
import tempfile
import unittest

import jinja2
import yaml


ROLE = Path(__file__).resolve().parents[1]
PADROES = yaml.safe_load((ROLE / "defaults/main.yml").read_text())
# As faixas padrão do histograma do Caddy, como aparecem no rótulo le.
FAIXAS = {"0.005", "0.01", "0.025", "0.05", "0.1", "0.25", "0.5", "1.0", "2.5", "5.0", "10.0"}
CONTAINER = os.environ.get("PROMTOOL")


def renderizar():
    ambiente = jinja2.Environment(trim_blocks=True, undefined=jinja2.StrictUndefined, keep_trailing_newline=True)
    slos = json.loads(ambiente.from_string(json.dumps(PADROES["observabilidade_slos"]))
                      .render(caddy_domain="lab.exemplo.test"))
    return ambiente.from_string((ROLE / "templates/prometheus-slos.yml.j2").read_text()).render(
        observabilidade_slos=slos, observabilidade_ambiente=PADROES["observabilidade_ambiente"])


class SlosTest(unittest.TestCase):
    def test_limite_e_uma_faixa_do_histograma_e_meta_deixa_orcamento(self):
        for slo in PADROES["observabilidade_slos"]:
            with self.subTest(servico=slo["servico"]):
                self.assertIn(slo["limite_s"], FAIXAS)
                for sli in ("disponibilidade", "latencia"):
                    self.assertTrue(0 < slo[sli] < 1)

    def test_alertas_e_painel_usam_so_series_gravadas(self):
        gravadas = {r["record"] for g in yaml.safe_load(renderizar())["groups"] for r in g["rules"]}
        for arquivo in ("files/grafana/provisioning/alerting/regras.yml", "files/grafana/paineis/slos.json"):
            with self.subTest(arquivo=arquivo):
                usadas = set(re.findall(r"slo:\w+:razao", (ROLE / arquivo).read_text()))
                self.assertTrue(usadas)
                self.assertLessEqual(usadas, gravadas)

    def test_forge_tem_servidor_proprio_no_caddy_da_vps(self):
        # O Caddy ignora calado um servers que não casa com o bind, e aí o SLO
        # e a Latência alta ficam sem dado.
        caddyfile = (ROLE.parent / "caddy/templates/Caddyfile.vps.j2").read_text()
        porta = r"\{\{ caddy_vps_forge_interno_porta \}\}"
        self.assertRegex(caddyfile, rf"servers 127\.0\.0\.1:{porta} \{{\s+name forge\n")
        self.assertRegex(caddyfile, rf"\nhttp://:{porta} \{{\s+bind 127\.0\.0\.1\n")

    @unittest.skipUnless(CONTAINER, "NÃO EXECUTADO: conta dos SLOs no promtool, só com PROMTOOL=docker ou podman")
    def test_conta_no_promtool(self):
        base = "caddy_http_request_duration_seconds"
        vps = 'servico="caddy-vps", server="forge", handler="reverse_proxy"'
        fora = 'servico="caddy-vps", server="srv1", handler="subroute"'
        vault = 'servico="caddy-proxmox", server="srv1", handler="subroute", host="vault.lab.exemplo.test"'

        def entrada(nome, valores):
            return {"series": nome, "values": valores}

        def confere(expr, minuto, *amostras):
            return {"expr": expr, "eval_time": f"{minuto}m",
                    "exp_samples": [{"labels": l, "value": v} for l, v in amostras]}

        # Por minuto. Forgejo: 60 requisições, com 10 % de 502 a partir de 6 h.
        # Vaultwarden: 1 por minuto, a do Kuma, sem nenhum erro; o WebSocket,
        # sempre lento, não pode contar na latência.
        saudavel = [
            entrada(f'{base}_count{{{vps}, code="200"}}', "0+60x360 21654+54x120"),
            entrada(f'{base}_count{{{vps}, code="502"}}', "0x360 6+6x120"),
            entrada(f'{base}_bucket{{{vps}, code="200", le="1.0"}}', "0+60x360 21654+54x120"),
            entrada(f'{base}_bucket{{{vps}, code="502", le="1.0"}}', "0x360 6+6x120"),
            # A coleta do próprio Caddy não é tráfego do serviço.
            entrada(f'{base}_count{{servico="caddy-vps", server="metricas", handler="metrics", code="500"}}',
                    "0+100x480"),
            # O :443 vê o forge de novo e o Matrix, sempre lento e aqui com
            # erro: nada disso gasta o orçamento do Forgejo (ADR 0079).
            entrada(f'{base}_count{{{fora}, code="200"}}', "0+80x480"),
            entrada(f'{base}_count{{{fora}, code="502"}}', "0+40x480"),
            entrada(f'{base}_bucket{{{fora}, code="200", le="1.0"}}', "0+60x480"),
            entrada(f'{base}_count{{{vault}, code="200"}}', "0+1x480"),
            entrada(f'{base}_bucket{{{vault}, code="200", le="0.5"}}', "0+1x480"),
            entrada(f'{base}_count{{{vault}, code="101"}}', "0+1x480"),
            entrada(f'{base}_bucket{{{vault}, code="101", le="0.5"}}', "0x480"),
        ]
        rapido = 'slo:queima:razao{ritmo="rapido"} > 14.4'
        ok = [
            confere("count(slo:queima:razao)", 350, ("{}", 8)),
            confere("max(slo:queima:razao)", 350, ("{}", 0)),
            confere("min(slo:orcamento_restante:razao)", 350, ("{}", 1)),
            # 1 h depois, 10 % de erro com 0,5 % de orçamento: 20x.
            confere("round(" + rapido + ")", 430,
                    ('{ambiente="producao", servico="forgejo", sli="disponibilidade", ritmo="rapido"}', 20)),
            # As 126 com erro em 25.746 cabem em 0,5 %: quase sem sobra.
            confere('slo:orcamento_restante:razao{servico="forgejo", sli="disponibilidade"} < bool 0.5', 480,
                    ('{ambiente="producao", servico="forgejo", sli="disponibilidade"}', 1)),
        ]
        # O Vaultwarden fora: quantos minutos até avisar. O 502 nasce no erro.
        queda = [
            entrada(f'{base}_count{{{vault}, code="200"}}', "0+1x120 120x60"),
            entrada(f'{base}_bucket{{{vault}, code="200", le="0.5"}}', "0+1x120 120x60"),
            entrada(f'{base}_count{{{vault}, code="502"}}', "_x120 1+1x60"),
            entrada(f'{base}_bucket{{{vault}, code="502", le="0.5"}}', "_x120 1+1x60"),
        ]
        queda_ok = [confere(rapido, 122),
                    confere(f"count by (servico, sli) ({rapido})", 127,
                            ('{servico="vaultwarden", sli="disponibilidade"}', 1))]
        # Falhou 7 min, voltou, e então o tráfego parou: a janela de 1 h ainda
        # pesa, mas sem requisição na de 5 min não há erro em curso.
        silencio = [
            entrada(f'{base}_count{{{vault}, code="200"}}', "0+1x120 120x7 121+1x7 128x20"),
            entrada(f'{base}_bucket{{{vault}, code="200", le="0.5"}}', "0+1x120 120x7 121+1x7 128x20"),
            entrada(f'{base}_count{{{vault}, code="502"}}', "0x120 1+1x7 8x40"),
            entrada(f'{base}_bucket{{{vault}, code="502", le="0.5"}}', "0x120 1+1x7 8x40"),
        ]
        silencio_ok = [
            confere(f"count({rapido})", 128, ("{}", 1)),
            confere('count(slo:erros:razao{sli="disponibilidade", janela="1h"} > 0.072)', 146, ("{}", 1)),
            confere(rapido, 146),
        ]
        testes = {"rule_files": ["slos.yml"], "evaluation_interval": "1m", "tests": [
            {"interval": "1m", "input_series": saudavel, "promql_expr_test": ok},
            {"interval": "1m", "input_series": queda, "promql_expr_test": queda_ok},
            {"interval": "1m", "input_series": silencio, "promql_expr_test": silencio_ok},
        ]}
        with tempfile.TemporaryDirectory() as pasta:
            Path(pasta).chmod(0o755)
            (Path(pasta) / "slos.yml").write_text(renderizar())
            (Path(pasta) / "teste.yml").write_text(json.dumps(testes))
            saida = subprocess.run(
                [CONTAINER, "run", "--rm", "--network=none", "-v", f"{pasta}:/t:ro", "-w", "/t", "--entrypoint",
                 "promtool", "docker.io/" + PADROES["observabilidade_prometheus_image"], "test", "rules", "teste.yml"],
                capture_output=True, text=True)
        self.assertEqual(saida.returncode, 0, saida.stdout + saida.stderr)


if __name__ == "__main__":
    unittest.main()
