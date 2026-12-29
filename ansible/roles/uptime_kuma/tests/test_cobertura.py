"""Todo site *.lab do Caddy tem um monitor no Uptime Kuma, e nenhum ID se repete.

Lê só arquivos do repo. Um serviço que entra no Caddy sem uma linha no
monitors.yml pode cair sem aviso: o monitor do reboot_watch é do host, não do
serviço.
"""
from collections import Counter
from pathlib import Path
import re
import unittest
from urllib.parse import urlsplit

import yaml

ANSIBLE = Path(__file__).resolve().parents[3]
GROUP_VARS = ANSIBLE / "inventory/group_vars"

# Site sem monitor, com o motivo. Só entra aqui o que não dá para monitorar.
SEM_MONITOR = {
    "uptime": "é o próprio Uptime Kuma; a queda dele não teria quem avisasse",
}


def carregar(caminho):
    return yaml.safe_load(caminho.read_text())


TEMPLATES = ANSIBLE / "roles/caddy/templates"
DOMINIO = r"\{\{ caddy_domain \}\}"
LITERAL = re.compile(r"([a-z0-9-]+)\." + DOMINIO)
# Linhas com caddy_domain que não declaram um site literal: o curinga do
# bloco e os laços sobre as variáveis, que o teste lê direto do group_vars.
SEM_LITERAL = (
    re.compile(r"^\*\." + DOMINIO + r" \{$"),
    re.compile(r"^@\{\{ route\.host \}\} host \{\{ route\.host \}\}\." + DOMINIO + r"$"),
    re.compile(r"^\{\{ site\.host \}\}\." + DOMINIO + r" \{$"),
)
# Um site literal: matcher host (com um ou mais nomes) ou bloco próprio.
COM_LITERAL = (
    re.compile(r"^@[a-z_]+ host( [a-z0-9-]+\." + DOMINIO + r")+$"),
    re.compile(r"^[a-z0-9-]+\." + DOMINIO + r" \{$"),
)


def literais_dos_templates():
    """Sites literais dos Caddyfiles; falha numa forma que o teste não conhece."""
    sites, desconhecidas = set(), []
    for template in sorted(TEMPLATES.glob("Caddyfile*.j2")):
        for numero, linha in enumerate(template.read_text().splitlines(), 1):
            linha = linha.strip()
            if "caddy_domain" not in linha or linha.startswith("#"):
                continue
            if any(p.match(linha) for p in SEM_LITERAL):
                continue
            if any(p.match(linha) for p in COM_LITERAL):
                sites.update(LITERAL.findall(linha))
                continue
            desconhecidas.append(f"{template.name}:{numero}: {linha}")
    return sites, desconhecidas


def sites_lab():
    """Subdomínios de caddy_domain servidos pelos Caddys."""
    dominio = carregar(GROUP_VARS / "all/vars.yml")["caddy_domain"]
    sites, _ = literais_dos_templates()
    sites.update(r["host"] for r in carregar(GROUP_VARS / "all/vars.yml")["caddy_lab_pi_routes"])
    sites.update(s["host"] for s in carregar(GROUP_VARS / "vps/vars.yml")["caddy_vps_private_sites"])
    return dominio, sites


def sites_monitorados(dominio):
    monitores = carregar(GROUP_VARS / "vps/monitors.yml")["uptime_kuma_monitors"]
    sufixo = "." + dominio
    hosts = (urlsplit(m["url"]).hostname or "" for m in monitores if m.get("url"))
    return {h.removesuffix(sufixo) for h in hosts if h.endswith(sufixo)}


def ids_das_entidades():
    """IDs de tudo que o role grava em uptime_kuma_monitors_dir."""
    monitors = carregar(GROUP_VARS / "vps/monitors.yml")
    defaults = carregar(ANSIBLE / "roles/uptime_kuma/defaults/main.yml")
    ids = list(monitors.get("uptime_kuma_avisos", defaults["uptime_kuma_avisos"]))
    for lista in ("uptime_kuma_groups", "uptime_kuma_monitors", "uptime_kuma_monitores_push"):
        ids += [item["id"] for item in monitors[lista]]
    # O mailserver entra pelo role, quando o backup dele existe na VPS.
    ids += [f"backup-{nome}" for nome in {*monitors["uptime_kuma_backups"], "mailserver"}]
    ids += [f"reboot-{nome}" for nome in monitors["uptime_kuma_reboot_watch"]]
    return ids


class CoberturaTest(unittest.TestCase):
    def test_nenhum_id_se_repete(self):
        repetidos = sorted(i for i, n in Counter(ids_das_entidades()).items() if n > 1)
        self.assertFalse(
            repetidos,
            f"ID repetido: {repetidos}. O ID é o nome do arquivo no AutoKuma, e avisos, "
            "grupos e monitores dividem o mesmo diretório: um apagaria o outro.",
        )

    def test_parser_entende_toda_linha_com_caddy_domain(self):
        _, desconhecidas = literais_dos_templates()
        self.assertFalse(
            desconhecidas,
            "forma de declarar site que o teste não conhece; ensine-a em "
            f"SEM_LITERAL ou COM_LITERAL: {desconhecidas}",
        )

    def test_todo_site_lab_tem_monitor(self):
        dominio, sites = sites_lab()
        self.assertTrue(sites, "nenhum site *.lab encontrado: o parser quebrou")
        faltando = sites - sites_monitorados(dominio) - SEM_MONITOR.keys()
        self.assertFalse(
            faltando,
            f"site *.lab sem monitor: {sorted(faltando)}. Ponha uma linha em "
            "inventory/group_vars/vps/monitors.yml ou, se não der, em SEM_MONITOR com o motivo.",
        )

    def test_excecao_e_site_que_existe(self):
        _, sites = sites_lab()
        self.assertFalse(SEM_MONITOR.keys() - sites, "exceção para site que não existe mais")


if __name__ == "__main__":
    unittest.main()
