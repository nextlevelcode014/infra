"""Investigador de incidentes da observabilidade (ADR 0048).

Recebe o webhook de alerta do Grafana, confere a assinatura, junta os
alertas de uma mesma ocorrência num incidente e roda uma investigação por
incidente, uma de cada vez. O relatório vai à sala cifrada do Matrix, pela
entrega-matrix (ADR 0047). O aviso original não passa por aqui: o Grafana o
manda por outra rota (provisioning/alerting/notificacao.yml), para ele
chegar mesmo com este serviço parado, travado ou sem autorização.

Portado do ensaio no lab (lab#30 e lab#31). A investigação roda num
subprocesso, em um de dois modos (MODO):

    claude    `claude -p` só com as ferramentas do MCP, sem shell, arquivo
              nem web, com usuário, HOME e credencial próprios; sai para a
              API da Anthropic só pelo proxy (SAIDA)
    simulado  nenhum modelo é chamado: ensaia tudo em volta dela com custo
              zero (os testes de saída, docs/observabilidade.md)

Subcomandos (dentro do container):

    python investigador.py servir           o webhook e o trabalhador (padrão)
    python investigador.py autorizar N      libera N investigações (0 revoga)
    python investigador.py estado           saldo e últimos incidentes
    python investigador.py saude            consulta /healthz e sai com 0 ou 1
    python investigador.py conferir-saida   a saída só pelo proxy, só à Anthropic
    python investigador.py conferir-fontes  as fontes pelo MCP, sem modelo
    python investigador.py alerta-teste NOME IMPRESSAO
                                            um alerta assinado, como o do Grafana
    python investigador.py simular          a investigação de mentira

Resultados de um incidente (coluna `resultado`):

    concluida        investigação feita com todas as fontes
    parcial          feita, mas uma fonte (Prometheus ou um tenant do Loki)
                     não respondeu
    fonte_ausente    sem investigação: só alertas de fonte, ou nenhuma fonte
    nao_autorizado   sem investigação: saldo de autorizações em zero
    tempo_esgotado   a investigação passou do limite e foi interrompida
    teto_custo       o `claude -p` parou no --max-budget-usd
    interrompida     o serviço reiniciou com a investigação em andamento
    falhou           com o motivo: mcp_credencial, mcp_indisponivel,
                     claude_credencial (o token do Claude foi recusado),
                     claude_api (a API do modelo não respondeu, ou
                     respondeu com erro),
                     claude_<subtipo>, investigacao (o subprocesso
                     terminou com erro) ou erro_interno (<tipo>), uma
                     exceção não prevista neste serviço

Só a biblioteca padrão. Nada do relatório nem das anotações do alerta vai
para o log: as linhas deste serviço chegam ao Loki, e um relatório no log
seria lido pela investigação seguinte, com o que ele citasse.
"""

import hashlib
import hmac
import json
import os
import re
import signal
import sqlite3
import subprocess
import sys
import threading
import time
import traceback
import urllib.error
import urllib.request
from contextlib import contextmanager
from datetime import datetime, timedelta, timezone
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

PORTA = int(os.environ.get("PORTA", "8080"))
DADOS = os.environ.get("DADOS", "/dados")
SEGREDOS = os.environ.get("SEGREDOS", "/run/segredos")
MCP_URL = os.environ.get("MCP_URL", "http://mcp:8000/mcp")
ENTREGA_URL = os.environ.get("ENTREGA_URL", "http://entrega-matrix:8080/enviar")
# Proxy por onde o `claude -p` sai para a API da Anthropic (ADR 0048). A
# rede do investigador é interna: sem ele, não há saída nenhuma.
SAIDA = os.environ.get("SAIDA", "http://saida:4750")
# O que existe para investigar, das variáveis do role (compose.yml.j2): os
# valores de servico no Prometheus e as fontes de logs, cada um com a sua
# descrição. Entra no prompt, e alvo ou fonte nova chega ao modelo sem mexer
# no prompt.md. As fontes checadas antes de gastar uma investigação saem
# daqui, pelo uid no Grafana: o Prometheus e um loki-<tenant> por fonte de
# logs (ADR 0041).
CATALOGO = json.loads(os.environ.get("CATALOGO") or "{}")
# O mesmo que o MCP impõe a toda consulta (--*-enforced-matchers).
AMBIENTE = os.environ.get("AMBIENTE", "producao")
SERVICOS = CATALOGO.get("servicos", {})
LOGS = CATALOGO.get("logs", {})
FONTES = ["prometheus"] + [f"loki-{tenant}" for tenant in LOGS]
# Tempo máximo de uma investigação. Passou, recebe SIGINT (que deixa o
# processo terminar o turno e devolver o que tem) e, 30 s depois, SIGKILL.
LIMITE_S = int(os.environ.get("LIMITE_S", "600"))
# Quanto a investigação simulada demora: dá tempo de reiniciar o serviço no
# meio dela, e com LIMITE_S menor, de ver o tempo esgotar.
SIMULACAO_S = float(os.environ.get("SIMULACAO_S", "5"))
# Alerta novo até este tempo depois do início de um incidente entra nele,
# sem investigação nova: um incidente gera vários alertas (erro no backend
# e no frontend, latência), e cada investigação custa.
JUNCAO_S = int(os.environ.get("JUNCAO_S", "1800"))
# Assinatura mais velha (ou mais nova) que isto é recusada: limita o
# reaproveitamento de um aviso capturado.
TOLERANCIA_S = int(os.environ.get("TOLERANCIA_S", "300"))
# A janela começa antes do disparo: entre a falha e o Firing passam a
# janela do rate, a espera da avaliação e o `for` da regra.
MARGEM_S = int(os.environ.get("MARGEM_S", "600"))
# O guardrail do Loki no MCP recusa consultas acima de 6 h.
JANELA_MAX_S = int(os.environ.get("JANELA_MAX_S", "21600"))

