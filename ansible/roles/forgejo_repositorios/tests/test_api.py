"""Exercita o playbook real contra uma API fictícia só em loopback."""
import copy
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import importlib.util
import json
import os
from pathlib import Path
import subprocess
import tempfile
import threading
from types import SimpleNamespace
import unittest

import yaml
from ansible.errors import AnsibleFilterError


ANSIBLE = Path(__file__).resolve().parents[3]
ROLE = Path(__file__).resolve().parents[1]
SPEC = importlib.util.spec_from_file_location('planejamento', ROLE / 'filter_plugins/forgejo_repositorios.py')
planejamento = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(planejamento)
REPOSITORIOS = yaml.safe_load((ANSIBLE / 'vars/forgejo-repositorios.yml').read_text())['forgejo_repositorios']
DESEJADO = next(r for r in REPOSITORIOS if r['name'] == 'infra')
LAB = next(r for r in REPOSITORIOS if r['name'] == 'lab')
CLAUDE_CONFIG = next(r for r in REPOSITORIOS if r['name'] == 'claude-config')
CARREIRA = next(r for r in REPOSITORIOS if r['name'] == 'carreira')
OPS = next(r for r in REPOSITORIOS if r['name'] == 'ops')
SITE = next(r for r in REPOSITORIOS if r['name'] == 'nextlevelcode.pro')
ANIMACOES = next(r for r in REPOSITORIOS if r['name'] == 'animacoes')
LIVRO2ABS = next(r for r in REPOSITORIOS if r['name'] == 'livro2abs')
CONTAS = next(r for r in REPOSITORIOS if r['name'] == 'contas-por-email')
TAREFAS = next(r for r in REPOSITORIOS if r['name'] == 'tarefas')
PREFIXO = '/api/v1/repos/nextlevelcode/infra'
TOKEN = 'token-ficticio-somente-testes'
ETIQUETAS = DESEJADO['labels']
CRIAR_ETIQUETAS = ['POST'] * len(ETIQUETAS)


class PlanejamentoTest(unittest.TestCase):
    def test_selecao_explicita_recusa_alvo_inexistente_ou_ambiguo(self):
        self.assertEqual(planejamento.selecionar(REPOSITORIOS, ['nextlevelcode/lab']), [LAB])
        self.assertEqual(planejamento.selecionar(REPOSITORIOS, []), REPOSITORIOS)
        for alvos in ['lab', ['nextlevelcode/inexistente'], ['nextlevelcode/lab'] * 2, [None]]:
            with self.subTest(alvos=alvos), self.assertRaises(AnsibleFilterError):
                planejamento.selecionar(REPOSITORIOS, alvos)

    def test_recusa_configuracao_ambigua_ou_incorreta(self):
        for campo, valor in [('enable_push', 'false'), ('required_approvals', True),
                             ('rule_name', '../main'), ('campo_futuro', True)]:
            with self.subTest(campo=campo):
                repo = copy.deepcopy(DESEJADO)
                repo['rules'][0][campo] = valor
                with self.assertRaises(AnsibleFilterError):
                    planejamento.validar([repo])
        with self.assertRaises(AnsibleFilterError):
            planejamento.validar([DESEJADO, DESEJADO])

    def test_normaliza_null_ordem_e_duplicatas_das_listas(self):
        repo = copy.deepcopy(DESEJADO)
        repo['rules'][0]['status_check_contexts'] = ['b', 'a', 'a']
        atual = copy.deepcopy(repo['rules'][0])
        atual['status_check_contexts'] = ['a', 'b']
        atual['push_whitelist_usernames'] = None
        membros = [{'item': {'key': 'agent'}, 'status': 204}]
        permissoes = [{'item': {'key': 'agent'}, 'status': 200, 'json': {'permission': 'write'}}]
        etiquetas = [{**e, 'id': i} for i, e in enumerate(ETIQUETAS)]
        self.assertFalse(planejamento.planejar(repo, [atual], membros, permissoes, {**repo['settings'], 'allow_squash_merge': True}, etiquetas)['changed'])
        del atual['enable_push']
        with self.assertRaises(AnsibleFilterError):
            planejamento.planejar(repo, [atual], membros, permissoes, {**repo['settings'], 'allow_squash_merge': True}, etiquetas)