MODO = os.environ.get("MODO", "simulado")
APP = os.path.dirname(os.path.abspath(__file__))
CLAUDE = os.environ.get("CLAUDE", "claude")
# Fixado: o padrão do CLI muda com as versões, e o ensaio registra o modelo.
MODELO = os.environ.get("MODELO", "claude-opus-5-5")
# Teto por investigação, sobre a estimativa de custo do próprio CLI. Pode
# passar um pouco: ele confere depois de cada turno. Referência da etapa 2:
# US$ 0,43 a 0,95.
ORCAMENTO_USD = os.environ.get("ORCAMENTO_USD", "1.50")
# Erros de API que o stream-json marca em system/api_retry e que querem
# dizer credencial, não rede.
ERROS_DE_CREDENCIAL = {"authentication_failed", "oauth_org_not_allowed", "account_on_hold", "billing_error"}

CABECALHO_ASSINATURA = "X-Grafana-Alerting-Signature"
CABECALHO_TEMPO = "X-Grafana-Alerting-Timestamp"
CORPO_MAXIMO = 1024 * 1024
# A entrega aceita até 32 KiB de Markdown, mas o limite que vale é o do
# evento cifrado no Matrix (uns 2,7x o Markdown, até 60 KiB): 16 KiB cabem.
ENTREGA_MAXIMA = 16 * 1024
# A entrega suspensa (503) ou o matrix.org fora: tenta de novo por uns 15 min.
ENTREGA_TENTATIVAS = 6
ENTREGA_INTERVALO_S = 180
VERSAO_MCP = "2025-06-18"

# O que entra do aviso, e só depois de conferido. Anotações (o resumo do
# alerta) ficam de fora: são texto livre e não ajudam a escolher a janela. A
# exceção é a runbook_url, e dela só o nome do arquivo: o texto do runbook sai
# da imagem, nunca da URL (ADR 0071).
NOME = re.compile(r"[\w .:()-]{1,80}")
SERVICO = re.compile(r"[a-z0-9_-]{1,40}")
IMPRESSAO = re.compile(r"[0-9a-f]{1,32}")
RUNBOOK = re.compile(r"/runbooks/([a-z0-9-]{1,60})\.md")
RUNBOOKS = os.path.join(APP, "runbooks")
ALERTAS_DE_FONTE = {"DatasourceError", "DatasourceNoData"}

tem_trabalho = threading.Event()


def agora():
    return datetime.now(timezone.utc)


def iso(momento):
    return momento.isoformat(timespec="seconds").replace("+00:00", "Z")


def log(nivel, msg, **campos):
    linha = {"ts": iso(agora()), "nivel": nivel, "servico": "investigador", "msg": msg, **campos}
    print(json.dumps(linha, ensure_ascii=False), flush=True)


def segredo(nome):
    """Lido a cada uso: trocar o arquivo vale sem reiniciar (é assim que o
    teste de saída da credencial errada funciona, docs/observabilidade.md)."""
    with open(os.path.join(SEGREDOS, nome)) as arquivo:
        return arquivo.read().strip()


# --- estado ---------------------------------------------------------------

@contextmanager
def banco():
    """Uma conexão por operação, fechada no fim: o webhook e o trabalhador
    rodam em threads diferentes. O bloco é uma transação."""
    conexao = sqlite3.connect(os.path.join(DADOS, "estado.db"), timeout=10)
    conexao.row_factory = sqlite3.Row
    try:
        with conexao:
            yield conexao
    finally:
        conexao.close()


def criar_banco():
    os.makedirs(os.path.join(DADOS, "relatorios"), exist_ok=True)
    os.makedirs(os.path.join(DADOS, "transcricoes"), exist_ok=True)
    with banco() as conexao:
        conexao.execute("PRAGMA journal_mode=WAL")
        conexao.executescript(
            """
            CREATE TABLE IF NOT EXISTS incidentes (
                id INTEGER PRIMARY KEY,
                criado TEXT NOT NULL,
                estado TEXT NOT NULL DEFAULT 'pendente',
                resultado TEXT,
                motivo TEXT,
                janela_inicio TEXT,
                janela_fim TEXT,
                fontes TEXT,
                duracao_s REAL,
                entrega TEXT NOT NULL DEFAULT 'aguardando',
                tentativas INTEGER NOT NULL DEFAULT 0,
                ultima_tentativa TEXT
            );
            CREATE TABLE IF NOT EXISTS alertas (
                chave TEXT PRIMARY KEY,
                incidente INTEGER NOT NULL REFERENCES incidentes(id),
                nome TEXT NOT NULL,
                regra TEXT NOT NULL,
                servico TEXT,
                inicio TEXT NOT NULL,
                recebido TEXT NOT NULL,
                reenvios INTEGER NOT NULL DEFAULT 0,
                runbook TEXT
            );
            CREATE TABLE IF NOT EXISTS autorizacao (
                id INTEGER PRIMARY KEY CHECK (id = 1),
                saldo INTEGER NOT NULL,
                definida TEXT
            );
            INSERT OR IGNORE INTO autorizacao (id, saldo) VALUES (1, 0);
            """
        )
        # Colunas que o banco do lab ganhou depois; ficam para um banco
        # criado por uma versão anterior.
        existentes = {linha["name"] for linha in conexao.execute("PRAGMA table_info(incidentes)")}
        for coluna, tipo in (("custo_usd", "REAL"), ("turnos", "INTEGER"), ("ferramentas", "INTEGER")):
            if coluna not in existentes:
                conexao.execute(f"ALTER TABLE incidentes ADD COLUMN {coluna} {tipo}")
        if "runbook" not in {linha["name"] for linha in conexao.execute("PRAGMA table_info(alertas)")}:
            conexao.execute("ALTER TABLE alertas ADD COLUMN runbook TEXT")
        if "definida" not in {linha["name"] for linha in conexao.execute("PRAGMA table_info(autorizacao)")}:
            conexao.execute("ALTER TABLE autorizacao ADD COLUMN definida TEXT")


def retomar():
    """O que estava rodando quando o serviço caiu não volta a rodar sozinho:
    cada execução custa. Fica registrado e é avisado."""
    with banco() as conexao:
        interrompidos = conexao.execute(
            "UPDATE incidentes SET estado = 'terminado', resultado = 'interrompida',"
            " entrega = 'pendente' WHERE estado = 'rodando' RETURNING id"
        ).fetchall()
    for linha in interrompidos:
        log("aviso", "investigação interrompida pelo reinício", incidente=linha["id"])


# --- webhook --------------------------------------------------------------

def conferir_assinatura(cabecalhos, corpo):
    """Devolve None se a assinatura vale, ou o motivo da recusa."""
    chave = segredo("hmac")
    if not chave:
        return "sem_segredo"
    tempo = cabecalhos.get(CABECALHO_TEMPO, "")
    assinatura = cabecalhos.get(CABECALHO_ASSINATURA, "").strip().lower()
    if not tempo or not assinatura:
        return "sem_assinatura"
    try:
        segundos = int(tempo)
    except ValueError:
        return "tempo_invalido"
    if segundos > 10**11:  # em milissegundos
        segundos //= 1000
    if abs(time.time() - segundos) > TOLERANCIA_S:
        return "tempo_fora"
    esperada = hmac.new(chave.encode(), tempo.encode() + b":" + corpo, hashlib.sha256).hexdigest()
    if not hmac.compare_digest(esperada, assinatura.removeprefix("sha256=")):
        return "assinatura_errada"
    return None


def ler_momento(texto):
    try:
        momento = datetime.fromisoformat(texto)
    except (TypeError, ValueError):
        return None
    if momento.tzinfo is None:
        return None
    return momento.astimezone(timezone.utc)


def achar_runbook(alerta):
    """O nome do runbook do alerta, se a imagem tiver um com esse nome."""
    achado = RUNBOOK.search(str((alerta.get("annotations") or {}).get("runbook_url", "")))
    if achado and os.path.isfile(os.path.join(RUNBOOKS, f"{achado[1]}.md")):
        return achado[1]
    return None


def validar(alerta):
    if alerta.get("status") != "firing":
        return None
    rotulos = alerta.get("labels") or {}
    nome = str(rotulos.get("alertname", ""))
    regra = str(rotulos.get("rulename", nome))
    servico = rotulos.get("servico")
    impressao = str(alerta.get("fingerprint", ""))
    inicio = ler_momento(alerta.get("startsAt"))
    if not (NOME.fullmatch(nome) and NOME.fullmatch(regra) and IMPRESSAO.fullmatch(impressao) and inicio):
        return None
    if servico is not None and not SERVICO.fullmatch(str(servico)):
        return None
    return {"chave": f"{impressao}|{iso(inicio)}", "nome": nome, "regra": regra,
            "servico": servico, "inicio": iso(inicio), "runbook": achar_runbook(alerta)}


def registrar(alertas):
    """Cada alerta novo vai para o incidente aberto há menos de JUNCAO_S ou
    abre um. Devolve a contagem por destino."""
    contagem = {"novos": 0, "anexados": 0, "duplicados": 0}
    recebido = agora()
    with banco() as conexao:
        for alerta in alertas:
            existe = conexao.execute(
                "UPDATE alertas SET reenvios = reenvios + 1 WHERE chave = ? RETURNING incidente",
                (alerta["chave"],),
            ).fetchone()
            if existe:
                contagem["duplicados"] += 1
                log("info", "alerta repetido", incidente=existe["incidente"], alerta=alerta["nome"],
                    alvo=alerta["servico"])
                continue
            limite = iso(recebido - timedelta(seconds=JUNCAO_S))
            aberto = conexao.execute(
                "SELECT id, estado FROM incidentes WHERE criado >= ? ORDER BY id DESC LIMIT 1",
                (limite,),
            ).fetchone()
            if aberto:
                incidente = aberto["id"]
                contagem["anexados" if aberto["estado"] != "pendente" else "novos"] += 1
                destino = "anexado" if aberto["estado"] != "pendente" else "no incidente pendente"
            else:
                incidente = conexao.execute(
                    "INSERT INTO incidentes (criado) VALUES (?) RETURNING id", (iso(recebido),)
                ).fetchone()["id"]
                contagem["novos"] += 1
                destino = "incidente novo"
            conexao.execute(
                "INSERT INTO alertas (chave, incidente, nome, regra, servico, inicio, recebido, runbook)"
                " VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
                (alerta["chave"], incidente, alerta["nome"], alerta["regra"], alerta["servico"],
                 alerta["inicio"], iso(recebido), alerta["runbook"]),
            )
            log("aviso", "alerta registrado", incidente=incidente, destino=destino,
                alerta=alerta["nome"], regra=alerta["regra"], alvo=alerta["servico"], inicio=alerta["inicio"])
    tem_trabalho.set()
    return contagem


class Handler(BaseHTTPRequestHandler):
    server_version = "investigador"

    def log_message(self, *args):
        pass

    def responder(self, status, corpo):
        dados = json.dumps(corpo).encode()
        self.send_response(status)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(dados)))
        self.end_headers()
        self.wfile.write(dados)

    def do_GET(self):
        if self.path == "/healthz":
            self.responder(200, {"ok": True})
        else:
            self.responder(404, {"erro": "rota inexistente"})

    def do_POST(self):
        if self.path != "/alerta":
            self.responder(404, {"erro": "rota inexistente"})
            return
        tamanho = int(self.headers.get("Content-Length") or 0)
        if not 0 < tamanho <= CORPO_MAXIMO:
            self.responder(413, {"erro": "corpo vazio ou grande demais"})
            return
        corpo = self.rfile.read(tamanho)
        # A assinatura vem antes de interpretar o corpo: JSON de quem não
        # assinou nem chega ao parser.
        recusa = conferir_assinatura(self.headers, corpo)
        if recusa:
            log("aviso", "webhook recusado", motivo=recusa)
            self.responder(401, {"erro": recusa})
            return
        try:
            evento = json.loads(corpo)
            brutos = evento.get("alerts", [])
        except (ValueError, AttributeError):
            self.responder(400, {"erro": "corpo não é o JSON do Grafana"})
            return
        validos = [a for a in map(validar, brutos) if a]
        contagem = registrar(validos)
        contagem["ignorados"] = len(brutos) - len(validos)
        log("info", "webhook aceito", **contagem)
        self.responder(202, contagem)


# --- MCP ------------------------------------------------------------------

class McpCredencial(Exception):
    pass


class McpIndisponivel(Exception):
    pass