class EtiquetasTest(unittest.TestCase):
    def test_todos_os_repositorios_declaram_as_mesmas_etiquetas(self):
        self.assertTrue(ETIQUETAS)
        for repo in REPOSITORIOS:
            with self.subTest(repo=repo['name']):
                self.assertEqual(repo['labels'], ETIQUETAS)

    def test_recusa_etiqueta_invalida_ou_duplicada(self):
        validas = copy.deepcopy(ETIQUETAS)
        casos = [
            validas + [validas[0]],
            [{**validas[0], 'color': 'vermelho'}],
            [{**validas[0], 'name': 'Prioridade Alta'}],
            [{**validas[0], 'campo_futuro': True}],
            [{'name': 'x', 'color': '#000000'}],
            [{'name': 'estudo', 'color': '#000000', 'description': '', 'exclusive': True}],
            [{**validas[0], 'exclusive': 'sim'}],
        ]
        for etiquetas in casos:
            with self.subTest(etiquetas=etiquetas), self.assertRaises(AnsibleFilterError):
                planejamento.validar([{**DESEJADO, 'labels': etiquetas}])

    def test_compara_cor_sem_cerquilha_e_nome_sem_caixa(self):
        atuais = [{'id': i + 1, 'name': e['name'].upper(), 'color': e['color'].lstrip('#').upper(),
                   'description': e['description'], 'exclusive': e.get('exclusive', False)}
                  for i, e in enumerate(ETIQUETAS)]
        atuais.append({'id': 99, 'name': 'outra', 'color': '000000', 'description': ''})
        plano = planejamento.planejar_etiquetas(ETIQUETAS, atuais)
        self.assertFalse(any(x['changed'] for x in plano))
        atuais[0]['color'] = 'ffffff'
        plano = planejamento.planejar_etiquetas(ETIQUETAS, atuais)
        self.assertEqual([x['fields'] for x in plano if x['changed']], [['color']])
        self.assertEqual(plano[0]['before']['id'], 1)
        atuais[0]['color'] = ETIQUETAS[0]['color'].lstrip('#')
        atuais[0]['exclusive'] = False
        plano = planejamento.planejar_etiquetas(ETIQUETAS, atuais)
        self.assertEqual([x['fields'] for x in plano if x['changed']], [['exclusive']])

    def test_recusa_resposta_ambigua_da_api(self):
        dupla = [{'id': 1, 'name': 'estudo', 'color': '000000'}, {'id': 2, 'name': 'Estudo', 'color': '000000'}]
        # Cabem as existentes, mas não junto com as que seriam criadas.
        cheia = [{'id': i, 'name': f'e{i}', 'color': '000000'}
                 for i in range(planejamento.LIMITE_ETIQUETAS - len(ETIQUETAS))]
        for atuais in [dupla, cheia, None, [{'name': 'estudo'}]]:
            with self.subTest(atuais=atuais), self.assertRaises(AnsibleFilterError):
                planejamento.planejar_etiquetas(ETIQUETAS, atuais)