def mcp_postar(corpo, token, sessao=None):
    """Transporte streamable-http, como o investigacao/consultar.py."""
    cabecalhos = {
        "Authorization": f"Bearer {token}",
        "Content-Type": "application/json",
        "Accept": "application/json, text/event-stream",
        "MCP-Protocol-Version": VERSAO_MCP,
    }
    if sessao:
        cabecalhos["Mcp-Session-Id"] = sessao
    pedido = urllib.request.Request(MCP_URL, json.dumps(corpo).encode(), cabecalhos)
    try:
        with urllib.request.urlopen(pedido, timeout=30) as resposta:
            texto = resposta.read().decode()
            id_sessao = resposta.headers.get("Mcp-Session-Id")
    except urllib.error.HTTPError as erro:
        if erro.code in (401, 403):
            raise McpCredencial(f"HTTP {erro.code}") from erro
        raise McpIndisponivel(f"HTTP {erro.code}") from erro
    except (urllib.error.URLError, TimeoutError, OSError) as erro:
        raise McpIndisponivel(type(erro).__name__) from erro
    if not texto.strip():
        return id_sessao, None
    if texto.lstrip().startswith("{"):
        return id_sessao, json.loads(texto)
    for linha in texto.splitlines():
        if linha.startswith("data:"):
            mensagem = json.loads(linha[5:])
            if "id" in mensagem:
                return id_sessao, mensagem
    return id_sessao, None


def mcp_chamadas(chamadas):
    """Abre uma sessão e faz as chamadas. Devolve {nome: (ok, detalhe)}."""
    token = segredo("mcp-token")
    sessao, _ = mcp_postar({
        "jsonrpc": "2.0", "id": 1, "method": "initialize",
        "params": {"protocolVersion": VERSAO_MCP, "capabilities": {},
                   "clientInfo": {"name": "investigador", "version": "1"}},
    }, token)
    mcp_postar({"jsonrpc": "2.0", "method": "notifications/initialized"}, token, sessao)
    resultados = {}
    for numero, (nome, ferramenta, argumentos) in enumerate(chamadas, start=2):
        _, resposta = mcp_postar({"jsonrpc": "2.0", "id": numero, "method": "tools/call",
                                  "params": {"name": ferramenta, "arguments": argumentos}}, token, sessao)
        if resposta is None or "error" in resposta:
            detalhe = (resposta or {}).get("error", {}).get("message", "sem resposta")
            resultados[nome] = (False, str(detalhe)[:200])
            continue
        resultado = resposta.get("result", {})
        texto = " ".join(str(b.get("text", "")) for b in resultado.get("content", []))
        resultados[nome] = (not resultado.get("isError"), texto[:200])
    return resultados


def checar_fontes():
    """Antes de gastar uma investigação: cada fonte responde pelo MCP? Sem
    modelo no meio, uma consulta mínima por fonte; resultado vazio conta como
    resposta. Levanta McpCredencial ou McpIndisponivel."""
    fim = agora()
    inicio = fim - timedelta(minutes=5)
    chamadas = []
    for fonte in FONTES:
        if fonte.startswith("loki"):
            # Valor exato: o guardrail de custo do MCP recusa seletor que
            # pega tudo, como {ambiente=~".+"} (conferido na produção).
            chamadas.append((fonte, "query_loki_logs",
                             {"datasourceUid": fonte, "logql": f'{{ambiente="{AMBIENTE}"}}',
                              "startRfc3339": iso(inicio), "endRfc3339": iso(fim), "limit": 1}))
        else:
            chamadas.append((fonte, "query_prometheus",
                             {"datasourceUid": fonte, "expr": "up", "queryType": "instant",
                              "startTime": "now", "endTime": "now"}))
    return mcp_chamadas(chamadas)


# --- investigação ----------------------------------------------------------

def consumir_autorizacao():
    with banco() as conexao:
        linha = conexao.execute(
            "UPDATE autorizacao SET saldo = saldo - 1 WHERE id = 1 AND saldo > 0 RETURNING saldo, definida"
        ).fetchone()
    return None if linha is None else (linha["saldo"], linha["definida"])


def devolver_autorizacao(definida):
    """Devolve a autorização de uma investigação em que o modelo não chegou a
    trabalhar. Só se o saldo não foi redefinido no meio: um `autorizar 0`
    durante ela continua valendo."""
    with banco() as conexao:
        return conexao.execute(
            "UPDATE autorizacao SET saldo = saldo + 1 WHERE id = 1 AND definida IS ? RETURNING saldo",
            (definida,)).fetchone() is not None


def executar(comando, ambiente, entrada=None):
    """Um processo à parte, com tempo limite. Passou, SIGINT (o `claude -p`
    termina o turno e devolve o resultado) e, 30 s depois, SIGKILL.
    Devolve (código, saída, erro, esgotou)."""
    processo = subprocess.Popen(
        comando, stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
        text=True, cwd="/vazio" if os.path.isdir("/vazio") else None,
        env={"PATH": os.environ.get("PATH", ""), **ambiente},
    )
    try:
        saida, erro = processo.communicate(entrada, timeout=LIMITE_S)
        return processo.returncode, saida, erro, False
    except subprocess.TimeoutExpired:
        processo.send_signal(signal.SIGINT)
        try:
            saida, erro = processo.communicate(timeout=30)
        except subprocess.TimeoutExpired:
            processo.kill()
            saida, erro = processo.communicate()
        return processo.returncode, saida, erro, True


def ler_runbooks(alertas):
    """Os runbooks dos alertas, uma vez cada, na ordem dos alertas. O título
    de cada um desce dois níveis, para caber na seção do prompt."""
    textos = []
    for nome in dict.fromkeys(a["runbook"] for a in alertas if a.get("runbook")):
        try:
            with open(os.path.join(RUNBOOKS, f"{nome}.md")) as arquivo:
                texto = arquivo.read().strip()
        except FileNotFoundError:
            # O incidente esperava quando a imagem trocou, e o runbook saiu.
            continue
        textos.append(re.sub(r"(?m)^#(?=#* )", "###", texto))
    return "\n\n".join(textos) or "Nenhum runbook para estes alertas."


def montar_prompt(entrada):
    alertas = []
    for alerta in entrada["alertas"]:
        linha = f"- {alerta['nome']}"
        if alerta["regra"] != alerta["nome"]:
            linha += f" (regra {alerta['regra']})"
        if alerta["servico"]:
            linha += f", serviço {alerta['servico']}"
        alertas.append(linha + f", disparou às {alerta['inicio']}")
    if entrada["fontes_ausentes"]:
        fontes = ("Na checagem feita antes desta investigação, não responderam: "
                  + ", ".join(entrada["fontes_ausentes"]) + ". Conte com essa lacuna.")
    else:
        fontes = "Na checagem feita antes desta investigação, Prometheus e Loki responderam."
    catalogo = ["- Prometheus (fonte `prometheus`), com o serviço no rótulo `servico`:"]
    catalogo += [f"  - `{servico}`: {descricao}" for servico, descricao in SERVICOS.items()] \
        or ["  - a lista não veio; veja pelas ferramentas"]
    if LOGS:
        catalogo.append("- Loki, uma fonte por origem dos logs:")
        catalogo += [f"  - `loki-{tenant}`: {descricao}" for tenant, descricao in LOGS.items()]
    with open(os.path.join(APP, "prompt.md")) as arquivo:
        modelo = arquivo.read()
    return (modelo.replace("{{CATALOGO}}", "\n".join(catalogo))
            .replace("{{ALERTAS}}", "\n".join(alertas))
            .replace("{{INICIO}}", entrada["janela"][0]).replace("{{FIM}}", entrada["janela"][1])
            .replace("{{FONTES}}", fontes)
            .replace("{{RUNBOOKS}}", ler_runbooks(entrada["alertas"])))


def rodar_claude(entrada):
    """O `claude -p` só com o MCP. O HOME e a configuração são os da imagem,
    vazios: nada de CLAUDE.md, plugin, hook ou configuração de alguém
    (infra#138). A transcrição inteira fica no volume, nunca no log."""
    comando = [
        CLAUDE, "-p", montar_prompt(entrada),
        "--model", MODELO,
        "--mcp-config", os.path.join(APP, "mcp.json"), "--strict-mcp-config",
        "--tools", "", "--allowedTools", "mcp__grafana",
        "--disable-slash-commands", "--no-session-persistence",
        "--max-budget-usd", ORCAMENTO_USD,
        "--output-format", "stream-json", "--verbose",
    ]
    ambiente = {
        "HOME": os.environ.get("HOME", "/home/investigador"),
        "CLAUDE_CONFIG_DIR": os.environ.get("CLAUDE_CONFIG_DIR", "/home/investigador/.claude"),
        "CLAUDE_CODE_OAUTH_TOKEN": segredo("claude-token"),
        "MCP_TOKEN": segredo("mcp-token"),
        # Nada sai além das chamadas ao modelo: sem atualização, telemetria,
        # relatório de erro nem busca de feature flags. DISABLE_UPDATES
        # também trava `claude update`; o DISABLE_AUTOUPDATER sozinho não.
        "CLAUDE_CODE_DISABLE_NONESSENTIAL_TRAFFIC": "1",
        "DISABLE_UPDATES": "1",
        # A única saída da rede do investigador (ADR 0048). O MCP fala HTTP
        # na rede interna, direto; o NO_PROXY garante isso mesmo se o CLI
        # passar a usar o proxy também para http.
        "HTTPS_PROXY": SAIDA,
        "NO_PROXY": "mcp,localhost,127.0.0.1",
    }
    codigo, saida, erro, esgotou = executar(comando, ambiente)
    with open(os.path.join(DADOS, "transcricoes", f"{entrada['incidente']}.jsonl"), "w") as arquivo:
        arquivo.write(saida or "")

    eventos = []
    for linha in (saida or "").splitlines():
        try:
            eventos.append(json.loads(linha))
        except ValueError:
            pass
    inicio = next((e for e in eventos if e.get("type") == "system" and e.get("subtype") == "init"), {})
    final = next((e for e in reversed(eventos) if e.get("type") == "result"), None)
    erros_api = {e.get("error") for e in eventos if e.get("type") == "system" and e.get("subtype") == "api_retry"}
    metricas = {
        "custo_usd": (final or {}).get("total_cost_usd"),
        "turnos": (final or {}).get("num_turns"),
        "ferramentas": sum(1 for e in eventos if e.get("type") == "assistant"
                           for b in e.get("message", {}).get("content", []) if b.get("type") == "tool_use"),
    }
    servidores = {s.get("name"): s.get("status") for s in inicio.get("mcp_servers", [])}
    texto = (final or {}).get("result") or ""

    if esgotou:
        return "tempo_esgotado", f"passou de {LIMITE_S} s", texto, metricas
    if final is None:
        if erros_api & ERROS_DE_CREDENCIAL:
            return "falhou", "claude_credencial", "", metricas
        return "falhou", "claude_sem_resultado", (erro or "")[-500:], metricas
    if servidores.get("grafana") not in (None, "connected", "pending"):
        return "falhou", "mcp_indisponivel", texto, metricas
    subtipo = final.get("subtype") or ""
    if subtipo == "success" and not final.get("is_error"):
        return "concluida", None, texto, metricas
    if "budget" in subtipo:
        return "teto_custo", f"passou de US$ {ORCAMENTO_USD}", texto, metricas
    if erros_api & ERROS_DE_CREDENCIAL or re.search(r"auth|401|oauth|log ?in", texto.lower()):
        return "falhou", "claude_credencial", texto[:300], metricas
    if subtipo == "success":
        # O CLI encerra assim, com is_error, quando a chamada à API falha.
        return "falhou", "claude_api", texto[:300], metricas
    return "falhou", f"claude_{subtipo or 'erro'}", texto[:300], metricas


def rodar(entrada):
    """Devolve (resultado, motivo, saída, métricas)."""
    if MODO == "claude":
        return rodar_claude(entrada)
    codigo, saida, erro, esgotou = executar(
        [sys.executable, os.path.abspath(__file__), "simular"],
        {"SIMULACAO_S": str(SIMULACAO_S)}, json.dumps(entrada))
    if esgotou:
        return "tempo_esgotado", f"passou de {LIMITE_S} s", saida, {}
    if codigo != 0:
        return "falhou", "investigacao", (erro or "")[-500:], {}
    return "concluida", None, saida, {}