class ApiFicticia(BaseHTTPRequestHandler):
    def log_message(self, *args):
        pass

    def responder(self, status, dados=None, total=None):
        corpo = json.dumps(dados).encode() if dados is not None else b''
        self.send_response(status)
        if total is not None:
            self.send_header('X-Total-Count', str(total))
        self.send_header('Content-Type', 'application/json')
        self.send_header('Content-Length', str(len(corpo)))
        self.end_headers()
        self.wfile.write(corpo)

    def atender(self):
        api = self.server
        api.chamadas.append((self.command, self.path))
        if self.headers.get('Authorization') != f'token {TOKEN}':
            return self.responder(401, {'message': TOKEN})
        partes = self.path.split('?')[0].split('/')
        if partes[:5] != ['', 'api', 'v1', 'repos', 'nextlevelcode'] or len(partes) < 6:
            return self.responder(404)
        nome = partes[5]
        estado = api.repositorios.get(nome)
        if estado is None:
            return self.responder(404)
        rota = '/' + '/'.join(partes[6:]) if len(partes) > 6 else ''
        if self.command == 'GET':
            if rota == '':
                return self.responder(200, {**estado.configuracao, 'permissions': {'admin': estado.admin}})
            if rota == '/branch_protections':
                return self.responder(200, list(estado.regras.values()))
            if rota == '/labels':
                todas = list(estado.etiquetas.values())
                return self.responder(200, todas[:estado.pagina], len(todas))
            if rota.startswith('/collaborators/'):
                usuario = rota.split('/')[2]
                if rota.endswith('/permission'):
                    return self.responder(200, {'permission': estado.membros.get(usuario, 'read')})
                return self.responder(204 if usuario in estado.membros else 404)
            return self.responder(404)
        corpo = json.loads(self.rfile.read(int(self.headers.get('Content-Length', 0))))
        api.snapshots_antes_de_escrever.append(bool(list(api.backup.glob(f'*/nextlevelcode_{nome}.json'))))
        if estado.negar:
            return self.responder(403, {'message': f'Erro fictício com segredo: {TOKEN}'})
        if self.command == 'PATCH' and rota == '':
            if not estado.ignorar_configuracao:
                estado.configuracao.update(corpo)
            return self.responder(200, estado.configuracao)
        if self.command == 'POST' and rota == '/branch_protections':
            if not estado.ignorar:
                estado.regras[corpo['rule_name']] = corpo
            return self.responder(201, corpo)
        if self.command == 'PATCH' and rota.startswith('/branch_protections/'):
            nome = rota.split('/')[2]
            estado.regras[nome].update(corpo)
            return self.responder(200, estado.regras[nome])
        if self.command == 'POST' and rota == '/labels':
            nova = {'exclusive': False, **corpo, 'id': len(estado.etiquetas) + 100,
                    'color': corpo['color'].lstrip('#')}
            if not estado.ignorar_etiqueta:
                estado.etiquetas[nova['id']] = nova
            return self.responder(201, nova)
        if self.command == 'PATCH' and rota.startswith('/labels/'):
            etiqueta = estado.etiquetas[int(rota.split('/')[2])]
            if not estado.ignorar_etiqueta:
                etiqueta.update({**corpo, 'color': corpo['color'].lstrip('#')})
            return self.responder(200, etiqueta)
        if self.command == 'PUT' and rota.startswith('/collaborators/'):
            if not estado.ignorar_colaborador:
                estado.membros[rota.split('/')[2]] = corpo['permission']
            return self.responder(204)
        return self.responder(404)

    do_GET = atender
    do_POST = atender
    do_PATCH = atender
    do_PUT = atender


class PlaybookTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(prefix='forgejo-repositorios-test-')
        self.addCleanup(self.tmp.cleanup)
        self.raiz = Path(self.tmp.name)
        self.api = ThreadingHTTPServer(('127.0.0.1', 0), ApiFicticia)
        def novo_estado():
            return SimpleNamespace(regras={}, membros={'outro': 'read'}, admin=True,
                                   negar=False, ignorar=False, ignorar_colaborador=False,
                                   ignorar_configuracao=False, ignorar_etiqueta=False,
                                   etiquetas={}, pagina=50,
                                   configuracao={**DESEJADO['settings'], 'allow_squash_merge': True,
                                                 'description': 'preservar'})
        self.infra = novo_estado()
        self.lab = novo_estado()
        self.claude_config = novo_estado()
        self.carreira = novo_estado()
        self.ops = novo_estado()
        self.site = novo_estado()
        self.animacoes = novo_estado()
        self.livro2abs = novo_estado()
        self.contas = novo_estado()
        self.tarefas = novo_estado()
        self.api.repositorios = {'infra': self.infra, 'lab': self.lab,
                                 'claude-config': self.claude_config,
                                 'carreira': self.carreira,
                                 'ops': self.ops,
                                 'nextlevelcode.pro': self.site,
                                 'animacoes': self.animacoes, 'livro2abs': self.livro2abs,
                                 'contas-por-email': self.contas,
                                 'tarefas': self.tarefas}
        self.api.chamadas = []
        self.api.backup = self.raiz / 'backup'
        self.api.snapshots_antes_de_escrever = []
        self.thread = threading.Thread(target=self.api.serve_forever, daemon=True)
        self.thread.start()
        self.addCleanup(self.fechar)

    def fechar(self):
        self.api.shutdown()
        self.api.server_close()
        self.thread.join()

    def executar(self, check=False, aplicar=True, extras=None, sucesso=True):
        variaveis = {
            'forgejo_repositorios_api_url': f'http://127.0.0.1:{self.api.server_port}/api/v1',
            'forgejo_repositorios_http_local': True,
            'forgejo_repositorios_segredos_ficticios': str(ROLE / 'tests/segredos.yml'),
            'forgejo_repositorios_backup_dir': str(self.raiz / 'backup'),
            'forgejo_repositorios_aplicar': aplicar,
            'forgejo_repositorios_alvos': ['nextlevelcode/infra'],
            **(extras or {}),
        }
        arquivo = self.raiz / 'variaveis.json'
        arquivo.write_text(json.dumps(variaveis))
        config = self.raiz / 'ansible.cfg'
        config.write_text('[defaults]\n')
        ambiente = {
            **{k: v for k, v in os.environ.items() if not k.startswith('ANSIBLE_')},
            'ANSIBLE_CONFIG': str(config),
            'ANSIBLE_ROLES_PATH': str(ANSIBLE / 'roles'),
            'ANSIBLE_LOCAL_TEMP': str(self.raiz / 'local'),
            'ANSIBLE_REMOTE_TEMP': str(self.raiz / 'remote'),
            'ANSIBLE_NOCOLOR': '1', 'ANSIBLE_STDOUT_CALLBACK': 'default',
            'ANSIBLE_INVENTORY_ENABLED': 'host_list',
        }
        comando = ['ansible-playbook', '-i', 'localhost,', 'playbooks/forgejo-repositorios.yml',
                   '-e', f'@{arquivo}'] + (['--check', '--diff'] if check else [])
        # Só pega travamento: o tempo cresce com cada repositório declarado.
        resultado = subprocess.run(comando, cwd=ANSIBLE, env=ambiente, text=True,
                                   capture_output=True, timeout=240)
        saida = resultado.stdout + resultado.stderr
        self.assertNotIn(TOKEN, saida, 'Credencial fictícia apareceu no log.')
        if sucesso:
            self.assertEqual(resultado.returncode, 0, saida)
        else:
            self.assertNotEqual(resultado.returncode, 0, saida)
        return saida

    def escritas(self):
        return [m for m, _ in self.api.chamadas if m != 'GET']

    def test_criacao_check_idempotencia_e_backup(self):
        self.executar(check=True)
        self.assertFalse(self.escritas())
        self.assertFalse((self.raiz / 'backup').exists())
        self.executar()
        self.assertEqual(self.escritas(), ['POST', 'PUT'] + CRIAR_ETIQUETAS)
        self.assertEqual(self.infra.regras['main'], DESEJADO['rules'][0])
        self.assertEqual(sorted(e['name'] for e in self.infra.etiquetas.values()),
                         sorted(e['name'] for e in ETIQUETAS))
        self.assertEqual(self.infra.membros, {'outro': 'read', 'agent': 'write'})
        backups = list((self.raiz / 'backup').glob('*/*.json'))
        self.assertEqual(len(backups), 1)
        self.assertEqual(backups[0].stat().st_mode & 0o777, 0o600)
        self.assertEqual(backups[0].parent.stat().st_mode & 0o777, 0o700)
        antes = json.loads(backups[0].read_text())['plan']
        self.assertIsNone(antes['rules'][0]['before'])
        self.assertFalse(antes['collaborators'][0]['before']['member'])
        self.assertNotIn(TOKEN, backups[0].read_text())
        self.assertTrue(all(self.api.snapshots_antes_de_escrever))
        self.api.chamadas.clear()
        self.assertIn('changed=0', self.executar())
        self.assertIn('changed=0', self.executar(check=True))
        self.assertFalse(self.escritas())
        self.assertEqual(len(list((self.raiz / 'backup').glob('*/*.json'))), 1)

    def test_aplica_padrao_de_merge_com_snapshot_e_idempotencia(self):
        anterior = {'default_merge_style': 'merge', 'default_delete_branch_after_merge': False}
        self.infra.configuracao.update(anterior)
        self.infra.regras['main'] = {'rule_name': 'main', 'enable_status_check': False}
        somente_settings = {**DESEJADO, 'rules': [], 'collaborators': {}, 'labels': []}
        extras = {'forgejo_repositorios': [somente_settings]}
        self.assertIn('changed=1', self.executar(check=True, extras=extras))
        self.assertFalse(self.escritas())
        self.assertFalse(self.api.backup.exists())

        self.executar(extras=extras)
        self.assertEqual(self.escritas(), ['PATCH'])
        self.assertFalse(self.infra.regras['main']['enable_status_check'])
        self.assertEqual(self.infra.configuracao, {
            **DESEJADO['settings'], 'allow_squash_merge': True, 'description': 'preservar',
        })
        snapshot, = self.api.backup.glob('*/*.json')
        self.assertEqual(json.loads(snapshot.read_text())['plan']['settings'],
                         {'before': anterior, 'patch': DESEJADO['settings']})
        self.assertTrue(all(self.api.snapshots_antes_de_escrever))
        self.api.chamadas.clear()
        self.assertIn('changed=0', self.executar(extras=extras))
        self.assertFalse(self.escritas())

    def test_detecta_sucesso_http_sem_gravar_preferencia(self):
        self.infra.configuracao['default_merge_style'] = 'merge'
        self.infra.regras['main'] = copy.deepcopy(DESEJADO['rules'][0])
        self.infra.ignorar_configuracao = True
        self.executar(sucesso=False)
        self.assertEqual(self.escritas(), ['PATCH'])
        self.assertNotIn('agent', self.infra.membros)

    def test_corrige_drift_e_preserva_o_que_nao_gerencia(self):
        atual = copy.deepcopy(DESEJADO['rules'][0])
        atual.update(enable_push=True, campo_futuro='preservar')
        self.infra.regras = {'main': atual, 'outra': {'rule_name': 'outra', 'enable_push': True}}
        self.infra.membros['agent'] = 'admin'
        self.executar(check=True)
        self.assertFalse(self.escritas())
        self.assertTrue(self.infra.regras['main']['enable_push'])
        self.executar()
        self.assertEqual(self.escritas(), ['PATCH', 'PUT'] + CRIAR_ETIQUETAS)
        self.assertFalse(self.infra.regras['main']['enable_push'])
        self.assertEqual(self.infra.regras['main']['campo_futuro'], 'preservar')
        self.assertTrue(self.infra.regras['outra']['enable_push'])
        self.assertEqual(self.infra.membros['agent'], 'write')

    def test_falha_http_interrompe_antes_de_conceder_acesso(self):
        self.infra.negar = True
        self.executar(sucesso=False)
        self.assertEqual(self.escritas(), ['POST'])
        self.assertNotIn('agent', self.infra.membros)
        self.assertEqual(len(list((self.raiz / 'backup').glob('*/*.json'))), 1)

    def test_detecta_sucesso_http_sem_aplicacao_da_regra(self):
        self.infra.ignorar = True
        self.executar(sucesso=False)
        self.assertEqual(self.escritas(), ['POST'])
        self.assertNotIn('agent', self.infra.membros)

    def test_recusa_credencial_sem_acesso_administrativo(self):
        self.infra.admin = False
        self.executar(check=True, sucesso=False)
        self.assertEqual(self.api.chamadas, [('GET', PREFIXO)])

    def test_detecta_sucesso_http_sem_aplicacao_da_permissao(self):
        self.infra.regras['main'] = copy.deepcopy(DESEJADO['rules'][0])
        self.infra.membros['agent'] = 'read'
        self.infra.ignorar_colaborador = True
        self.executar(sucesso=False)
        self.assertEqual(self.escritas(), ['PUT'])
        self.assertEqual(self.infra.membros['agent'], 'read')

    def test_aplicacao_sem_confirmacao_e_configuracao_invalida_nao_acessam_api(self):
        self.executar(aplicar=False, sucesso=False)
        self.executar(extras={'forgejo_repositorios_token': 'CHANGE-ME'}, sucesso=False)
        self.executar(extras={'forgejo_repositorios_api_url': 'http://example.invalid/api/v1'}, sucesso=False)
        self.executar(extras={'forgejo_repositorios_alvos': ['nextlevelcode/inexistente']}, sucesso=False)
        self.assertFalse(self.api.chamadas)

    def test_seleciona_lab_sem_consultar_ou_corrigir_infra_com_drift(self):
        self.infra.regras['main'] = {'rule_name': 'main', 'enable_push': True}
        self.infra.membros['agent'] = 'admin'
        antes = copy.deepcopy(vars(self.infra))
        extras = {'forgejo_repositorios_alvos': ['nextlevelcode/lab']}
        self.executar(check=True, extras=extras)
        self.assertFalse(self.escritas())
        self.executar(extras=extras)
        self.assertEqual(self.lab.regras['main'], LAB['rules'][0])
        self.assertEqual(self.lab.membros['agent'], 'write')
        self.assertEqual(vars(self.infra), antes)
        self.assertTrue(all(path.startswith('/api/v1/repos/nextlevelcode/lab')
                            for _, path in self.api.chamadas))
        arquivos = list((self.raiz / 'backup').glob('*/*.json'))
        self.assertEqual([p.name for p in arquivos], ['nextlevelcode_lab.json'])
        self.api.chamadas.clear()
        self.assertIn('changed=0', self.executar(extras=extras))
        self.assertFalse(self.escritas())

    def test_claude_config_da_escrita_ao_agent_sem_exigir_ci(self):
        regra = CLAUDE_CONFIG['rules'][0]
        self.assertEqual(regra, {**DESEJADO['rules'][0], 'enable_status_check': False,
                                 'status_check_contexts': []})
        # Regra criada à mão na web, com o contexto nulo que a API devolve.
        self.claude_config.regras['main'] = {**copy.deepcopy(regra), 'enable_push': True,
                                             'status_check_contexts': None}
        self.claude_config.membros['agent'] = 'read'
        extras = {'forgejo_repositorios_alvos': ['nextlevelcode/claude-config']}
        self.executar(check=True, extras=extras)
        self.assertFalse(self.escritas())
        self.executar(extras=extras)
        self.assertEqual(self.escritas(), ['PATCH', 'PUT'] + CRIAR_ETIQUETAS)
        self.assertEqual(self.claude_config.regras['main'], regra)
        self.assertEqual(self.claude_config.membros['agent'], 'write')
        self.api.chamadas.clear()
        self.assertIn('changed=0', self.executar(extras=extras))
        self.assertFalse(self.escritas())

    def test_aplica_todos_os_repositorios_com_estados_e_snapshots_independentes(self):
        extras = {'forgejo_repositorios_alvos': []}
        self.executar(extras=extras)
        self.assertEqual(self.escritas(), (['POST', 'PUT'] + CRIAR_ETIQUETAS) * 9
                         + ['POST', 'PUT', 'PUT'] + CRIAR_ETIQUETAS)
        self.assertEqual(self.infra.regras['main'], DESEJADO['rules'][0])
        self.assertEqual(self.lab.regras['main'], LAB['rules'][0])
        self.assertEqual(self.claude_config.regras['main'], CLAUDE_CONFIG['rules'][0])
        self.assertEqual(self.carreira.regras['main'], CARREIRA['rules'][0])
        self.assertEqual(self.ops.regras['main'], OPS['rules'][0])
        self.assertEqual(self.ops.membros['agent'], 'read')
        self.assertEqual(self.site.regras['main'], SITE['rules'][0])
        self.assertEqual(self.animacoes.regras['main'], ANIMACOES['rules'][0])
        self.assertEqual(self.animacoes.membros['agent'], 'write')
        self.assertEqual(self.livro2abs.regras['main'], LIVRO2ABS['rules'][0])
        self.assertEqual(self.livro2abs.membros['agent'], 'write')
        self.assertEqual(self.contas.regras['main'], CONTAS['rules'][0])
        self.assertEqual(self.contas.membros['agent'], 'write')
        self.assertEqual(self.tarefas.regras['main'], TAREFAS['rules'][0])
        self.assertEqual(self.tarefas.membros['agent'], 'write')
        self.assertEqual(self.tarefas.membros['hermes'], 'write')
        arquivos = list((self.raiz / 'backup').glob('*/*.json'))
        self.assertEqual({p.name for p in arquivos}, {'nextlevelcode_infra.json', 'nextlevelcode_lab.json',
                                                      'nextlevelcode_claude-config.json', 'nextlevelcode_carreira.json', 'nextlevelcode_ops.json',
                                                      'nextlevelcode_nextlevelcode.pro.json', 'nextlevelcode_animacoes.json',
                                                      'nextlevelcode_livro2abs.json', 'nextlevelcode_contas-por-email.json',
                                                      'nextlevelcode_tarefas.json'})
        self.assertTrue(all(self.api.snapshots_antes_de_escrever))
        self.api.chamadas.clear()
        self.assertIn('changed=0', self.executar(extras=extras))
        self.assertFalse(self.escritas())


    def _infra_sem_outras_mudancas(self):
        self.infra.regras['main'] = copy.deepcopy(DESEJADO['rules'][0])
        self.infra.membros['agent'] = 'write'

    def test_ajusta_etiqueta_existente_e_preserva_as_nao_declaradas(self):
        self._infra_sem_outras_mudancas()
        primeira = ETIQUETAS[0]
        self.infra.etiquetas = {
            7: {'id': 7, 'name': primeira['name'], 'color': '000000', 'description': 'antiga'},
            8: {'id': 8, 'name': 'bug', 'color': 'ee0701', 'description': 'preservar'},
        }
        self.assertIn('changed=', self.executar(check=True))
        self.assertFalse(self.escritas())
        self.executar()
        # Cria as ausentes antes de ajustar as existentes.
        self.assertEqual(self.escritas(), ['POST'] * (len(ETIQUETAS) - 1) + ['PATCH'])
        self.assertIn(('PATCH', PREFIXO + '/labels/7'), self.api.chamadas)
        self.assertEqual(self.infra.etiquetas[7]['color'], primeira['color'].lstrip('#'))
        self.assertEqual(self.infra.etiquetas[7]['description'], primeira['description'])
        self.assertTrue(self.infra.etiquetas[7]['exclusive'])
        self.assertEqual(self.infra.etiquetas[8], {'id': 8, 'name': 'bug', 'color': 'ee0701',
                                                   'description': 'preservar'})
        snapshot, = self.api.backup.glob('*/*.json')
        antes = json.loads(snapshot.read_text())['plan']['labels']
        self.assertEqual(antes[0]['before']['description'], 'antiga')
        self.api.chamadas.clear()
        self.assertIn('changed=0', self.executar())
        self.assertFalse(self.escritas())

    def test_recusa_lista_de_etiquetas_cortada_antes_de_escrever(self):
        self._infra_sem_outras_mudancas()
        self.infra.etiquetas = {i: {'id': i, 'name': f'e{i}', 'color': '000000', 'description': ''}
                                for i in range(3)}
        self.infra.pagina = 2
        self.executar(check=True, sucesso=False)
        self.executar(sucesso=False)
        self.assertFalse(self.escritas())

    def test_detecta_sucesso_http_sem_aplicacao_da_etiqueta(self):
        self._infra_sem_outras_mudancas()
        self.infra.ignorar_etiqueta = True
        self.executar(sucesso=False)
        self.assertEqual(self.escritas(), CRIAR_ETIQUETAS)
        self.assertFalse(self.infra.etiquetas)


if __name__ == '__main__':
    unittest.main()