def investigar(incidente):
    """Decide e roda. Devolve os campos que fecham o incidente e o texto do
    relatório."""
    with banco() as conexao:
        alertas = [dict(a) for a in conexao.execute(
            "SELECT nome, regra, servico, inicio, runbook FROM alertas WHERE incidente = ? ORDER BY inicio",
            (incidente,))]
    fim = agora()
    inicio = min(ler_momento(a["inicio"]) for a in alertas) - timedelta(seconds=MARGEM_S)
    inicio = max(inicio, fim - timedelta(seconds=JANELA_MAX_S))
    campos = {"janela_inicio": iso(inicio), "janela_fim": iso(fim)}
    corpo = ""

    try:
        fontes = checar_fontes()
    except McpCredencial as erro:
        return {**campos, "resultado": "falhou", "motivo": "mcp_credencial", "fontes": str(erro)}, alertas, corpo
    except McpIndisponivel as erro:
        return {**campos, "resultado": "falhou", "motivo": "mcp_indisponivel", "fontes": str(erro)}, alertas, corpo
    campos["fontes"] = json.dumps({n: {"ok": ok, "detalhe": d} for n, (ok, d) in fontes.items()},
                                  ensure_ascii=False)
    ausentes = [n for n, (ok, _) in fontes.items() if not ok]

    if all(a["nome"] in ALERTAS_DE_FONTE for a in alertas):
        return {**campos, "resultado": "fonte_ausente", "motivo": "só alertas de fonte"}, alertas, corpo
    if len(ausentes) == len(fontes):
        return {**campos, "resultado": "fonte_ausente", "motivo": "nenhuma fonte respondeu"}, alertas, corpo

    autorizacao = consumir_autorizacao()
    if autorizacao is None:
        return {**campos, "resultado": "nao_autorizado", "motivo": "saldo zero"}, alertas, corpo
    saldo, definida = autorizacao
    log("info", "investigação iniciada", incidente=incidente, saldo_restante=saldo, modo=MODO)

    entrada = {"incidente": incidente, "janela": [campos["janela_inicio"], campos["janela_fim"]],
               "alertas": alertas, "fontes_ausentes": ausentes}
    comeco = time.monotonic()
    resultado, motivo, corpo, metricas = rodar(entrada)
    campos["duracao_s"] = round(time.monotonic() - comeco, 1)
    campos.update(metricas)
    # Custo ausente não é custo zero: sem o evento final do CLI, não se sabe
    # quanto gastou, e a autorização fica gasta.
    if resultado == "falhou" and metricas.get("custo_usd") == 0 and metricas.get("ferramentas") == 0 \
            and devolver_autorizacao(definida):
        log("info", "autorização devolvida", incidente=incidente, motivo=motivo)
    if resultado == "concluida" and ausentes:
        resultado, motivo = "parcial", "sem " + ", ".join(ausentes)
    return {**campos, "resultado": resultado, "motivo": motivo}, alertas, corpo


def relatorio(incidente, campos, alertas, corpo):
    linhas = [f"# Incidente {incidente}: {campos['resultado']}", ""]
    if campos.get("motivo"):
        linhas.append(f"- Motivo: {campos['motivo']}")
    if campos.get("janela_inicio"):
        linhas.append(f"- Janela: {campos['janela_inicio']} a {campos['janela_fim']} (UTC)")
    for alerta in alertas:
        alvo = f" ({alerta['servico']})" if alerta["servico"] else ""
        regra = f" [{alerta['regra']}]" if alerta["regra"] != alerta["nome"] else ""
        linhas.append(f"- Alerta: {alerta['nome']}{regra}{alvo}, desde {alerta['inicio']}")
    for nome in dict.fromkeys(a["runbook"] for a in alertas if a.get("runbook")):
        linhas.append(f"- Runbook: {nome}")
    if campos.get("fontes"):
        try:
            for nome, fonte in json.loads(campos["fontes"]).items():
                estado = "ok" if fonte["ok"] else f"erro: {fonte['detalhe']}"
                linhas.append(f"- Fonte {nome}: {estado}")
        except ValueError:
            linhas.append(f"- Fontes: {campos['fontes']}")
    if campos.get("duracao_s") is not None:
        linhas.append(f"- Duração: {campos['duracao_s']} s")
    if campos.get("custo_usd") is not None:
        linhas.append(f"- Custo estimado: US$ {campos['custo_usd']:.2f}, {campos.get('turnos')} turnos,"
                      f" {campos.get('ferramentas')} chamadas de ferramenta ({MODELO})")
    if corpo:
        linhas += ["", corpo.strip()]
    return "\n".join(linhas) + "\n"


def processar(incidente):
    with banco() as conexao:
        conexao.execute("UPDATE incidentes SET estado = 'rodando' WHERE id = ?", (incidente,))
    try:
        campos, alertas, corpo = investigar(incidente)
    except Exception as erro:  # noqa: BLE001 - o incidente não pode ficar em rodando
        # Sem isto, ele ficaria em rodando, sem relatório, e juntaria em
        # silêncio os alertas dos 30 min seguintes. O tipo e a pilha
        # (arquivo, linha, função) vão ao log; o texto do erro pode trazer
        # conteúdo do evento, e fica de fora.
        pilha = [f"{os.path.basename(quadro.filename)}:{quadro.lineno}:{quadro.name}"
                 for quadro in traceback.extract_tb(erro.__traceback__)]
        log("erro", "falha na investigação", incidente=incidente, erro=type(erro).__name__, pilha=pilha)
        with banco() as conexao:
            alertas = [dict(a) for a in conexao.execute(
                "SELECT nome, regra, servico, inicio, runbook FROM alertas WHERE incidente = ? ORDER BY inicio",
                (incidente,))]
        campos, corpo = {"resultado": "falhou", "motivo": f"erro_interno ({type(erro).__name__})"}, ""
    texto = relatorio(incidente, campos, alertas, corpo)
    caminho = os.path.join(DADOS, "relatorios", f"{incidente}.md")
    with open(caminho, "w") as arquivo:
        arquivo.write(texto)
    with banco() as conexao:
        conexao.execute(
            "UPDATE incidentes SET estado = 'terminado', entrega = 'pendente', resultado = :resultado,"
            " motivo = :motivo, janela_inicio = :janela_inicio, janela_fim = :janela_fim,"
            " fontes = :fontes, duracao_s = :duracao_s, custo_usd = :custo_usd, turnos = :turnos,"
            " ferramentas = :ferramentas WHERE id = :id",
            {"motivo": None, "janela_inicio": None, "janela_fim": None, "fontes": None, "duracao_s": None,
             "custo_usd": None, "turnos": None, "ferramentas": None, **campos, "id": incidente},
        )
    log("aviso" if campos["resultado"] != "concluida" else "info", "incidente terminado",
        incidente=incidente, resultado=campos["resultado"], motivo=campos.get("motivo"),
        duracao_s=campos.get("duracao_s"), custo_usd=campos.get("custo_usd"), turnos=campos.get("turnos"))


def entregar(incidente):
    """Manda o relatório à entrega-matrix, que o posta cifrado na sala (ADR
    0047). O arquivo inteiro fica no volume; a mensagem é cortada abaixo do
    limite de um evento do Matrix. Nada do texto vai para o log."""
    caminho = os.path.join(DADOS, "relatorios", f"{incidente}.md")
    try:
        with open(caminho) as arquivo:
            texto = arquivo.read()
    except FileNotFoundError:
        with banco() as conexao:
            linha = conexao.execute("SELECT resultado FROM incidentes WHERE id = ?", (incidente,)).fetchone()
        texto = f"# Incidente {incidente}: {linha['resultado']}\n\nSem relatório gravado.\n"
    dados = texto.encode()
    if len(dados) > ENTREGA_MAXIMA:
        nota = f"\n\n(cortado; inteiro em relatorios/{incidente}.md no volume do investigador)\n".encode()
        texto = dados[:ENTREGA_MAXIMA - len(nota)].decode(errors="ignore") + nota.decode()
    pedido = urllib.request.Request(
        ENTREGA_URL, data=json.dumps({"markdown": texto}).encode(), method="POST",
        headers={"Content-Type": "application/json"})
    with banco() as conexao:
        tentativa = conexao.execute(
            "UPDATE incidentes SET tentativas = tentativas + 1, ultima_tentativa = ? WHERE id = ?"
            " RETURNING tentativas", (iso(agora()), incidente)).fetchone()["tentativas"]
    try:
        # Sem proxy: a entrega está na rede interna, e o investigador não
        # tem HTTPS_PROXY no ambiente dele, só no do `claude -p`.
        with urllib.request.urlopen(pedido, timeout=60):
            pass
        estado = "entregue"
    except (urllib.error.URLError, TimeoutError, OSError) as erro:
        codigo = getattr(erro, "code", None)
        # 400 e 413 não mudam tentando de novo: o relatório é que não serve.
        definitivo = codigo in (400, 413) or tentativa >= ENTREGA_TENTATIVAS
        estado = "falhou" if definitivo else "pendente"
        log("aviso", "entrega falhou", incidente=incidente, tentativa=tentativa, erro=type(erro).__name__,
            codigo=codigo)
    with banco() as conexao:
        conexao.execute("UPDATE incidentes SET entrega = ? WHERE id = ?", (estado, incidente))
    if estado == "entregue":
        log("info", "relatório entregue", incidente=incidente, tentativa=tentativa)


def trabalhar():
    """Um trabalhador só: uma investigação por vez."""
    while True:
        tem_trabalho.clear()
        try:
            limite = iso(agora() - timedelta(seconds=ENTREGA_INTERVALO_S))
            with banco() as conexao:
                pendente = conexao.execute(
                    "SELECT id FROM incidentes WHERE estado = 'pendente' ORDER BY id LIMIT 1").fetchone()
                entrega = conexao.execute(
                    "SELECT id FROM incidentes WHERE entrega = 'pendente'"
                    " AND (ultima_tentativa IS NULL OR ultima_tentativa <= ?) ORDER BY id LIMIT 1",
                    (limite,)).fetchone()
            if pendente:
                processar(pendente["id"])
                continue
            if entrega:
                entregar(entrega["id"])
                continue
        except Exception as erro:  # noqa: BLE001 - o trabalhador não pode morrer
            log("erro", "falha no trabalhador", detalhe=repr(erro)[:300])
        tem_trabalho.wait(timeout=10)


# --- subcomandos ------------------------------------------------------------

def simular():
    """A investigação de mentira: lê o pedido, espera e escreve um relatório
    que diz que nenhum modelo foi chamado."""
    pedido = json.load(sys.stdin)
    try:
        time.sleep(SIMULACAO_S)
    except KeyboardInterrupt:
        print("Investigação simulada interrompida pelo limite de tempo.")
        sys.exit(130)
    print("## Investigação simulada\n")
    print("Nenhum modelo foi chamado (MODO=simulado). O pedido que a investigação recebeu:\n")
    print(f"- Janela: {pedido['janela'][0]} a {pedido['janela'][1]}")
    print(f"- Alertas: {len(pedido['alertas'])}")
    if pedido["fontes_ausentes"]:
        print(f"- Fontes ausentes: {', '.join(pedido['fontes_ausentes'])}")


def servir():
    # O Grafana troca uma variável ausente no provisionamento por texto
    # vazio, e assinaria com chave vazia. Aqui, sem segredo, nem sobe.
    try:
        chave = segredo("hmac")
    except FileNotFoundError:
        chave = ""
    if not chave:
        raise SystemExit("segredo do webhook ausente ou vazio: o investigador não sobe sem ele")
    criar_banco()
    retomar()
    threading.Thread(target=trabalhar, daemon=True).start()
    log("info", "investigador iniciado", porta=PORTA, modo=MODO, limite_s=LIMITE_S, juncao_s=JUNCAO_S,
        orcamento_usd=ORCAMENTO_USD if MODO == "claude" else None)
    ThreadingHTTPServer(("0.0.0.0", PORTA), Handler).serve_forever()


def saude():
    """Para o healthcheck do compose: a imagem não tem curl."""
    try:
        with urllib.request.urlopen(f"http://127.0.0.1:{PORTA}/healthz", timeout=5) as resposta:
            sys.exit(0 if resposta.status == 200 else 1)
    except (urllib.error.URLError, TimeoutError, OSError):
        sys.exit(1)


def conferir_saida():
    """O isolamento da rede, visto de dentro (ADR 0048): pelo proxy, a API da
    Anthropic responde e outro domínio é recusado; sem ele, não há saída.
    Imprime o que viu e sai com 0 só se as três coisas valerem. Não manda
    credencial nenhuma: um 401 ou 404 da API já prova o caminho."""
    def tentar(url, proxy):
        abridor = urllib.request.build_opener(urllib.request.ProxyHandler(
            {"https": proxy} if proxy else {}))
        try:
            with abridor.open(url, timeout=15) as resposta:
                return f"HTTP {resposta.status}"
        except urllib.error.HTTPError as erro:
            return f"HTTP {erro.code}"
        except (urllib.error.URLError, TimeoutError, OSError) as erro:
            return f"sem conexão: {getattr(erro, 'reason', erro)}"
    vistos = {
        "anthropic_pelo_proxy": tentar("https://api.anthropic.com/", SAIDA),
        "outro_pelo_proxy": tentar("https://example.com/", SAIDA),
        "anthropic_direto": tentar("https://api.anthropic.com/", None),
    }
    ok = (vistos["anthropic_pelo_proxy"].startswith("HTTP")
          and "407" in vistos["outro_pelo_proxy"]
          and not vistos["anthropic_direto"].startswith("HTTP"))
    print(json.dumps({"ok": ok, **vistos}, ensure_ascii=False))
    sys.exit(0 if ok else 1)


def conferir_fontes():
    """A mesma checagem de antes de cada investigação, sem modelo: o token
    do MCP, o do Grafana e cada fonte. Sai com 0 só se todas responderem."""
    try:
        fontes = checar_fontes()
    except (McpCredencial, McpIndisponivel) as erro:
        print(json.dumps({"ok": False, "mcp": f"{type(erro).__name__}: {erro}"}, ensure_ascii=False))
        sys.exit(1)
    ok = all(resposta for resposta, _ in fontes.values())
    print(json.dumps({"ok": ok, **{n: ("ok" if r else d) for n, (r, d) in fontes.items()}},
                     ensure_ascii=False))
    sys.exit(0 if ok else 1)


def alerta_teste(nome, impressao):
    """Manda a este serviço um alerta assinado como o Grafana assina, para os
    testes de saída (docs/observabilidade.md). A mesma impressão duas vezes é
    o evento duplicado; DatasourceNoData é o alerta de fonte."""
    corpo = json.dumps({"alerts": [{
        "status": "firing",
        "labels": {"alertname": nome, "servico": "teste", "grafana_folder": "Teste"},
        "fingerprint": impressao,
        # A hora cheia: os dois envios do teste de duplicado têm a mesma
        # chave (impressão e início) mesmo caindo em minutos diferentes.
        "startsAt": iso(agora().replace(minute=0, second=0, microsecond=0)),
    }]}).encode()
    tempo = str(int(time.time()))
    assinatura = hmac.new(segredo("hmac").encode(), tempo.encode() + b":" + corpo, hashlib.sha256).hexdigest()
    pedido = urllib.request.Request(f"http://127.0.0.1:{PORTA}/alerta", corpo, {
        "Content-Type": "application/json", CABECALHO_ASSINATURA: assinatura, CABECALHO_TEMPO: tempo})
    with urllib.request.urlopen(pedido, timeout=10) as resposta:
        texto = resposta.read().decode()
    print(texto)
    contagem = json.loads(texto)
    if contagem.get("duplicados") and not contagem.get("novos") and not contagem.get("anexados"):
        print("aviso: lido como duplicado (mesma impressão nesta hora), sem incidente novo;"
              " para repetir o teste, troque a impressão", file=sys.stderr)


def autorizar(quantidade):
    criar_banco()
    with banco() as conexao:
        conexao.execute("UPDATE autorizacao SET saldo = ?, definida = ? WHERE id = 1",
                        (quantidade, agora().isoformat()))
    log("aviso", "autorizações definidas", saldo=quantidade)
    print(f"saldo: {quantidade}")


def estado():
    criar_banco()
    with banco() as conexao:
        saldo = conexao.execute("SELECT saldo FROM autorizacao").fetchone()["saldo"]
        incidentes = conexao.execute(
            "SELECT i.*, (SELECT count(*) FROM alertas a WHERE a.incidente = i.id) AS alertas,"
            " (SELECT coalesce(sum(reenvios), 0) FROM alertas a WHERE a.incidente = i.id) AS reenvios"
            " FROM incidentes i ORDER BY id DESC LIMIT 15").fetchall()
    print(f"autorizações: {saldo}")
    for i in incidentes:
        print(f"#{i['id']} {i['criado']} {i['estado']} resultado={i['resultado']} motivo={i['motivo']}"
              f" alertas={i['alertas']} reenvios={i['reenvios']} entrega={i['entrega']}"
              f" tentativas={i['tentativas']} duracao_s={i['duracao_s']} custo_usd={i['custo_usd']}"
              f" turnos={i['turnos']} ferramentas={i['ferramentas']}")


def main():
    argumentos = sys.argv[1:] or ["servir"]
    match argumentos:
        case ["servir"]:
            servir()
        case ["autorizar", quantidade] if quantidade.isdigit():
            autorizar(int(quantidade))
        case ["estado"]:
            estado()
        case ["saude"]:
            saude()
        case ["conferir-saida"]:
            conferir_saida()
        case ["conferir-fontes"]:
            conferir_fontes()
        case ["alerta-teste", nome, impressao] if IMPRESSAO.fullmatch(impressao):
            alerta_teste(nome, impressao)
        case ["simular"]:
            simular()
        case _:
            raise SystemExit(__doc__)


if __name__ == "__main__":
    main()
